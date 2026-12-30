"""MerchQL MCP server: read-only tools over a Postgres warehouse.

Which warehouse is set by MERCHQL_DB, MERCHQL_SCHEMA and MERCHQL_ROLE, so
nothing here is specific to one dataset. MERCHQL_CONTEXT can name a file of
business context for that warehouse.

The host starts this file and talks to it over stdin and stdout, so nothing
here may print to stdout. Logs go to stderr.
"""

import json
import logging
import os
from contextlib import closing
from pathlib import Path
from typing import Any

import psycopg
import sqlglot
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from psycopg.types.numeric import FloatLoader
from sqlglot import exp
from sqlglot.errors import ANSI_RESET, ANSI_UNDERLINE

logger = logging.getLogger("merchql")
mcp = MCPServer("merchql")

DATABASE = os.environ.get("MERCHQL_DB", "merchql")
SCHEMA = os.environ.get("MERCHQL_SCHEMA", "mart")
ROLE = os.environ.get("MERCHQL_ROLE", "merchql_reader")
CONTEXT_FILE = os.environ.get("MERCHQL_CONTEXT")

MAX_ROWS = 200
MAX_RESULT_CHARACTERS = 30_000
TIMEOUT_SECONDS = 10
UNAVAILABLE = "The warehouse is unavailable. Do not retry; tell the user."


def connect():
    """Open a new connection as the read-only role."""
    try:
        return psycopg.connect(dbname=DATABASE, user=ROLE, connect_timeout=5)
    except psycopg.OperationalError:
        logger.exception("could not connect to the warehouse")
        raise ToolError(UNAVAILABLE) from None


def check_sql(sql):
    """Raise a ToolError unless sql is one SELECT query that changes nothing.

    This gives the model an early, clear message. It is not the security
    boundary: the database role and read-only transaction are.
    """
    try:
        parsed = sqlglot.parse(sql, read="postgres")
    except sqlglot.errors.SqlglotError as error:
        # sqlglot underlines the problem with terminal codes. Strip them.
        message = str(error).replace(ANSI_UNDERLINE, "").replace(ANSI_RESET, "")
        raise ToolError(f"Could not parse the SQL: {message}") from None

    # A comment after the last semicolon is parsed as an extra, empty statement.
    statements = [s for s in parsed if s and not isinstance(s, exp.Semicolon)]
    if len(statements) != 1:
        raise ToolError("Send exactly one SQL statement per call.")

    query = statements[0]
    # exp.Query covers SELECT, UNION and queries that start with WITH.
    if not isinstance(query, exp.Query):
        raise ToolError("Only SELECT queries are allowed.")

    # Search the whole query, because a write can be hidden inside WITH.
    # exp.DML is INSERT, UPDATE, DELETE, MERGE and COPY. exp.Into is SELECT INTO.
    if query.find(exp.DML, exp.Into):
        raise ToolError("Only SELECT queries are allowed, including inside WITH.")

    # sqlglot labels functions it has no class for as Anonymous.
    for function in query.find_all(exp.Anonymous):
        if function.name.lower() == "set_config":
            raise ToolError("set_config is not allowed. Remove it from the query.")


def table_notes(name):
    """Return the context file's section about one table, or None."""
    if not CONTEXT_FILE:
        return None
    sections = Path(CONTEXT_FILE).read_text().split("\n## ")
    for section in sections[1:]:  # the first part is the file's introduction
        heading, _, body = section.partition("\n")
        if heading.strip() == name:
            return body.strip()
    return None


def read_rows(stream):
    """Return the leading rows that fit both limits, and whether more exist.

    The row limit alone isn't enough, because one text value can be huge.
    """
    rows, size = [], 0
    for row in stream:
        # default=str covers dates, which json can't write by itself.
        size += len(json.dumps(row, default=str))
        if len(rows) == MAX_ROWS or size > MAX_RESULT_CHARACTERS:
            return rows, True
        rows.append(row)
    return rows, False


@mcp.tool()
def list_tables() -> list[str]:
    """List all available tables in the warehouse.

    Call this first to discover available data. Use the returned
    schema-qualified table names when writing SQL.
    """
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT table_schema || '.' || table_name
            FROM information_schema.tables
            WHERE table_schema = %s
            ORDER BY table_name
            """,
            (SCHEMA,),
        ).fetchall()
    return [row[0] for row in rows]


@mcp.tool()
def describe_table(name: str) -> dict[str, Any]:
    """Show the columns and data types of an available warehouse table.

    Call this before writing SQL that references the table. If the result has
    notes, follow their definitions.
    """
    valid_names = list_tables()
    if name not in valid_names:
        raise ToolError(
            f"Unknown table '{name}'. Valid tables: {', '.join(valid_names)}"
        )

    with connect() as conn:
        rows = conn.execute(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_schema || '.' || table_name = %s
            ORDER BY ordinal_position
            """,
            (name,),
        ).fetchall()
    result = {
        "columns": [{"column": column, "type": data_type} for column, data_type in rows]
    }
    notes = table_notes(name)
    if notes:
        result["notes"] = notes
    return result


@mcp.tool()
def run_query(sql: str) -> dict[str, Any]:
    """Run a single read-only PostgreSQL SELECT query against the warehouse.

    Returns at most 200 rows, or fewer if they are very wide. Aggregate or
    filter in SQL when the data is large. If truncated is true, more rows exist
    than were returned.
    """
    check_sql(sql)

    try:
        with connect() as conn:
            conn.read_only = True
            # Return numeric columns as floats, so they become JSON numbers.
            conn.adapters.register_loader("numeric", FloatLoader)

            # force_rollback undoes the transaction even when the query succeeds.
            with conn.transaction(force_rollback=True):
                conn.execute(f"SET LOCAL statement_timeout = '{TIMEOUT_SECONDS}s'")

                # stream() receives one row at a time, so very wide rows can't
                # fill this server's memory. It is still a single statement, so
                # the time limit covers all of it. Closing it stops the query.
                cursor = conn.cursor()
                with closing(cursor.stream(sql)) as stream:
                    rows, truncated = read_rows(stream)

                # Column names arrive with the first row. If there were no rows,
                # a named cursor gets them without running the query again.
                if cursor.description is None:
                    cursor = conn.cursor(name="columns_only")
                    cursor.execute(sql)
                columns = [column.name for column in cursor.description]
    except psycopg.errors.QueryCanceled:
        raise ToolError(
            f"Query exceeded the {TIMEOUT_SECONDS}-second limit. Try filtering "
            "earlier, reducing the date range or aggregating before joining."
        ) from None
    # psycopg counts these as OperationalError too, but the warehouse is fine.
    except (
        psycopg.errors.OutOfMemory,
        psycopg.errors.ConfigurationLimitExceeded,
        psycopg.errors.ProgramLimitExceeded,
    ):
        raise ToolError(
            "The query needs too much memory or disk space. Try filtering or "
            "aggregating earlier, or selecting fewer columns and shorter text."
        ) from None
    except psycopg.OperationalError:
        logger.exception("lost the warehouse while running a query")
        raise ToolError(UNAVAILABLE) from None
    except psycopg.DatabaseError as error:
        raise ToolError(
            f"{error}\nFix the query and try again. Use list_tables and "
            "describe_table to check table and column names."
        ) from None

    if truncated and not rows:
        raise ToolError(
            "A single row is too large to return. Select fewer columns, "
            "or shorten long text."
        )
    result = {
        "columns": columns,
        "rows": rows,
        "returned_row_count": len(rows),
        "truncated": truncated,
    }
    if truncated:
        result["message"] = (
            f"Additional rows exist. Results were capped at {len(rows)} rows. "
            "Aggregate the results or apply more specific filters."
        )
    return result


if __name__ == "__main__":
    mcp.run()
