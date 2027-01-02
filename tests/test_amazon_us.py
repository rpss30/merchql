"""Check the Amazon US warehouse, and that the same server works on it.

Run after scripts/build_amazon_us.sh.
"""

import json

import psycopg
import pytest

import server

pytestmark = pytest.mark.warehouse  # every test in this file

DATABASE = "merchql_amazon"
ROLE = "merchql_amazon_reader"

# WHERE false means these change nothing even if the role is set up wrongly.
FORBIDDEN = [
    "INSERT INTO market.products SELECT * FROM market.products WHERE false",
    "UPDATE market.daily_prices SET price = 1 WHERE false",
    "DELETE FROM market.daily_prices WHERE false",
    "CREATE TABLE market.test_table (id integer)",
    # No session has process ID 0, so these would stop nothing if allowed.
    "SELECT pg_cancel_backend(0)",
    "SELECT pg_terminate_backend(0)",
    "SELECT query FROM pg_stat_activity",
    "SELECT pg_stat_get_backend_activity(1)",
]


@pytest.fixture
def amazon(monkeypatch):
    """Point the server at this warehouse, using the eval runner's settings."""
    with open("evals/datasets.json") as file:
        settings = json.load(file)["amazon_us"]
    monkeypatch.setattr(server, "DATABASE", settings["MERCHQL_DB"])
    monkeypatch.setattr(server, "SCHEMA", settings["MERCHQL_SCHEMA"])
    monkeypatch.setattr(server, "ROLE", settings["MERCHQL_ROLE"])
    monkeypatch.setattr(server, "CONTEXT_FILE", None)


def refused(database, role, sql):
    """Run sql and check that the role's own permissions stop it."""
    with psycopg.connect(dbname=database, user=role) as connection:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute(sql)


def test_list_tables_returns_both_tables(amazon):
    assert server.list_tables() == ["market.daily_prices", "market.products"]


def test_describe_table_returns_the_price_columns(amazon):
    assert server.describe_table("market.daily_prices") == {
        "columns": [
            {"column": "product_id", "type": "text"},
            {"column": "price_date", "type": "date"},
            {"column": "price", "type": "numeric"},
            {"column": "list_price", "type": "numeric"},
            {"column": "discount_percent", "type": "smallint"},
            {"column": "is_available", "type": "boolean"},
            {"column": "is_suspect_price", "type": "boolean"},
        ]
    }


def test_run_query_joins_the_two_tables(amazon):
    result = server.run_query(
        "SELECT COUNT(*), COUNT(DISTINCT p.product_id) FROM market.daily_prices "
        "JOIN market.products AS p USING (product_id)"
    )
    assert result["rows"] == [(249878, 5500)]


def test_suspect_prices_are_marked_but_kept(amazon):
    result = server.run_query(
        "SELECT COUNT(*), COUNT(DISTINCT product_id), MAX(price) "
        "FROM market.daily_prices WHERE is_suspect_price"
    )
    assert result["rows"] == [(22, 5, 1299.99)]


def test_unknown_availability_stays_unknown(amazon):
    result = server.run_query(
        "SELECT COUNT(*) FROM market.daily_prices WHERE is_available IS NULL"
    )
    assert result["rows"] == [(1451,)]


def test_brands_that_differ_only_by_capitals_are_merged(amazon):
    result = server.run_query(
        "SELECT COUNT(DISTINCT brand), COUNT(DISTINCT LOWER(brand)) FROM market.products"
    )
    assert result["rows"] == [(3110, 3110)]


def test_a_tied_brand_spelling_keeps_its_capitals(amazon):
    result = server.run_query(
        "SELECT DISTINCT brand FROM market.products WHERE brand ILIKE 'vital proteins'"
    )
    assert result["rows"] == [("Vital Proteins",)]


@pytest.mark.parametrize("sql", FORBIDDEN)
def test_the_role_can_only_read(sql):
    refused(DATABASE, ROLE, sql)


def test_neither_role_can_read_the_other_warehouse():
    refused("merchql", ROLE, "SELECT 1 FROM mart.fact_sales LIMIT 1")
    refused(DATABASE, "merchql_reader", "SELECT 1 FROM market.products LIMIT 1")


def test_each_table_has_its_own_notes(amazon, monkeypatch):
    monkeypatch.setattr(server, "CONTEXT_FILE", "contexts/amazon_us.md")
    prices = server.describe_table("market.daily_prices")["notes"]
    products = server.describe_table("market.products")["notes"]
    assert "Real Black Friday discount" in prices
    assert "no sales, revenue" in products
    assert "Real Black Friday discount" not in products


def test_every_gold_query_returns_a_complete_result(amazon):
    with open("evals/questions_amazon_us.jsonl") as file:
        questions = [json.loads(line) for line in file]
    assert len({question["id"] for question in questions}) == 20
    for question in questions:
        result = server.run_query(question["gold_sql"])
        assert result["rows"] and not result["truncated"], question["id"]
