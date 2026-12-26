"""Answer a question about a warehouse by letting Claude call the MCP tools.

Usage: python agent.py "What were total net sales in 2010?"
"""

import asyncio
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from anthropic import AsyncAnthropic
from mcp import Client, StdioServerParameters

MODEL = "claude-sonnet-5-6"
MAX_TOOL_CALLS = 10

# General behaviour only. Facts about a dataset belong in describe_table.
INSTRUCTIONS = """\
You answer business questions by querying a PostgreSQL data warehouse with the \
tools provided. The person asking knows the business but not SQL.

- Look up the tables and columns you need before writing SQL. Don't guess names.
- Take every number in your answer from a query result. If you couldn't get the \
data, say so. Never invent results.
- Explore as needed, but make your last query return exactly what was asked for, \
with no extra rows or columns.
- If the question is ambiguous, choose a sensible default, state it, and offer \
one or two alternatives. Don't ask follow-up questions.
- If the data doesn't cover the question, say so. Don't forecast or extrapolate.
- Never present truncated results as complete.
- Answer in the first sentence, in plain business language. Then add only the key \
numbers, the definition you used, and any limit that could change the conclusion. \
Aim for under 150 words, plus one small table if it helps.
"""

LIMIT_REACHED = (
    "You have used all your tool calls. Answer now from the results you have, "
    "and say what you could not determine."
)


@dataclass
class ToolCall:
    name: str
    arguments: dict
    text: str  # what Claude sees
    data: dict | None  # the same result as Python data, None after an error
    is_error: bool


@dataclass
class Answer:
    text: str
    tool_calls: list[ToolCall]


def server_parameters():
    """Describe how to start the MCP server as a subprocess."""
    # The MCP client passes on only a few basic variables, such as PATH, so the
    # warehouse settings must be named here. The Claude API key is not shared.
    settings = {
        name: value
        for name, value in os.environ.items()
        if name.startswith(("RETAILQ_", "PG"))
    }
    server = Path(__file__).with_name("server.py")
    return StdioServerParameters(
        command=sys.executable, args=[str(server)], env=settings
    )


async def ask(question, claude, warehouse, on_tool_call=None):
    """Run the tool-use loop until Claude answers.

    claude is an Anthropic client and warehouse is a connected MCP client.
    on_tool_call, if given, is called with each ToolCall as soon as it finishes.
    """
    # MCP and the Claude API describe tools with the same three fields.
    tools = [
        {
            "name": tool.name,
            "description": tool.description,
            "input_schema": tool.input_schema,
        }
        for tool in (await warehouse.list_tools()).tools
    ]
    messages = [{"role": "user", "content": question}]
    tool_calls = []

    # Every pass either returns or uses at least one tool call. At the limit,
    # tools are switched off, so the loop always ends.
    while True:
        limit_reached = len(tool_calls) >= MAX_TOOL_CALLS
        response = await claude.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=INSTRUCTIONS,
            tools=tools,
            tool_choice={"type": "none" if limit_reached else "auto"},
            output_config={"effort": "medium"},
            # Reuse the unchanged start of the conversation at a lower price.
            cache_control={"type": "ephemeral"},
            messages=messages,
        )

        if response.stop_reason == "end_turn":
            text = "".join(b.text for b in response.content if b.type == "text")
            return Answer(text, tool_calls)
        if response.stop_reason != "tool_use":
            # For example max_tokens or refusal: the reply is incomplete.
            raise RuntimeError(f"Claude stopped early: {response.stop_reason}")

        # The API has no memory, so keep Claude's reply for the next request.
        messages.append({"role": "assistant", "content": response.content})

        # Claude can ask for several tools at once. Each needs its own result.
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            if len(tool_calls) < MAX_TOOL_CALLS:
                result = await warehouse.call_tool(block.name, block.input)
                text = "".join(c.text for c in result.content if c.type == "text")
                is_error = bool(result.is_error)
                data = None if is_error else result.structured_content
                call = ToolCall(block.name, block.input, text, data, is_error)
                tool_calls.append(call)
                if on_tool_call:
                    on_tool_call(call)
            else:
                text, is_error = "Not run: no tool calls left.", True
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": text,
                    "is_error": is_error,
                }
            )
        if len(tool_calls) >= MAX_TOOL_CALLS:
            results.append({"type": "text", "text": LIMIT_REACHED})
        messages.append({"role": "user", "content": results})


def show(call):
    """Print one tool call, so a long question doesn't look frozen."""
    status = "error" if call.is_error else "ok"
    print(f"[{status}] {call.name}", call.arguments.get("name", ""))
    if call.name == "run_query":
        print(call.arguments.get("sql"))


async def main(question):
    print("Working on it. A broad question can take a minute.")
    async with (
        AsyncAnthropic() as claude,
        Client(server_parameters()) as warehouse,
    ):
        answer = await ask(question, claude, warehouse, on_tool_call=show)
    print(f"\n{answer.text}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('Usage: python agent.py "your question"')
    asyncio.run(main(sys.argv[1]))
