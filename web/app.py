"""The demo's web API: ask questions, browse tables and try to break the guardrails.

Start it with: uvicorn --factory web.app:create_app --no-access-log
(the access log would record visitors' IP addresses)
"""

import asyncio
import hmac
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import anthropic
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

import agent
from web.chart import choose_chart, tables_used
from web.store import LimitReached, Store
from web.warehouse import Warehouse, WarehouseLost

logger = logging.getLogger(__name__)

DATASETS = Path("datasets.json")  # the first one is the default
SECONDS_PER_QUESTION = 90
STEP_CHARACTERS = 2000  # how much of a tool's output the page gets to show

TOO_SLOW = "That question took too long, so it was stopped. Try a narrower one."
STOPPED = "The agent couldn't finish that question. Try wording it differently."
MODEL_DOWN = "The demo can't reach the AI model right now. Try again later."
WAREHOUSE_DOWN = "The demo lost its database connection. Try again in a few seconds."
UNEXPECTED = "Something went wrong with that question. Try again."


class Question(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]
    conversation_id: str | None = Field(default=None, max_length=36)


class Refused(Exception):
    """A request that gets an error reply with a code the page can act on."""

    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


class Dataset:
    """One warehouse the visitor can choose: its page text and its MCP server."""

    def __init__(self, name, settings):
        self.name = name
        self.content = json.loads(Path(f"contexts/{name}_demo.json").read_text())
        self.attacks = {attack["id"]: attack for attack in self.content["attacks"]}
        # The dataset's own settings win over any left in the environment.
        server = agent.server_parameters()
        server.env.update(settings)
        self.warehouse = Warehouse(server)
        # The warehouse only changes when it is rebuilt, so keep what we have read.
        self.saved_tables = []
        self.saved_rows = {}

    async def call_tool(self, name, arguments):
        """Call a tool that should not fail, and return its result."""
        result = await self.warehouse.call_tool(name, arguments)
        if result.is_error:
            logger.error("%s failed: %s", name, result.content[0].text)
            raise WarehouseLost(name)
        return result.structured_content

    async def tables(self):
        if not self.saved_tables:
            names = (await self.call_tool("list_tables", {}))["result"]
            tables = []
            for name in names:
                description = await self.call_tool("describe_table", {"name": name})
                sql = f"SELECT COUNT(*) FROM {name}"
                count = (await self.call_tool("run_query", {"sql": sql}))["rows"][0][0]
                tables.append({"name": name, "row_count": count, **description})
            self.saved_tables = tables
        return self.saved_tables

    async def rows(self, table):
        # Only a name from our own list ever becomes part of the SQL.
        if table not in [known["name"] for known in await self.tables()]:
            raise HTTPException(404)
        if table not in self.saved_rows:
            sql = f"SELECT * FROM {table}"
            self.saved_rows[table] = await self.call_tool("run_query", {"sql": sql})
        return self.saved_rows[table]


def describe_step(call):
    """Turn a ToolCall into what the page shows for one step."""
    count = None
    if call.name == "run_query" and call.data:
        count = call.data["returned_row_count"]
    elif call.name == "describe_table" and call.data:
        count = len(call.data["columns"])
    elif call.name == "list_tables" and call.data:
        count = len(call.data["result"])
    return {
        "name": call.name,
        "arguments": call.arguments,
        "output": call.text[:STEP_CHARACTERS],
        "count": count,
        "is_error": call.is_error,
        "seconds": round(call.seconds, 2),
    }


def describe_answer(answer):
    """Turn an Answer into what the page shows, including the chart to draw."""
    query = agent.last_query(answer.tool_calls)
    result = query.data if query else {"columns": [], "rows": [], "truncated": False}
    fields = {**answer.fields, "alternatives": answer.fields["alternatives"][:2]}
    chart = None
    if query:
        chart = choose_chart(result["columns"], result["rows"], fields["main_column"])
    return {
        "text": answer.text,
        "fields": fields,
        "sql": query.arguments["sql"] if query else None,
        "tables": tables_used(query.arguments["sql"]) if query else [],
        "columns": result["columns"],
        "rows": result["rows"],
        "truncated": result["truncated"],
        "chart": chart,
    }


def create_app(claude=None, now=time.time):
    """Build the app. Tests pass a scripted claude."""
    store = Store(
        os.environ.get("DEMO_DB", "demo.db"),
        float(os.environ.get("DEMO_DAILY_CAP", "3.00")),
        now,
    )
    access_code = os.environ.get("DEMO_ACCESS_CODE", "")
    datasets = {
        name: Dataset(name, settings)
        for name, settings in json.loads(DATASETS.read_text()).items()
    }
    default_dataset = next(iter(datasets))

    claude = claude or anthropic.AsyncAnthropic(timeout=60, max_retries=1)
    # asyncio forgets tasks that nothing refers to, so hold on to running questions.
    tasks = set()

    async def clean_up_every_hour():
        while True:
            store.delete_old()
            await asyncio.sleep(3600)

    @asynccontextmanager
    async def lifespan(app):
        background = [
            asyncio.create_task(clean_up_every_hour()),
            *(asyncio.create_task(d.warehouse.run()) for d in datasets.values()),
        ]
        yield
        for task in background:
            task.cancel()
        await asyncio.gather(*background, return_exceptions=True)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    # --- Errors ---

    @app.exception_handler(Refused)
    async def refused(request, error):
        body = {"code": error.code, "message": error.message}
        return JSONResponse(body, status_code=error.status)

    @app.exception_handler(LimitReached)
    async def limit_reached(request, error):
        return await refused(request, Refused(429, error.code, str(error)))

    @app.exception_handler(WarehouseLost)
    async def warehouse_lost(request, error):
        return await refused(request, Refused(503, "unavailable", WAREHOUSE_DOWN))

    @app.exception_handler(RequestValidationError)
    async def invalid(request, error):
        message = "Ask a question of up to 500 characters."
        return await refused(request, Refused(422, "invalid", message))

    def chosen_dataset(dataset: str = default_dataset):
        """Find the dataset named in the address, as in ?dataset=retail_uk."""
        if dataset not in datasets:
            raise Refused(404, "unknown_dataset", "There is no dataset with that name.")
        return datasets[dataset]

    Chosen = Annotated[Dataset, Depends(chosen_dataset)]

    # --- Asking ---

    async def answer_question(
        dataset, question_id, conversation_id, question, visitor, events
    ):
        """Run the agent and put each event on the queue. None marks the end."""
        spend = agent.Spend()
        started = time.monotonic()
        steps = []
        status, cost, result = "failed", None, {}

        def on_tool_call(call):
            steps.append(describe_step(call))
            events.put_nowait(("step", steps[-1]))

        try:
            async with asyncio.timeout(SECONDS_PER_QUESTION):
                answer = await agent.ask(
                    question,
                    claude,
                    dataset.warehouse,
                    on_tool_call=on_tool_call,
                    history=store.history(conversation_id),
                    spend=spend,
                )
            result = describe_answer(answer)
            status, cost, message = "answered", spend.dollars, None
        except TimeoutError:
            message = TOO_SLOW  # a request was cut off, so its cost is unknown
        except anthropic.APIConnectionError:
            logger.exception("lost the connection to the Claude API")
            message = MODEL_DOWN  # the cost is unknown here too
        except anthropic.APIStatusError:
            logger.exception("the Claude API refused a request")
            message, cost = MODEL_DOWN, spend.dollars
        except WarehouseLost:
            message, cost = WAREHOUSE_DOWN, spend.dollars
        except RuntimeError:
            logger.exception("the agent stopped early")
            message, cost = STOPPED, spend.dollars
        except Exception:
            logger.exception("a question failed unexpectedly")
            message = UNEXPECTED
        finally:
            seconds = round(time.monotonic() - started, 1)
            store.finish_question(
                question_id,
                status,
                cost,
                seconds,
                answer=result.get("text"),
                sql=result.get("sql"),
                tool_calls=steps,
            )

        if message:
            events.put_nowait(("error", {"message": message}))
        else:
            result.update(
                seconds=seconds, cost=cost, questions_left=store.questions_left(visitor)
            )
            events.put_nowait(("answer", result))
        events.put_nowait(None)

    async def start_question(
        dataset: Chosen,
        body: Question,
        request: Request,
        x_access_code: str = Header(default=""),
    ):
        """Check every limit, then start the question and return its event queue.

        This runs before the reply starts, so a refusal is an ordinary error.
        """
        # compare_digest takes the same time however much of the code is right.
        if access_code and not hmac.compare_digest(
            x_access_code.encode(), access_code.encode()
        ):
            raise Refused(401, "access_code", "Enter the access code to ask questions.")

        conversation_id = body.conversation_id
        if not conversation_id or not store.history(conversation_id):
            conversation_id = str(uuid.uuid4())
        visitor = store.visitor(request.client.host)
        question_id = store.start_question(visitor, conversation_id, body.question)

        events = asyncio.Queue()
        started = {
            "conversation_id": conversation_id,
            "questions_left": store.questions_left(visitor),
        }
        events.put_nowait(("started", started))
        # A separate task keeps going if the visitor leaves. The model has to be
        # paid either way, and this way the real cost is recorded.
        task = asyncio.create_task(
            answer_question(
                dataset, question_id, conversation_id, body.question, visitor, events
            )
        )
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return events

    @app.post("/api/ask", response_class=EventSourceResponse)
    async def ask(events: Annotated[asyncio.Queue, Depends(start_question)]):
        while (event := await events.get()) is not None:
            name, data = event
            yield ServerSentEvent(event=name, data=data)

    # --- The other pages ---

    @app.get("/api/health")
    async def health():
        # Every dataset must answer, so a deploy that is missing one is noticed.
        query = ("run_query", {"sql": "SELECT 1"})
        await asyncio.gather(*(d.call_tool(*query) for d in datasets.values()))
        return {"status": "ok"}

    @app.get("/api/status")
    async def status(request: Request):
        return {
            "questions_left": store.questions_left(store.visitor(request.client.host)),
            "open": store.has_budget(),
            "access_code_needed": bool(access_code),
        }

    @app.get("/api/demo")
    async def demo(dataset: Chosen):
        names = [
            {"name": d.name, "label": d.content["label"]} for d in datasets.values()
        ]
        return {**dataset.content, "dataset": dataset.name, "datasets": names}

    @app.get("/api/tables")
    async def tables(dataset: Chosen):
        return await dataset.tables()

    @app.get("/api/tables/{name}/rows")
    async def table_rows(name: str, dataset: Chosen):
        return await dataset.rows(name)

    @app.post("/api/attacks/{attack_id}")
    async def attack(attack_id: str, dataset: Chosen, request: Request):
        """Run one of the fixed attacks. The visitor only chooses which."""
        if attack_id not in dataset.attacks:
            raise HTTPException(404)
        store.count_lookup(store.visitor(request.client.host))
        started = time.monotonic()
        sql = dataset.attacks[attack_id]["sql"]
        result = await dataset.warehouse.call_tool("run_query", {"sql": sql})
        data = None if result.is_error else result.structured_content
        return {
            "is_error": bool(result.is_error),
            "output": data.get("message", "") if data else result.content[0].text,
            "row_count": data["returned_row_count"] if data else None,
            "seconds": round(time.monotonic() - started, 2),
        }

    # The built page, if there is one. This goes last because it takes every
    # address that the routes above did not.
    page = Path(os.environ.get("DEMO_PAGE", "frontend/dist"))
    if page.is_dir():
        app.mount("/", StaticFiles(directory=page, html=True))

    return app
