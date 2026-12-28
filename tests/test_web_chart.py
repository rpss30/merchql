"""Check chart choice against shapes the agent really returned in the evals."""

import pytest

from web.chart import choose_chart, tables_used


@pytest.mark.parametrize(
    "columns, row, count, kind, label",
    [
        (["net_sales"], [9.5], 1, "number", None),
        (["month", "net_sales"], [1, 9.5], 12, "line", 0),
        (["month_number", "net_sales"], [1, 9.5], 12, "line", 0),
        (["m", "net_sales"], ["2010-01", 9.5], 25, "line", 0),
        (["starting", "net_sales"], ["2010-01-01", 9.5], 25, "line", 0),
        (["year", "net_sales"], [2010, 9.5], 3, "columns", 0),
        (["country_name", "net_sales"], ["France", 9.5], 5, "bars", 0),
        (["customer_id", "net_sales"], [12345, 9.5], 10, "bars", 0),
        (["stock_code", "description", "net_sales"], ["85A", "CUP", 9.5], 10, "bars", 1),
        (["net_sales", "country_name"], [9.5, "France"], 5, "bars", 1),
        # Not clear enough to draw, so show the rows.
        (["customer_id", "net_sales", "orders"], [12345, 9.5, 3], 10, "table", None),
        (["product_name"], ["CUP"], 5, "table", None),
        (["pct", "customers", "total"], [41.6, 2445, 5875], 1, "table", None),
        (["year", "month", "net_sales"], [2010, 1, 9.5], 25, "table", None),
        (["country_name", "net_sales"], ["France", 9.5], 0, "table", None),
        (["country_name", "net_sales"], ["France", 9.5], 21, "table", None),
        (["country_name", "net_sales"], ["France", 9.5], 1, "table", None),
        (["country_name", "is_active"], ["France", True], 5, "table", None),
        (["country_name", "net_sales"], ["France", None], 5, "table", None),
        (["net_sales"], [None], 1, "table", None),
    ],
)
def test_chart_for_real_results(columns, row, count, kind, label):
    chart = choose_chart(columns, [row] * count)
    assert (chart["kind"], chart["label"]) == (kind, label)
    if kind != "table":
        assert row[chart["value"]] == 9.5


def test_one_missing_value_means_a_table():
    rows = [["France", 9.5], ["Spain", None]]
    assert choose_chart(["country_name", "net_sales"], rows)["kind"] == "table"


@pytest.mark.parametrize(
    "columns, row, count, main, kind",
    [
        (["country", "net_sales", "orders"], ["France", 9.5, 3], 5, "net_sales", "bars"),
        (["year", "days", "net_sales"], [2010, 9, 9.5], 3, "net_sales", "columns"),
        (["bought", "again", "rate_pct"], [4205, 2656, 9.5], 1, "rate_pct", "number"),
        # The answer here is the day, so a big number would hide it.
        (["day_name", "invoices"], ["Thursday", 9.5], 1, "invoices", "table"),
        # The name must be a column that holds numbers.
        (["country", "net_sales", "orders"], ["France", 9.5, 3], 5, "sales", "table"),
        (["country", "net_sales", "orders"], ["France", 9.5, 3], 5, "country", "table"),
    ],
)
def test_draws_the_main_column_when_there_are_several(columns, row, count, main, kind):
    chart = choose_chart(columns, [row] * count, main)
    assert chart["kind"] == kind
    if kind != "table":
        assert columns[chart["value"]] == main


def test_gaps_in_other_columns_do_not_matter():
    # The first month has no earlier month to compare with.
    rows = [[1, 9.5, None]] + [[month, 9.5, 0.1] for month in range(2, 13)]
    chart = choose_chart(["month", "net_sales", "change"], rows, "net_sales")
    assert chart == {"kind": "line", "label": 0, "value": 1}
    chart = choose_chart(["month", "net_sales", "change"], rows, "change")
    assert chart["kind"] == "table"


def test_one_figure_can_come_with_the_dates_it_covers():
    columns = ["rate_pct", "first_date", "last_date"]
    row = [9.5, "2009-12-01", "2011-12-09"]
    chart = choose_chart(columns, [row], "rate_pct")
    assert chart == {"kind": "number", "label": None, "value": 0}
    # One period is different: here the month is the answer.
    assert choose_chart(["month", "pct"], [[11, 9.5]], "pct")["kind"] == "table"


def test_tables_used_ignores_with_names():
    sql = """
        WITH monthly AS (SELECT * FROM shop.sales JOIN shop.dates USING (date_key))
        SELECT * FROM monthly JOIN shop.sales USING (date_key)
    """
    assert tables_used(sql) == ["shop.sales", "shop.dates"]
