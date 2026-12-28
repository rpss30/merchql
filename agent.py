"""Answer a question about a warehouse by letting Claude call the MCP tools.

Usage: python agent.py "What were total net sales in 2010?"
"""

import asyncio
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from anthropic import AsyncAnthropic
from mcp import Client, StdioServerParameters

MODEL = "claude-sonnet-5-6"
MAX_TOOL_CALLS = 10
MAX_ROWS_SHOWN = 20  # on the command line
MAX_OUTPUT_TOKENS = 4000  # per request, including thinking

# Dollars per million tokens for MODEL. Change these if the model changes.
INPUT_PRICE = 2.00
CACHE_WRITE_PRICE = 2.50
CACHE_READ_PRICE = 0.10
OUTPUT_PRICE = 10.00

# After ANSWER_BY dollars, Claude must answer with what it has. A request that
# could take one question past MAX_COST is never sent.
ANSWER_BY = 0.06
MAX_COST = 0.15

# General behaviour only. Facts about a dataset belong in describe_table.
INSTRUCTIONS = """\
You answer business questions by querying a PostgreSQL data warehouse with the \
tools provided. The person asking knows the business but not SQL.

- Look up the tables and columns you need before writing SQL. Don't guess names.
- Take every number in your answer from a query result. If you couldn't get the \
data, say so. Never invent results.
- Explore and check what you need first. Then make your last query return exactly \
what was asked for, with no extra rows or columns, and run nothing after it.
- If the question is ambiguous, choose a sensible default, state it, and offer \
one or two alternatives. Don't ask follow-up questions.
- If the data doesn't cover the question, say so. Don't forecast or extrapolate.
- Never present truncated results as complete.
- A follow-up question may rely on the earlier questions and answers.
- Use plain business language. The person sees the rows of your last query next to \
your answer, so don't list them again.
"""

# The final answer comes back as JSON with these fields, so a web page can show
# the definition and the alternatives separately from the text.
ANSWER_FIELDS = {
    "headline": {
        "type": "string",
        "description": "The answer in one sentence, with the key number.",
    },
    "details": {
        "type": "string",
        "description": "Other key numbers and any limit that could change the "
        "conclusion. Plain text, under 80 words. Empty if there is nothing to add.",
    },
    "assumption": {
        "type": ["string", "null"],
        "description": "If the question was ambiguous, how you read it, in one "
        "short sentence. Otherwise null.",
    },
    "alternatives": {
        "type": "array",
        "description": "If the question was ambiguous, one or two other readings. "
        "Otherwise empty.",
        "items": {
            "type": "object",
            "properties": {
                "label": {"type": "string", "description": "Two to five words."},
                "question": {
                    "type": "string",
                    "description": "The full question to ask for this reading.",
                },
            },
            "required": ["label", "question"],
            "additionalProperties": False,
        },
    },
    "measure": {
        "type": "string",
        "description": "What was measured and how it is defined.",
    },
    "period": {"type": "string", "description": "The dates the answer covers."},
    "breakdown": {
        "type": ["string", "null"],
        "description": "What each row of the last query stands for, or null if it "
        "returned one figure.",
    },
    "filters": {
        "type": ["string", "null"],
        "description": "What was left out or kept, other than dates, or null.",
    },
    "result_title": {
        "type": "string",
        "description": "A short title for the rows of the last query.",
    },
    "main_column": {
        "type": ["string", "null"],
        "description": "The column of the last query that holds the main number, "
        "spelled as in the result. Null if there is none.",
    },
    "unit": {
        "type": "string",
        "enum": ["currency", "percent", "fraction", "count", "other"],
        "description": "The unit of the main column. Use percent if 12.5 "
        "means 12.5%, and fraction if 0.125 means 12.5%.",
    },
    "currency": {
        "type": ["string", "null"],
        "description": "The three-letter currency code, or null if there is none.",
    },
    "incomplete_period": {
        "type": ["string", "null"],
        "description": "If the last row covers only part of a period, a label of a "
        "few words saying how much it covers. Otherwise null.",
    },
}
ANSWER_FORMAT = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": ANSWER_FIELDS,
        "required": list(ANSWER_FIELDS),
        "additionalProperties": False,
    },
}

LIMIT_REACHED = (
    "You have no tool calls left. Answer now from the results you have, "
    "and say what you could not determine."
)


@dataclass
class ToolCall:
    name: str
    arguments: dict
    text: str  # what Claude sees
    data: dict | None  # the same result as Python data, None after an error
    is_error: bool
    seconds: float = 0.0


@dataclass
class Answer:
    text: str
    tool_calls: list[ToolCall]
    fields: dict  # the values described in ANSWER_FIELDS


@dataclass
class Turn:
    """An earlier question in the same conversation."""

    question: str
    answer: str
    sql: str | None


class Spend:
    """Adds up what one question costs.

    The caller creates it, so the total is still known if the question fails.
    """

    def __init__(self):
        self.dollars = 0.0
        self.context_tokens = 0  # size of the conversation so far

    def add(self, usage):
        """Add the cost of one reply from the token counts the API returned."""
        written = usage.cache_creation_input_tokens or 0
        read = usage.cache_read_input_tokens or 0
        self.dollars += (
            usage.input_tokens * INPUT_PRICE
            + written * CACHE_WRITE_PRICE
            + read * CACHE_READ_PRICE
            + usage.output_tokens * OUTPUT_PRICE
        ) / 1_000_000
        self.context_tokens = (
            usage.input_tokens + written + read + usage.output_tokens
        )

    def could_reach(self, new_characters):
        """Return the total if the next request costs as much as it possibly can.

        Two characters per token is a deliberately high estimate, and it assumes
        that nothing can be read from the cache.
        """
        tokens = self.context_tokens + new_characters / 2
        most = tokens * CACHE_WRITE_PRICE + MAX_OUTPUT_TOKENS * OUTPUT_PRICE
        return self.dollars + most / 1_000_000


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


def start_conversation(history, question):
    """Return the messages for a question that may follow earlier ones.

    Only each earlier question, answer and final query are kept. Tool results
    would cost far more, and Claude can run a query again if it needs the rows.
    """
    messages = []
    for turn in history:
        answer = turn.answer
        if turn.sql:
            answer += f"\n\nQuery used:\n{turn.sql}"
        messages.append({"role": "user", "content": turn.question})
        messages.append({"role": "assistant", "content": answer})
    messages.append({"role": "user", "content": question})
    return messages


async def ask(
    question, claude, warehouse, on_tool_call=None, history=(), spend=None
):
    """Run the tool-use loop until Claude answers.

    claude is an Anthropic client and warehouse is a connected MCP client.
    on_tool_call, if given, is called with each ToolCall as soon as it finishes.
    history is a list of earlier Turns, and spend is a Spend to add the cost to.
    """
    spend = spend or Spend()
    # MCP and the Claude API describe tools with the same three fields.
    tools = [
        {
            "name": tool.name,
            "description": tool.description,
            "input_schema": tool.input_schema,
        }
        for tool in (await warehouse.list_tools()).tools
    ]
    messages = start_conversation(history, question)
    tool_calls = []
    limit_reached = False
    retried = False
    new_characters = len(json.dumps([INSTRUCTIONS, tools, ANSWER_FORMAT, messages]))

    # Every pass returns, uses at least one tool call or is the only retry. At a
    # limit, tools are switched off, so the loop always ends.
    while True:
        if spend.could_reach(new_characters) > MAX_COST:
            raise RuntimeError("The question reached its cost limit")
        response = await claude.messages.create(
            model=MODEL,
            max_tokens=MAX_OUTPUT_TOKENS,
            system=INSTRUCTIONS,
            tools=tools,
            tool_choice={"type": "none" if limit_reached else "auto"},
            output_config={"effort": "medium", "format": ANSWER_FORMAT},
            # Reuse the unchanged start of the conversation at a lower price.
            cache_control={"type": "ephemeral"},
            messages=messages,
        )
        spend.add(response.usage)
        new_characters = 0

        if response.stop_reason == "end_turn":
            fields = json.loads(
                [block.text for block in response.content if block.type == "text"][-1]
            )
            text = f"{fields['headline']}\n\n{fields['details']}".strip()
            return Answer(text, tool_calls, fields)
        if response.stop_reason == "schema_enforcement_failed" and not retried:
            # Rarely, the reply doesn't fit ANSWER_FORMAT. Asking again can work.
            retried = True
            continue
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
                started = time.monotonic()
                result = await warehouse.call_tool(block.name, block.input)
                text = "".join(c.text for c in result.content if c.type == "text")
                is_error = bool(result.is_error)
                data = None if is_error else result.structured_content
                seconds = time.monotonic() - started
                call = ToolCall(
                    block.name, block.input, text, data, is_error, seconds
                )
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
            new_characters += len(text)
        limit_reached = len(tool_calls) >= MAX_TOOL_CALLS or spend.dollars > ANSWER_BY
        if limit_reached:
            results.append({"type": "text", "text": LIMIT_REACHED})
        messages.append({"role": "user", "content": results})


def last_query(tool_calls):
    """Return the agent's last successful query, or None.

    Its rows are the ones shown to the person, and the ones the eval scores.
    """
    for call in reversed(tool_calls):
        if call.name == "run_query" and not call.is_error:
            return call
    return None


def show(call):
    """Print one tool call, so a long question doesn't look frozen."""
    status = "error" if call.is_error else "ok"
    print(f"[{status}] {call.name}", call.arguments.get("name", ""))
    if call.name == "run_query":
        print(call.arguments.get("sql"))


def show_answer(answer, spend):
    """Print the answer, how the question was read, and what it cost."""
    print(f"\n{answer.text}")
    if answer.fields["assumption"]:
        print(f"\nAssumption: {answer.fields['assumption']}")
    for other in answer.fields["alternatives"]:
        print(f"You could also ask: {other['question']}")
    query = last_query(answer.tool_calls)
    if query:
        print(f"\n{answer.fields['result_title']}")
        print(*query.data["columns"], sep=" | ")
        for row in query.data["rows"][:MAX_ROWS_SHOWN]:
            print(*row, sep=" | ")
        if len(query.data["rows"]) > MAX_ROWS_SHOWN:
            print(f"(first {MAX_ROWS_SHOWN} rows)")
    print(f"\nCost: ${spend.dollars:.3f}")


async def main(question):
    print("Working on it. A broad question can take a minute.")
    async with (
        AsyncAnthropic() as claude,
        Client(server_parameters()) as warehouse,
    ):
        spend = Spend()
        answer = await ask(
            question, claude, warehouse, on_tool_call=show, spend=spend
        )
    show_answer(answer, spend)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('Usage: python agent.py "your question"')
    asyncio.run(main(sys.argv[1]))
