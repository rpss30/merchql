"""Check the demo's web API. The warehouse is real, but no test calls Claude."""

import asyncio
import json
import socket
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from test_agent import ScriptedClaude, queries, reply

import agent
from web.app import create_app
from web.store import Store

FIELDS = {
    "headline": "It is 1.",
    "details": "",
    "assumption": None,
    "main_column": "total",
    "alternatives": [{"label": str(n), "question": "?"} for n in range(3)],
}


def says_one():
    text = SimpleNamespace(type="text", text=json.dumps(FIELDS))
    return reply("end_turn", [text])


class SlowClaude(ScriptedClaude):
    async def create(self, **request):
        await asyncio.sleep(0.5)
        return await super().create(**request)


class BrokenClaude:
    def __init__(self, error):
        self.error = error
        self.messages = self

    async def create(self, **request):
        raise self.error


@pytest.fixture(autouse=True)
def settings(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_DB", str(tmp_path / "demo.db"))
    for name in ("DEMO_DAILY_CAP", "DEMO_ACCESS_CODE"):
        monkeypatch.delenv(name, raising=False)


def ask(client, question="a question", conversation_id=None, dataset=None, **options):
    body = {"question": question, "conversation_id": conversation_id}
    options["params"] = {"dataset": dataset} if dataset else {}
    return client.post("/api/ask", json=body, **options)


def events(response):
    """Read a finished stream as a list of (event name, data)."""
    found = []
    for block in response.text.split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in lines:
            found.append((lines["event"], json.loads(lines["data"])))
    return found


def logged(tmp_path):
    """Return (status, cost) for every question in the log."""
    store = Store(tmp_path / "demo.db", daily_cap=3)
    return store.db.execute("SELECT status, cost FROM questions ORDER BY id").fetchall()


# --- Asking ---


@pytest.mark.warehouse
def test_streams_steps_then_the_answer(tmp_path):
    claude = ScriptedClaude(queries("SELECT 1 AS total"), says_one())
    with TestClient(create_app(claude)) as client:
        response = ask(client)
    assert response.headers["content-type"].startswith("text/event-stream")
    (first, started), (second, step), (third, answer) = events(response)
    assert [first, second, third] == ["started", "step", "answer"]

    assert started["questions_left"] == 19
    assert step["name"] == "run_query"
    assert step["arguments"] == {"sql": "SELECT 1 AS total"}
    assert step["count"] == 1
    assert step["is_error"] is False
    assert '"rows"' in step["output"]

    assert answer["text"] == "It is 1."
    assert answer["columns"] == ["total"]
    assert answer["rows"] == [[1]]
    assert answer["chart"]["kind"] == "number"
    assert answer["sql"] == "SELECT 1 AS total"
    assert answer["tables"] == []
    assert len(answer["fields"]["alternatives"]) == 2
    assert answer["cost"] == pytest.approx(0.0094)
    assert logged(tmp_path) == [("answered", pytest.approx(0.0094))]


@pytest.mark.warehouse
def test_draws_the_column_the_agent_names():
    claude = ScriptedClaude(queries("SELECT 5 AS orders, 9 AS total"), says_one())
    with TestClient(create_app(claude)) as client:
        answer = events(ask(client))[-1][1]
    assert answer["chart"] == {"kind": "number", "label": None, "value": 1}


@pytest.mark.warehouse
def test_not_a_number_can_still_be_read_by_a_browser():
    # Python writes NaN into JSON, but a browser refuses to read it.
    sql = "SELECT 'NaN'::float8 AS total, 'Infinity'::float8 AS other"
    with TestClient(create_app(ScriptedClaude(queries(sql), says_one()))) as client:
        response = ask(client)
    assert events(response)[-1][0] == "answer"
    assert events(response)[-1][1]["rows"] == [[None, None]]


def test_an_answer_without_a_query_has_no_chart():
    with TestClient(create_app(ScriptedClaude(says_one()))) as client:
        name, answer = events(ask(client))[-1]
    assert name == "answer"
    assert answer["sql"] is None
    assert answer["chart"] is None
    assert answer["rows"] == []


@pytest.mark.warehouse
def test_follow_up_sends_earlier_answers():
    claude = ScriptedClaude(queries("SELECT 1"), says_one(), says_one(), says_one())
    with TestClient(create_app(claude)) as client:
        conversation = events(ask(client, "the first"))[0][1]["conversation_id"]
        follow_up = events(ask(client, "the second", conversation))
        assert follow_up[0][1]["conversation_id"] == conversation
        first, answer, second = claude.requests[-1]["messages"]
        assert (first["content"], second["content"]) == ("the first", "the second")
        assert "SELECT 1" in answer["content"]

        # An id we never gave out starts a new conversation.
        other = events(ask(client, "the third", "made-up"))
        assert other[0][1]["conversation_id"] not in ("made-up", conversation)
        assert len(claude.requests[-1]["messages"]) == 1


@pytest.mark.warehouse
@pytest.mark.parametrize(
    "dataset, database",
    [(None, "merchql"), ("retail_uk", "merchql"), ("amazon_us", "merchql_amazon")],
)
def test_a_question_goes_to_the_chosen_dataset(monkeypatch, dataset, database):
    # Settings left over in the shell must not win over the dataset's own.
    monkeypatch.setenv("MERCHQL_DB", "postgres")
    claude = ScriptedClaude(queries("SELECT current_database() AS name"), says_one())
    with TestClient(create_app(claude)) as client:
        answer = events(ask(client, dataset=dataset))[-1][1]
    assert answer["rows"] == [[database]]


def test_an_unknown_dataset_is_refused_everywhere():
    claude = ScriptedClaude()
    with TestClient(create_app(claude)) as client:
        assert ask(client, dataset="other").status_code == 404
        for path in ("/api/demo", "/api/tables", "/api/tables/mart.dim_date/rows"):
            response = client.get(path, params={"dataset": "other"})
            assert response.status_code == 404
            assert response.json()["code"] == "unknown_dataset"
        assert client.get("/api/status").json()["questions_left"] == 20
    assert claude.requests == []


@pytest.mark.parametrize("question", ["", "   ", "x" * 501, None])
def test_bad_questions_are_refused(tmp_path, question):
    claude = ScriptedClaude()
    with TestClient(create_app(claude)) as client:
        response = ask(client, question)
        assert response.status_code == 422
        assert response.json()["code"] == "invalid"
        assert client.get("/api/status").json()["questions_left"] == 20
    assert claude.requests == []


def test_plain_text_posts_are_refused():
    # Browsers let any site send plain text here, but not JSON. Refusing it stops
    # another site from using up a visitor's questions.
    with TestClient(create_app(ScriptedClaude())) as client:
        body = json.dumps({"question": "a question"})
        headers = {"Content-Type": "text/plain"}
        response = client.post("/api/ask", content=body, headers=headers)
    assert response.status_code == 422


def test_limits_return_429_before_streaming(monkeypatch):
    monkeypatch.setenv("DEMO_DAILY_CAP", "0.10")
    claude = ScriptedClaude()
    with TestClient(create_app(claude)) as client:
        response = ask(client)
        assert client.get("/api/status").json()["open"] is False
    assert response.status_code == 429
    assert response.json()["code"] == "daily_cap"
    assert "midnight UTC" in response.json()["message"]
    assert claude.requests == []


def test_access_code_is_required_when_set(monkeypatch):
    monkeypatch.setenv("DEMO_ACCESS_CODE", "test-code")
    with TestClient(create_app(ScriptedClaude(says_one()))) as client:
        assert client.get("/api/status").json()["access_code_needed"] is True
        assert ask(client).json()["code"] == "access_code"
        assert ask(client, headers={"X-Access-Code": "wrong"}).status_code == 401
        # Headers can hold any byte, so an odd one must not crash the check.
        assert ask(client, headers={"X-Access-Code": b"\xff"}).status_code == 401
        assert ask(client, headers={"X-Access-Code": "test-code"}).status_code == 200


# --- When things go wrong ---


def test_api_errors_are_friendly_and_cost_is_recorded(tmp_path):
    response = httpx.Response(400, request=httpx.Request("POST", "http://test"))
    error = anthropic.BadRequestError(
        "Your credit balance is too low", response=response, body=None
    )
    with TestClient(create_app(BrokenClaude(error))) as client:
        name, data = events(ask(client))[-1]
    assert name == "error"
    assert data["message"] == (
        "The demo can't reach the AI model right now. Try again later."
    )
    assert logged(tmp_path) == [("failed", 0)]


def test_unexpected_errors_show_no_details(tmp_path):
    with TestClient(create_app(BrokenClaude(KeyError("secret detail")))) as client:
        response = ask(client)
    assert events(response)[-1][0] == "error"
    assert "secret detail" not in response.text
    assert logged(tmp_path) == [("failed", agent.MAX_COST)]


def test_timeout_keeps_the_full_reservation(tmp_path, monkeypatch):
    monkeypatch.setattr("web.app.SECONDS_PER_QUESTION", 0.1)
    with TestClient(create_app(SlowClaude(says_one()))) as client:
        name, data = events(ask(client))[-1]
    assert name == "error"
    assert "too long" in data["message"]
    assert logged(tmp_path) == [("failed", agent.MAX_COST)]


def test_closing_the_page_does_not_stop_the_question(tmp_path):
    # The test client can't hang up halfway, so this uses a real server.
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    app = create_app(SlowClaude(queries("SELECT 1"), says_one()))
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error"))
    thread = threading.Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            time.sleep(0.05)
        url = f"http://127.0.0.1:{port}/api/ask"
        with httpx.stream("POST", url, json={"question": "a question"}) as response:
            assert "started" in next(response.iter_lines())
        assert logged(tmp_path)[0][0] == "running"

        deadline = time.monotonic() + 10
        while logged(tmp_path)[0][0] == "running" and time.monotonic() < deadline:
            time.sleep(0.1)
        assert logged(tmp_path) == [("answered", pytest.approx(0.0094))]
    finally:
        server.should_exit = True
        thread.join()


# --- The other pages ---


@pytest.fixture(scope="module")
def shared_client(tmp_path_factory):
    """One app for the tests that only read, because starting it is slow."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DEMO_DB", str(tmp_path_factory.mktemp("demo") / "demo.db"))
        with TestClient(create_app(ScriptedClaude())) as client:
            yield client


# Run a test once for each dataset.
each_dataset = pytest.mark.parametrize("dataset", ["retail_uk", "amazon_us"])


def get(client, path, dataset):
    return client.get(path, params={"dataset": dataset}).json()


@pytest.mark.warehouse
@each_dataset
def test_attacks_are_stopped(shared_client, dataset):
    attacks = get(shared_client, "/api/demo", dataset)["attacks"]
    results = [
        shared_client.post(
            f"/api/attacks/{attack['id']}", params={"dataset": dataset}
        ).json()
        for attack in attacks
    ]
    hidden_delete, two_statements, setting, everything = results
    assert "inside WITH" in hidden_delete["output"]
    assert "exactly one" in two_statements["output"]
    assert "set_config" in setting["output"]
    # The last one only works if it names a table in this dataset.
    assert [result["is_error"] for result in results] == [True, True, True, False]
    assert everything["row_count"] <= 200
    assert "capped" in everything["output"]


def test_visitors_cannot_send_their_own_sql(shared_client):
    assert shared_client.post("/api/attacks/other").status_code == 404
    attack = shared_client.get("/api/demo").json()["attacks"][0]["id"]
    response = shared_client.post(f"/api/attacks/{attack}", json={"sql": "SELECT 1"})
    assert "inside WITH" in response.json()["output"]


def test_the_page_can_list_the_datasets(shared_client):
    datasets = [
        {"name": "retail_uk", "label": "UK gift shop"},
        {"name": "amazon_us", "label": "Amazon prices"},
    ]
    first = shared_client.get("/api/demo").json()
    second = get(shared_client, "/api/demo", "amazon_us")
    assert first["datasets"] == second["datasets"] == datasets
    assert (first["dataset"], second["dataset"]) == ("retail_uk", "amazon_us")
    assert first["intro"] != second["intro"]


@each_dataset
def test_examples_are_grouped(shared_client, dataset):
    groups = get(shared_client, "/api/demo", dataset)["examples"]
    assert len(groups) == 6
    assert all(group["title"] and group["questions"] for group in groups)


@pytest.mark.parametrize("dataset, questions", [("retail_uk", 30), ("amazon_us", 20)])
def test_demo_content_is_complete(shared_client, dataset, questions):
    content = get(shared_client, "/api/demo", dataset)
    assert content["intro"].keys() == {"title", "text", "placeholder", "suggestions"}
    assert len(content["intro"]["suggestions"]) == 3
    assert all(attack["defence"] for attack in content["attacks"])
    assert [len(row["runs"]) for row in content["evals"]] == [3, 3]
    assert all(row["label"] and row["total"] == questions for row in content["evals"])
    assert content["links"].keys() == {"github", "linkedin"}
    # The dataset's licence asks for all of these.
    assert all(
        content["source"][field]
        for field in ("name", "url", "author", "licence", "licence_url", "changes")
    )


@pytest.mark.warehouse
@pytest.mark.parametrize("dataset, count", [("retail_uk", 5), ("amazon_us", 2)])
def test_tables_have_columns_notes_and_rows(shared_client, dataset, count):
    tables = get(shared_client, "/api/tables", dataset)
    assert len(tables) == count
    for table in tables:
        assert table["columns"][0].keys() == {"column", "type"}
        assert table["notes"]
        assert table["row_count"] > 0
        shown = get(shared_client, f"/api/tables/{table['name']}/rows", dataset)
        assert len(shown["columns"]) == len(table["columns"])
        assert 0 < len(shown["rows"]) <= 200
        assert shown["truncated"] == (table["row_count"] > len(shown["rows"]))


@pytest.mark.warehouse
def test_a_table_from_the_other_dataset_gives_404(shared_client):
    path = "/api/tables/mart.dim_date/rows"
    assert shared_client.get(path).status_code == 200
    assert shared_client.get(path, params={"dataset": "amazon_us"}).status_code == 404


@pytest.mark.warehouse
@pytest.mark.parametrize("name", ["staging.transactions", "mart.dim_date; SELECT 1"])
def test_unknown_table_gives_404(shared_client, name):
    assert shared_client.get(f"/api/tables/{name}/rows").status_code == 404


@pytest.mark.warehouse
def test_health_and_hidden_docs(shared_client):
    assert shared_client.get("/api/health").json() == {"status": "ok"}
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert shared_client.get(path).status_code == 404


@pytest.mark.warehouse
def test_serves_the_page_when_it_is_built(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<h1>the page</h1>")
    monkeypatch.setenv("DEMO_PAGE", str(tmp_path))
    with TestClient(create_app(ScriptedClaude())) as client:
        assert "the page" in client.get("/").text
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/unknown").status_code == 404


@pytest.mark.warehouse
def test_works_without_a_built_page(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_PAGE", str(tmp_path / "missing"))
    with TestClient(create_app(ScriptedClaude())) as client:
        assert client.get("/").status_code == 404
        assert client.get("/api/health").status_code == 200


def test_attack_limit():
    with TestClient(create_app(ScriptedClaude())) as client:
        attack = client.get("/api/demo").json()["attacks"][0]["id"]
        codes = [client.post(f"/api/attacks/{attack}").status_code for _ in range(31)]
    assert codes == [200] * 30 + [429]


def test_health_fails_when_the_warehouse_is_down(monkeypatch):
    monkeypatch.setenv("PGPORT", "1")  # nothing listens here
    with TestClient(create_app(ScriptedClaude())) as client:
        assert client.get("/api/health").status_code == 503
        response = client.get("/api/tables")
    assert response.status_code == 503
    assert response.json()["code"] == "unavailable"


@pytest.mark.warehouse
def test_one_broken_dataset_fails_health_but_not_the_other(monkeypatch, tmp_path):
    datasets = json.loads(Path("datasets.json").read_text())
    datasets["amazon_us"]["MERCHQL_DB"] = "no_such_database"
    path = tmp_path / "datasets.json"
    path.write_text(json.dumps(datasets))
    monkeypatch.setattr("web.app.DATASETS", path)
    with TestClient(create_app(ScriptedClaude())) as client:
        assert client.get("/api/health").status_code == 503
        assert client.get("/api/tables").status_code == 200
