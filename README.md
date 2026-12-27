# RetailQ

A store manager asks a sales question in plain English. An LLM agent answers it by writing SQL and running it on a Postgres warehouse, through an [MCP](https://modelcontextprotocol.io) server with three read-only, guarded tools.

![The agent answering "What % of our sales get returned?"](docs/demo.gif)

## How it works

```mermaid
flowchart LR
    R[Raw data] --> C[Cleaning] --> M[(Star schema<br/>mart)]
    M <-->|read-only role| S[MCP server<br/>list_tables<br/>describe_table<br/>run_query]
    S <--> A[LLM agent, or another<br/>MCP host such as<br/>Claude Desktop]
    U[Manager] <--> A
```

The agent and server contain no table names or business rules. Those live in one context file per warehouse. More detail: [design](docs/mcp-design.md), [data model](docs/data_model.md).

## Guardrails

- **SELECT-only check:** a SQL parser rejects writes, multiple statements and settings changes.
- **Read-only role:** Postgres itself blocks writes and any table outside the five in `mart`.
- **Timeout:** queries stop after 10 seconds.
- **Row limit:** at most 200 rows, and the model is told when rows were cut off.
- **Clear errors:** a failed query returns what went wrong, so the model can fix it.

## Accuracy

Each question has gold SQL. The agent passes if the rows from its last successful query match the gold rows.

| Claude Sonnet 5.6 | Score |
|---|---|
| Table and column names only | 27/30 |
| With business definitions added | **29/30** |

Each score is from a single run, so a gap of one or two questions could be chance. An earlier version of the definitions scored 28/30. Eight questions are held out from tuning, including the one that still fails. Transcripts are in [evals/results](evals/results).

## Run it

You need Python 3.14, PostgreSQL 16 and an Anthropic account with API credits.

```bash
# Set up
git clone https://github.com/rpss30/retailq.git && cd retailq
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Build the warehouse
python scripts/download_data.py
python scripts/clean_data.py
scripts/build_database.sh

# Ask a question
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
export RETAILQ_CONTEXT=contexts/retail_uk.md
python agent.py "What % of our sales get returned?"

# Run the server on its own, in MCP Inspector (needs Node.js)
npx @modelcontextprotocol/inspector .venv/bin/python server.py

# Run the tests, then the eval (20 questions, about 40 cents)
python -m pytest
python -m evals.run_eval evals/questions.jsonl retail_uk --context contexts/retail_uk.md
```

The database steps use the standard `PG*` variables. If your server requires passwords, set one for `retailq_reader` and add it to `~/.pgpass`.

## Data

[Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii), Chen, D. (2012), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). About 1 million invoice lines from a UK online retailer, December 2009 to 9 December 2011.

- **Duplicates:** 22,523 rows appear in both source sheets, and 11,812 more are exact copies. Both sets are removed.
- **Missing customers:** 22% of lines have no customer ID, so customer metrics cover 86.9% of gross sales.
- **Cancellations:** the data can't separate cancelled orders from returned goods, so they are reported together.
- **Not in the data:** cost, profit and stock.

*A second dataset is planned.*
