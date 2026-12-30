"""Check the MCP tools by calling them as ordinary functions."""

import pytest
from mcp.server.mcpserver.exceptions import ToolError

import server
from server import describe_table, list_tables

CONTEXT = "contexts/retail_uk.md"


@pytest.mark.warehouse
def test_list_tables_returns_the_five_mart_tables():
    assert list_tables() == [
        "mart.dim_country",
        "mart.dim_customer",
        "mart.dim_date",
        "mart.dim_product",
        "mart.fact_sales",
    ]


@pytest.mark.warehouse
def test_describe_table_returns_columns_and_types_in_order():
    # With no context file set, there are no notes. This is the eval baseline.
    assert describe_table("mart.dim_country") == {
        "columns": [
            {"column": "country_key", "type": "smallint"},
            {"column": "country_name", "type": "text"},
            {"column": "market", "type": "text"},
        ]
    }


@pytest.mark.warehouse
def test_every_table_has_its_own_notes(monkeypatch):
    monkeypatch.setattr(server, "CONTEXT_FILE", CONTEXT)
    notes = [describe_table(name)["notes"] for name in list_tables()]
    assert len(set(notes)) == 5
    assert "Average order value" in describe_table("mart.fact_sales")["notes"]
    assert not any("## " in note for note in notes)


@pytest.mark.warehouse
def test_a_table_missing_from_the_context_file_has_no_notes(monkeypatch, tmp_path):
    path = tmp_path / "context.md"
    path.write_text("# Intro\n\n## mart.fact_sales\n\nOne row per line.\n")
    monkeypatch.setattr(server, "CONTEXT_FILE", str(path))
    assert describe_table("mart.fact_sales")["notes"] == "One row per line."
    assert "notes" not in describe_table("mart.dim_date")


@pytest.mark.warehouse
@pytest.mark.parametrize(
    "name", ["mart.sales", "fact_sales", "staging.transactions", "x' OR '1'='1"]
)
def test_unknown_table_error_lists_valid_names(name):
    with pytest.raises(ToolError, match="mart.fact_sales"):
        describe_table(name)


def test_unreachable_database_gives_a_clear_error(monkeypatch):
    monkeypatch.setenv("PGPORT", "1")  # nothing listens here
    with pytest.raises(ToolError, match="unavailable"):
        list_tables()
