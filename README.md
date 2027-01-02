# MerchQL

A store manager asks a sales question in plain English. An LLM agent answers it by writing SQL and running it on a Postgres warehouse, through an [MCP](https://modelcontextprotocol.io) server with three read-only, guarded tools.

**[Try the live demo](https://merchql.duckdns.org)**. You can ask about a UK gift shop's sales or [Amazon's Black Friday prices](https://merchql.duckdns.org/?data=amazon_us), or attack either database from the "Try to break it" page.

![The demo answering "Which country outside the UK is our best market?", then switching to the Amazon data and answering "Were the Black Friday deals real?"](docs/demo.gif)

Recorded on the live site, with the waits played at 3x speed.

## How it works

```mermaid
flowchart TB
    U[Manager] <--> W[Web page] <--> A[LLM agent]
    D[Another MCP host,<br/>such as Claude Desktop] <--> S
    A <--> S[MCP server<br/>list_tables<br/>describe_table<br/>run_query]
    S <-->|read-only role| M[(Gift shop<br/>mart)]
    S <-->|its own read-only role| P[(Amazon prices<br/>market)]
```

The agent and server contain no table names or business rules. Those live in one context file per warehouse, and `datasets.json` lists the warehouses. More detail: [design](docs/mcp-design.md), [data model](docs/data_model.md).

| Part | Where |
|---|---|
| MCP server | `server.py` |
| Agent | `agent.py` |
| Demo's web API, in FastAPI | `web/` |
| Demo's page, in React and TypeScript | `frontend/` |
| Containers and server guide | `Dockerfile`, `deploy/` |

## Guardrails

- **SELECT-only check:** a SQL parser rejects writes, multiple statements and settings changes.
- **Read-only role:** Postgres itself blocks writes, any table outside the chosen dataset, and access to other sessions.
- **Timeout:** queries stop after 10 seconds.
- **Size limit:** at most 200 rows and 30,000 characters, and the model is told when rows were cut off.
- **Cost limit:** at most 10 tool calls and 15 cents per question. Most cost 1 to 4 cents.
- **Clear errors:** a failed query returns what went wrong, so the model can fix it.

## Live demo

A switch changes between the two datasets. Each has its own database, read-only role and suggested questions, and both use the same agent and server code.

The demo is public, so it also needs limits on spending and abuse. Both datasets share them:

- **Daily budget:** $3 across all visitors. A question only starts if its largest possible cost still fits.
- **Visitor limits:** 5 questions in 10 minutes and 20 a day for each IP address. Two questions can run at once.
- **Time limit:** 90 seconds per question.
- **Private database:** Postgres has no open port and can't reach the internet.
- **Privacy:** questions are kept for 30 days. IP addresses are never stored, only a code made with a random key that changes every day.

It runs in Docker on a 2 GB server that it shares with another project, behind a Caddy proxy with HTTPS. Each container has a memory limit, and so does each Postgres process, so an oversized query gets an error instead of taking the server down. GitHub Actions tests every change and builds the image. Setup and operation: [deploy guide](deploy/README.md).

## Accuracy

Each question has gold SQL. The agent passes if the rows from its last successful query match the gold rows.

| Claude Sonnet 5.6, 30 questions | Run 1 | Run 2 | Run 3 | Average |
|---|---|---|---|---|
| Table and column names only | 27 | 26 | 26 | 88% |
| With business definitions added | 29 | 30 | 30 | **99%** |

- **What the definitions fix:** without them, the agent failed the same three questions every time, such as year-over-year growth, where it has to guess which periods to compare.
- **Held-out questions:** 8 of the 30 were kept out of tuning. The agent passed all of them in all six runs.
- **The one miss with definitions:** the numbers were right, but the agent returned a year as text, which the scorer counts as wrong.
- **Limits:** 30 questions is a small test, and each question has one clear answer. Real questions can be vaguer.

Transcripts are in [evals/results](evals/results). These runs are the files dated 27 December, before 18:50. A fourth run with definitions, after a field was added to the answer format, scored 30/30.

### Same agent, different company

To test that nothing is tied to the shop's data, the same agent and server ran on a [second warehouse](#second-warehouse-amazon-us) of Amazon prices, with no code changes. The [20 questions](evals/questions_amazon_us.jsonl) were committed before the first run and haven't been changed since.

| Claude Sonnet 5.6, 20 questions | Run 1 | Run 2 | Run 3 | Average |
|---|---|---|---|---|
| Table and column names only | 15 | 15 | 15 | 75% |
| With business definitions added | 20 | 20 | 20 | **100%** |

- **What the score depends on:** 15 questions state everything they need, and the agent passed them in all six runs. The other 5 use terms from the [context file](contexts/amazon_us.md), such as "usual price", so the 75% reflects that mix of questions.
- **The misses were different definitions, not broken queries:** without the file, the agent took "usual price" from other dates, such as November 1 to 19 instead of 5 to 18. It stated an assumption every time.
- **Limits:** the questions and definitions were written together, and no question was held out. In four [extra questions](evals/manual_questions_amazon_us.jsonl) read by hand, the agent said there was no revenue data and declined to forecast prices.

These runs are the `amazon_us` files in [evals/results](evals/results), dated January 1, 2027.

## Run it

You need Python 3.14, PostgreSQL 16 and an Anthropic account with API credits.

```bash
# Set up
git clone https://github.com/rpss30/merchql.git && cd merchql
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Build the warehouse
python scripts/download_data.py
python scripts/clean_data.py
scripts/build_database.sh

# Ask a question
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
export MERCHQL_CONTEXT=contexts/retail_uk.md
python agent.py "What % of our sales get returned?"

# Run the server on its own, in MCP Inspector (needs Node.js)
npx @modelcontextprotocol/inspector .venv/bin/python server.py

# Run the tests that need no warehouse, then the eval (20 questions, about 40 cents)
python -m pytest -m "not warehouse"
python -m evals.run_eval evals/questions.jsonl retail_uk --context contexts/retail_uk.md
```

To run the demo's web page, you also need Node.js 24. Build the [second warehouse](#second-warehouse-amazon-us) too, or only the gift shop half will work:

```bash
pip install -r requirements-web.txt
(cd frontend && npm ci && npm run build)
uvicorn --factory web.app:create_app --no-access-log   # then open http://localhost:8000
```

The database steps use the standard `PG*` variables. If your server requires passwords, set one for `merchql_reader` and add it to `~/.pgpass`.

## Data

[Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii), Chen, D. (2012), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). About 1 million invoice lines from a UK online retailer, December 2009 to 9 December 2011.

- **Duplicates:** 22,523 rows appear in both source sheets, and 11,812 more are exact copies. Both sets are removed.
- **Missing customers:** 22% of lines have no customer ID, so customer metrics cover 86.9% of gross sales.
- **Cancellations:** the data can't separate cancelled orders from returned goods, so they are reported together.
- **Not in the data:** cost, profit and stock.

### Second warehouse: Amazon US

A different company's data, to check that the same agent and server work on it unchanged. It is a separate database with its own tables and read-only role. Its scores are under [Accuracy](#accuracy).

```bash
python scripts/download_amazon_us.py
scripts/build_amazon_us.sh
python -m pytest   # every test; this needs both warehouses
python -m evals.run_eval evals/questions_amazon_us.jsonl amazon_us --context contexts/amazon_us.md   # about 30 cents
```

Source: FlyByAPIs (2026), [Amazon Products Dataset 2026 (US)](https://www.kaggle.com/datasets/flybyapis/amazon-products-dataset-2026-us), from the study [Are Black Friday deals real?](https://flybyapis.com/research/are-black-friday-deals-real/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 5,500 products and their daily prices from 1 November to 16 December 2026, collected by the publisher from Amazon product pages.

- **Left out:** product descriptions, images and links.
- **Brands:** four brands that differ only in capital letters are merged.
- **Suspect prices:** 22 prices more than 10 times above or below the product's median are kept and marked.
- **Not in the data:** sales, revenue, customers, cost and stock levels.
