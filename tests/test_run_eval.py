"""Check the scorer before trusting any score. No test calls the Claude API."""

import asyncio
import json
from pathlib import Path

import pytest
from mcp import Client

import agent
from agent import Answer, ToolCall
from evals.run_eval import last_query, print_report, rows_match, run_question
from server import mcp, run_query

GOLD = [["Germany", 10.5], ["France", 7.25]]
QUESTIONS = [
    json.loads(line)
    for name in ("questions.jsonl", "questions_manager.jsonl")
    for line in (Path("evals") / name).read_text().splitlines()
]


@pytest.mark.parametrize(
    "actual",
    [
        [["Germany", 10.5], ["France", 7.25]],
        [["France", 7.25], ["Germany", 10.5]],  # another row order
        [[10.5, "Germany"], [7.25, "France"]],  # another column order
        [[1, "Germany", 10.5], [2, "France", 7.25]],  # an extra column
        [["Germany", 10.500001], ["France ", 7.25]],  # rounding and padding
    ],
)
def test_differences_that_do_not_matter(actual):
    assert rows_match(GOLD, actual)


@pytest.mark.parametrize(
    "actual",
    [
        [],
        [["Germany", 10.5]],  # a missing row
        [["Germany", 10.5], ["France", 7.25], ["Spain", 1]],  # an extra row
        [["Germany", 10.5], ["Germany", 10.5]],  # a repeated row
        [["Germany", 7.25], ["France", 10.5]],  # values swapped between rows
        [["Germany", 10.52], ["France", 7.25]],  # a wrong value
        [["Germany"], ["France"]],  # a missing column
    ],
)
def test_wrong_rows_do_not_match(actual):
    assert not rows_match(GOLD, actual)


def test_list_values_can_be_compared():
    assert rows_match([[["a", "b"]], [None]], [[None], [["a", "b"]]])


def test_row_order_matters_only_for_rankings():
    assert not rows_match(GOLD, GOLD[::-1], ordered=True)
    assert rows_match(GOLD, GOLD, ordered=True)


@pytest.mark.warehouse
@pytest.mark.parametrize("item", QUESTIONS, ids=lambda item: item["id"])
def test_gold_sql_scores_as_correct(item):
    rows = run_query(item["gold_sql"])["rows"]
    assert rows
    assert rows_match(rows, rows, item.get("ordered", False))


def query(sql, rows):
    """A tool call as the agent records it. rows is None for a failed query."""
    data = None if rows is None else {"rows": rows}
    return ToolCall("run_query", {"sql": sql}, "", data, is_error=rows is None)


def run(monkeypatch, tool_calls=None, error=None, gold_sql="SELECT 1"):
    """Run one question with the agent replaced by a prepared outcome."""

    async def fake_ask(question, claude, warehouse, spend):
        spend.dollars += 0.01
        if error:
            raise error
        return Answer("text", tool_calls, {})

    monkeypatch.setattr(agent, "ask", fake_ask)
    item = {"id": "x", "question": "?", "gold_sql": gold_sql}

    async def go():
        async with Client(mcp) as warehouse:
            return await run_question(item, None, warehouse)

    return asyncio.run(go())


@pytest.mark.warehouse
def test_the_last_successful_query_is_scored(monkeypatch):
    calls = [query("first", [[2]]), query("second", [[1]]), query("third", None)]
    assert last_query(calls).arguments["sql"] == "second"
    assert run(monkeypatch, calls)["status"] == "passed"


@pytest.mark.warehouse
def test_wrong_answers_and_crashes_are_kept_apart(monkeypatch, capsys):
    wrong = run(monkeypatch, [query("SELECT 2", [[2]])])
    no_query = run(monkeypatch, [])
    crash = run(monkeypatch, error=RuntimeError("connection lost"))
    bad_gold = run(monkeypatch, [], gold_sql="SELECT nothing")
    assert [wrong["status"], no_query["status"]] == ["failed", "failed"]
    assert [crash["status"], bad_gold["status"]] == ["crashed", "crashed"]

    right = run(monkeypatch, [query("SELECT 1", [[1]])])
    print_report([right, wrong, no_query, crash, bad_gold])
    report = capsys.readouterr().out
    assert "Accuracy: 1/3 (33%)" in report
    assert "crashed: 2" in report
    # The question with broken gold SQL never reached the agent, so it cost nothing.
    assert "Cost: $0.04" in report


@pytest.mark.warehouse
def test_held_out_failures_do_not_show_details(monkeypatch, capsys):
    record = run(monkeypatch, [query("SELECT 2", [[2]])])
    print_report([{**record, "held_out": True}])
    report = capsys.readouterr().out
    assert "FAILED x" in report
    assert "SELECT 2" not in report
