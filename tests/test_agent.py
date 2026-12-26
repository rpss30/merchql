"""Check the agent loop with scripted replies, so no test calls the Claude API.

The tools are real: the MCP client connects to the server in the same process.
"""

import asyncio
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


def says(text, stop_reason="end_turn"):
    block = SimpleNamespace(type="text", text=text)
    return SimpleNamespace(stop_reason=stop_reason, content=[block])


def queries(*statements):
    blocks = [
        SimpleNamespace(
            type="tool_use", id=f"call_{n}", name="run_query", input={"sql": sql}
        )
        for n, sql in enumerate(statements)
    ]
    return SimpleNamespace(stop_reason="tool_use", content=blocks)


def ask(claude, **options):
    async def run():
        async with Client(mcp) as warehouse:
            return await agent.ask("a question", claude, warehouse, **options)

    return asyncio.run(run())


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


def test_an_incomplete_reply_is_not_treated_as_an_answer():
    claude = ScriptedClaude(says("Net sales were", stop_reason="max_tokens"))

    async def run():
        async with Client(mcp) as warehouse:
            # Catch it in here: on leaving this block, the MCP client would
            # wrap the error in an ExceptionGroup.
            with pytest.raises(RuntimeError, match="max_tokens"):
                await agent.ask("a question", claude, warehouse)

    asyncio.run(run())


def test_server_gets_warehouse_settings_but_not_the_api_key(monkeypatch):
    monkeypatch.setenv("RETAILQ_DB", "other")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    settings = agent.server_parameters().env
    assert settings["RETAILQ_DB"] == "other"
    assert "ANTHROPIC_API_KEY" not in settings
