"""Check the agent loop with scripted replies, so no test calls the Claude API.

The tools are real: the MCP client connects to the server in the same process.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest
from mcp import Client

import agent
from server import mcp


class ScriptedClaude:
    """Stands in for the Anthropic client and returns prepared replies."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.messages = self  # so that claude.messages.create(...) works

    async def create(self, **request):
        # Copy the list, because the agent keeps adding to it.
        self.requests.append({**request, "messages": list(request["messages"])})
        return self.replies.pop(0)


def reply(stop_reason, blocks, output_tokens=100):
    usage = SimpleNamespace(
        input_tokens=100,
        cache_creation_input_tokens=1000,
        cache_read_input_tokens=10000,
        output_tokens=output_tokens,
    )
    return SimpleNamespace(stop_reason=stop_reason, content=blocks, usage=usage)


def says(headline, stop_reason="end_turn"):
    fields = {"headline": headline, "details": ""}
    block = SimpleNamespace(type="text", text=json.dumps(fields))
    return reply(stop_reason, [block])


def queries(*statements, output_tokens=100):
    blocks = [
        SimpleNamespace(
            type="tool_use", id=f"call_{n}", name="run_query", input={"sql": sql}
        )
        for n, sql in enumerate(statements)
    ]
    return reply("tool_use", blocks, output_tokens)


def ask(claude, **options):
    async def run():
        async with Client(mcp) as warehouse:
            return await agent.ask("a question", claude, warehouse, **options)

    return asyncio.run(run())


def fails(claude, message, **options):
    """Check that the agent stops with an error containing message."""

    async def run():
        async with Client(mcp) as warehouse:
            # Catch it in here: on leaving this block, the MCP client would
            # wrap the error in an ExceptionGroup.
            with pytest.raises(RuntimeError, match=message):
                await agent.ask("a question", claude, warehouse, **options)

    asyncio.run(run())


@pytest.mark.warehouse
def test_runs_the_query_and_sends_the_result_back():
    claude = ScriptedClaude(queries("SELECT 1 AS n"), says("It is 1."))
    answer = ask(claude)

    assert answer.text == "It is 1."
    assert [list(row) for row in answer.tool_calls[0].data["rows"]] == [[1]]

    offered = [tool["name"] for tool in claude.requests[0]["tools"]]
    assert offered == ["list_tables", "describe_table", "run_query"]

    question, request, result = claude.requests[1]["messages"]
    assert question["content"] == "a question"
    assert request["role"] == "assistant"
    assert result["content"][0]["tool_use_id"] == "call_0"
    assert '"rows"' in result["content"][0]["content"]


@pytest.mark.warehouse
def test_a_failed_query_goes_back_as_an_error():
    claude = ScriptedClaude(
        queries("SELECT revenue FROM mart.fact_sales"), says("Sorry.")
    )
    answer = ask(claude)

    assert answer.tool_calls[0].is_error
    assert answer.tool_calls[0].data is None
    result = claude.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True
    assert '"revenue" does not exist' in result["content"]


def test_reports_each_tool_call_before_the_answer():
    reported = []
    claude = ScriptedClaude(queries("SELECT 1"), queries("SELECT 2"), says("Done."))
    answer = ask(claude, on_tool_call=reported.append)
    assert reported == answer.tool_calls
    assert [call.arguments["sql"] for call in reported] == ["SELECT 1", "SELECT 2"]


@pytest.mark.warehouse
def test_stops_at_the_tool_call_limit(monkeypatch):
    monkeypatch.setattr(agent, "MAX_TOOL_CALLS", 2)
    claude = ScriptedClaude(
        queries("SELECT 1"), queries("SELECT 2", "SELECT 3"), says("Partial.")
    )
    answer = ask(claude)

    assert answer.text == "Partial."
    assert [c.arguments["sql"] for c in answer.tool_calls] == ["SELECT 1", "SELECT 2"]
    # Claude is told, gets a result for each request, and can't ask for more.
    ran, not_run, notice = claude.requests[-1]["messages"][-1]["content"]
    assert ran["is_error"] is False
    assert not_run["content"].startswith("Not run")
    assert notice["text"] == agent.LIMIT_REACHED
    choices = [r["tool_choice"]["type"] for r in claude.requests]
    assert choices == ["auto", "auto", "none"]


def test_follow_ups_see_earlier_answers_and_queries():
    claude = ScriptedClaude(says("Germany."))
    ask(claude, history=[agent.Turn("Best market?", "Ireland.", "SELECT 1")])
    first, second, third = claude.requests[0]["messages"]
    assert first == {"role": "user", "content": "Best market?"}
    assert second["role"] == "assistant"
    assert second["content"].startswith("Ireland.")
    assert "SELECT 1" in second["content"]
    assert third["content"] == "a question"


def test_adds_up_the_cost_of_every_request():
    spend = agent.Spend()
    ask(ScriptedClaude(queries("SELECT 1"), says("Done.")), spend=spend)
    # Each reply: 100 x $2 + 1,000 x $2.50 + 10,000 x $0.10 + 100 x $10, per million.
    assert spend.dollars == pytest.approx(2 * 0.0047)


def test_stops_using_tools_when_a_question_gets_expensive():
    claude = ScriptedClaude(queries("SELECT 1", output_tokens=6000), says("Partial."))
    assert ask(claude).text == "Partial."
    assert claude.requests[1]["tool_choice"]["type"] == "none"


def test_never_sends_a_request_that_could_pass_the_cost_limit():
    claude = ScriptedClaude()  # any request would fail, as there are no replies
    fails(claude, "cost limit", history=[agent.Turn("q", "x" * 200_000, None)])
    assert claude.requests == []


def test_a_reply_in_the_wrong_format_is_retried_once():
    bad = says("", stop_reason="schema_enforcement_failed")
    assert ask(ScriptedClaude(bad, says("Done."))).text == "Done."
    fails(ScriptedClaude(bad, bad), "schema_enforcement_failed")


def test_an_incomplete_reply_is_not_treated_as_an_answer():
    claude = ScriptedClaude(says("Net sales were", stop_reason="max_tokens"))
    fails(claude, "max_tokens")


@pytest.mark.warehouse
def test_the_command_line_shows_the_rows_of_the_last_query(capsys):
    answer = ask(ScriptedClaude(queries("SELECT 7 AS total"), says("It is 7.")))
    answer.fields.update(assumption=None, alternatives=[], result_title="Total")
    agent.show_answer(answer, agent.Spend())
    printed = capsys.readouterr().out
    assert "It is 7." in printed
    assert "Total\ntotal\n7\n" in printed


def test_server_gets_warehouse_settings_but_not_the_api_key(monkeypatch):
    monkeypatch.setenv("MERCHQL_DB", "other")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    settings = agent.server_parameters().env
    assert settings["MERCHQL_DB"] == "other"
    assert "ANTHROPIC_API_KEY" not in settings
