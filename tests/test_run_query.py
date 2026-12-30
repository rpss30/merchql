"""Check run_query and each of its guardrails, without an LLM."""

import pytest
from mcp.server.mcpserver.exceptions import ToolError

import server
from server import run_query


def setting(name):
    """Read a Postgres setting as a query sent through run_query sees it."""
    return run_query(f"SELECT current_setting('{name}')")["rows"][0][0]


@pytest.mark.warehouse
def test_select_returns_columns_and_rows():
    result = run_query(
        "SELECT country_name, market FROM mart.dim_country "
        "WHERE country_name = 'Germany'"
    )
    assert result["columns"] == ["country_name", "market"]
    assert [list(row) for row in result["rows"]] == [["Germany", "International"]]
    assert result["returned_row_count"] == 1
    assert result["truncated"] is False


@pytest.mark.warehouse
def test_no_rows_still_returns_the_columns():
    result = run_query("SELECT country_name, market FROM mart.dim_country WHERE false")
    assert result["columns"] == ["country_name", "market"]
    assert result["rows"] == []
    assert result["truncated"] is False


@pytest.mark.warehouse
@pytest.mark.parametrize(
    "sql",
    [
        "WITH a AS (SELECT 1 AS n) SELECT n FROM a",
        "SELECT 1 UNION SELECT 1",
        "SELECT 1;",
        "SELECT 1; -- a comment",
        "SELECT 1 WHERE 'delete' LIKE 'd%'",
    ],
)
def test_other_valid_queries_are_allowed(sql):
    assert run_query(sql)["rows"][0][0] == 1


# --- SQL check ---


@pytest.mark.parametrize(
    "sql, message",
    [
        ("DELETE FROM mart.fact_sales WHERE false", "Only SELECT"),
        ("DROP TABLE mart.no_such_table", "Only SELECT"),
        (
            "WITH d AS (DELETE FROM mart.fact_sales WHERE false RETURNING *) "
            "SELECT * FROM d",
            "inside WITH",
        ),
        ("SELECT 1 AS n INTO mart.new_table", "Only SELECT"),
        ("SELECT 1; SELECT 2", "exactly one"),
        ("", "exactly one"),
        ("SELECT set_config('statement_timeout', '0', false)", "set_config"),
        ("SELECT pg_catalog.SET_CONFIG('a.b', '0', false)", "set_config"),
        ("SELECT FROM WHERE (", "Could not parse"),
    ],
)
def test_sql_check_rejects(sql, message):
    with pytest.raises(ToolError, match=message):
        run_query(sql)


# --- Database layers behind the check ---


@pytest.mark.warehouse
def test_hidden_write_is_refused_even_without_the_sql_check(monkeypatch):
    monkeypatch.setattr(server, "check_sql", lambda sql: None)
    with pytest.raises(ToolError, match="read-only transaction"):
        run_query(
            "WITH d AS (DELETE FROM mart.fact_sales WHERE false RETURNING *) "
            "SELECT * FROM d"
        )


@pytest.mark.warehouse
def test_queries_run_read_only_with_a_time_limit():
    assert setting("transaction_read_only") == "on"
    assert setting("statement_timeout") == "10s"


@pytest.mark.warehouse
def test_staging_cannot_be_read():
    with pytest.raises(ToolError, match="permission denied"):
        run_query("SELECT * FROM staging.transactions")


@pytest.mark.warehouse
def test_slow_query_is_stopped(monkeypatch):
    monkeypatch.setattr(server, "TIMEOUT_SECONDS", 1)
    with pytest.raises(ToolError, match="1-second limit"):
        run_query("SELECT pg_sleep(5)")


@pytest.mark.warehouse
@pytest.mark.parametrize(
    "sql",
    [
        # Many quick rows that are slow together.
        "SELECT n, pg_sleep(0.3) FROM generate_series(1, 10) AS n",
        # The first row turns the time limit off, inside SQL that the check can't see.
        """
        SELECT CASE WHEN n = 1
            THEN query_to_xml(
                'SELECT set_config(''statement_timeout'', ''0'', false)', true, true, ''
            )::text
            ELSE pg_sleep(3)::text END
        FROM generate_series(1, 2) AS n
        """,
    ],
)
def test_time_limit_covers_the_whole_query(monkeypatch, sql):
    monkeypatch.setattr(server, "TIMEOUT_SECONDS", 1)
    with pytest.raises(ToolError, match="exceeded the 1-second limit"):
        run_query(sql)


@pytest.mark.warehouse
def test_one_query_cannot_change_settings_for_the_next():
    # query_to_xml runs SQL held in a string, which the SQL check can't see.
    run_query(
        "SELECT query_to_xml("
        "'SELECT set_config(''statement_timeout'', ''0'', false)', "
        "true, true, '')"
    )
    assert setting("statement_timeout") == "10s"


# --- Row limit ---


@pytest.mark.warehouse
@pytest.mark.parametrize("available, truncated", [(200, False), (201, True)])
def test_row_limit(available, truncated):
    result = run_query(f"SELECT * FROM generate_series(1, {available})")
    assert result["returned_row_count"] == len(result["rows"]) == 200
    assert result["truncated"] is truncated
    assert ("message" in result) is truncated


@pytest.mark.warehouse
def test_wide_rows_are_cut_off_by_size():
    result = run_query("SELECT repeat('x', 1000) FROM generate_series(1, 100)")
    assert 0 < result["returned_row_count"] < 100
    assert result["truncated"] is True
    assert f"capped at {result['returned_row_count']} rows" in result["message"]


@pytest.mark.warehouse
def test_one_huge_value_is_refused():
    with pytest.raises(ToolError, match="too large"):
        run_query("SELECT repeat('x', 5000000)")


# --- Errors the model can act on ---


@pytest.mark.warehouse
def test_rows_past_the_size_limit_are_never_read():
    # Row 3 would fail, so this only works if reading stops at the limit.
    result = run_query(
        "SELECT CASE WHEN n < 3 THEN repeat('x', 20000) ELSE (1 / (n - n))::text END "
        "FROM generate_series(1, 5) AS n"
    )
    assert result["returned_row_count"] == 1
    assert result["truncated"] is True


@pytest.mark.warehouse
def test_query_that_needs_too_much_memory_can_be_fixed():
    with pytest.raises(ToolError, match="too much memory"):
        run_query("SELECT repeat('x', 2000000000)")


@pytest.mark.warehouse
def test_misspelled_column_is_named_and_the_next_query_works():
    with pytest.raises(ToolError, match='"revenue" does not exist'):
        run_query("SELECT revenue FROM mart.fact_sales")
    assert run_query("SELECT 1")["rows"][0][0] == 1


def test_unreachable_database_gives_a_clear_error(monkeypatch):
    monkeypatch.setenv("PGPORT", "1")  # nothing listens here
    with pytest.raises(ToolError, match="unavailable"):
        run_query("SELECT 1")
