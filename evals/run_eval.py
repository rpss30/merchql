"""Score the agent against questions with known answers.

Usage, from the project folder:
    python -m evals.run_eval evals/questions.jsonl retail_uk
    python -m evals.run_eval evals/questions.jsonl retail_uk --only q01 q10
    python -m evals.run_eval evals/questions.jsonl retail_uk \\
        --context contexts/retail_uk.md

The dataset name picks the connection settings in datasets.json.
"""

import argparse
import asyncio
import json
import os
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from itertools import permutations
from pathlib import Path

from anthropic import AsyncAnthropic
from mcp import Client

import agent
from agent import last_query

EVALS = Path(__file__).parent
QUESTIONS_AT_ONCE = 4


def clean(value):
    """Remove differences that don't matter: rounding and padding spaces."""
    if isinstance(value, (int, float)):
        return round(value, 2)
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, dict)):
        return str(value)  # Counter needs values that can't change
    return value


def rows_match(gold, actual, ordered=False):
    """Check that actual holds the gold rows, ignoring names and extra columns.

    Row order matters only if ordered is true. Extra or missing rows never match.
    """
    if len(gold) != len(actual):
        return False
    if not gold:
        return True
    gold = [tuple(clean(value) for value in row) for row in gold]
    actual = [[clean(value) for value in row] for row in actual]

    # Column names are ignored, so try each way of picking the agent's columns
    # to line up with the gold ones.
    for columns in permutations(range(len(actual[0])), len(gold[0])):
        picked = [tuple(row[column] for column in columns) for row in actual]
        # Counter compares the rows as an unordered collection, with duplicates.
        if picked == gold or (not ordered and Counter(picked) == Counter(gold)):
            return True
    return False


async def run_question(item, claude, warehouse):
    """Ask one question and return a record of what happened."""
    record = {**item, "status": "crashed"}
    spend = agent.Spend()
    try:
        # Gold SQL goes through the same tool, so both results have equal types.
        gold = await warehouse.call_tool("run_query", {"sql": item["gold_sql"]})
        if gold.is_error or gold.structured_content["truncated"]:
            raise RuntimeError(f"gold SQL is unusable: {gold.content[0].text[:300]}")
        record["gold_rows"] = gold.structured_content["rows"]

        answer = await agent.ask(
            item["question"], claude, warehouse, spend=spend
        )
    except Exception as error:
        # A lost connection or API error isn't a wrong answer, so keep it apart.
        record["error"] = f"{type(error).__name__}: {error}"
        return record
    finally:
        record["cost"] = spend.dollars  # a crash can cost money too

    query = last_query(answer.tool_calls)
    record["agent_sql"] = query.arguments["sql"] if query else None
    record["agent_rows"] = query.data["rows"] if query else None
    passed = query is not None and rows_match(
        record["gold_rows"], record["agent_rows"], item.get("ordered", False)
    )
    record["status"] = "passed" if passed else "failed"
    record["answer"] = answer.text
    record["fields"] = answer.fields
    record["tool_calls"] = [asdict(call) for call in answer.tool_calls]
    return record


async def run_all(items):
    """Run every question, a few at a time, and return the records in order."""
    slots = asyncio.Semaphore(QUESTIONS_AT_ONCE)

    async with (
        AsyncAnthropic() as claude,
        Client(agent.server_parameters()) as warehouse,
    ):

        async def run_one(item):
            async with slots:  # wait here until one of the slots is free
                record = await run_question(item, claude, warehouse)
            print(f"{record['id']} {record['status']}", flush=True)
            return record

        return await asyncio.gather(*(run_one(item) for item in items))


def score(records):
    """Describe how many answered questions passed. Crashes are not counted."""
    answered = [r for r in records if r["status"] != "crashed"]
    if not answered:
        return "no questions answered"
    passed = sum(r["status"] == "passed" for r in answered)
    return f"{passed}/{len(answered)} ({passed / len(answered):.0%})"


def print_report(records):
    held_out = [r for r in records if r.get("held_out")]
    tuning = [r for r in records if not r.get("held_out")]
    crashed = [r for r in records if r["status"] == "crashed"]

    print(f"\nAccuracy: {score(records)}")
    print(f"  tuning questions: {score(tuning)}")
    print(f"  held-out questions: {score(held_out)}")
    total = sum(r["cost"] for r in records)
    print(f"Cost: ${total:.2f}, ${total / len(records):.3f} per question")
    if crashed:
        print(f"  not scored, crashed: {len(crashed)}. Run these again.")

    for record in records:
        if record["status"] == "failed":
            print(f"\nFAILED {record['id']}")
            if record.get("held_out"):
                # Seeing the details would tempt us to tune for this question.
                print("  held out, details not shown")
                continue
            print(f"  question: {record['question']}")
            print(f"  gold rows: {str(record['gold_rows'])[:300]}")
            print(f"  agent rows: {str(record['agent_rows'])[:300]}")
            print(f"  agent SQL: {record['agent_sql']}")
        elif record["status"] == "crashed":
            print(f"\nCRASHED {record['id']}\n  {record['error']}")


def main():
    parser = argparse.ArgumentParser(description="Score the agent.")
    parser.add_argument("questions", type=Path, help="a .jsonl questions file")
    parser.add_argument("dataset", help="a name in datasets.json")
    parser.add_argument("--only", nargs="+", metavar="ID", help="run only these")
    parser.add_argument("--context", type=Path, help="a business context file")
    options = parser.parse_args()

    datasets = json.loads((EVALS.parent / "datasets.json").read_text())
    if options.dataset not in datasets:
        parser.error(f"unknown dataset. Choose from: {', '.join(datasets)}")
    # The agent passes these settings on to the MCP server it starts.
    os.environ.update(datasets[options.dataset])
    # Without --context this is the baseline, so drop the context file that
    # datasets.json or the shell names.
    os.environ.pop("MERCHQL_CONTEXT", None)
    if options.context:
        if not options.context.is_file():
            parser.error(f"no such context file: {options.context}")
        os.environ["MERCHQL_CONTEXT"] = str(options.context.resolve())

    items = [json.loads(line) for line in options.questions.read_text().splitlines()]
    if options.only:
        items = [item for item in items if item["id"] in options.only]
    if not items:
        parser.error("no questions to run")

    started = datetime.now()
    records = asyncio.run(run_all(items))
    print_report(records)

    results = EVALS / "results"
    results.mkdir(exist_ok=True)
    path = results / f"{options.dataset}_{started:%Y-%m-%d_%H%M%S}.json"
    run = {
        "started": started.isoformat(timespec="seconds"),
        "dataset": options.dataset,
        "questions_file": str(options.questions),
        "context_file": str(options.context) if options.context else None,
        "model": agent.MODEL,
        "instructions": agent.INSTRUCTIONS,
        "records": records,
    }
    path.write_text(json.dumps(run, indent=2, ensure_ascii=False))
    print(f"\nFull transcripts: {path}")


if __name__ == "__main__":
    main()
