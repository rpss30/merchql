"""Choose how to draw a query result.

Fixed rules decide, not the model, so the same result always looks the same. The
model only names the main column when there are several.
Anything unclear is shown as a table, which is never wrong.
"""

import re

import sqlglot
from sqlglot import exp

PERIOD_WORDS = {"year", "quarter", "month", "week", "day", "date"}
CODE_WORDS = {"id", "key", "code", "number"}
PERIOD_VALUE = re.compile(r"\d{4}-\d{2}(-\d{2}.*)?")

LINE_FROM = 8  # with fewer periods, columns are easier to compare
MOST_BARS = 20


def is_number(value):
    # Python counts True as a number, but it isn't one here.
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_period(name, values):
    words = name.lower().split("_")
    if words[0] in PERIOD_WORDS or words[-1] in PERIOD_WORDS:
        return True
    return all(isinstance(v, str) and PERIOD_VALUE.fullmatch(v) for v in values)


def choose_chart(columns, rows, main_column=None):
    """Return the kind of chart and the positions of its label and value columns.

    main_column names the column to draw when several hold numbers.
    """
    table = {"kind": "table", "label": None, "value": None}
    if not rows:
        return table

    periods, codes, numbers, texts, unclear = [], [], [], [], []
    for position, name in enumerate(columns):
        values = [row[position] for row in rows]
        if is_period(name, values):
            periods.append(position)
        elif name.lower().split("_")[-1] in CODE_WORDS:
            codes.append(position)  # a customer number is a label, not an amount
        elif all(is_number(value) for value in values):
            numbers.append(position)
        elif all(isinstance(value, str) for value in values):
            texts.append(position)
        else:
            unclear.append(position)  # missing values, true/false, or a mix

    main = [position for position in numbers if columns[position] == main_column]
    if len(main) == 1:
        value = main[0]  # the table still shows the other columns
    elif len(numbers) == 1 and not unclear:
        value = numbers[0]
    else:
        return table

    if len(rows) == 1:
        # Two or more dates say what the figure covers. A single one is part of
        # the answer, as in "which month was best", so the table shows both.
        if texts or codes or len(periods) == 1:
            return table
        return {"kind": "number", "label": None, "value": value}

    if len(periods) + len(texts) > 1:
        return table
    if periods:
        kind = "line" if len(rows) >= LINE_FROM else "columns"
        return {"kind": kind, "label": periods[0], "value": value}
    labels = texts or codes
    if labels and len(rows) <= MOST_BARS:
        return {"kind": "bars", "label": labels[0], "value": value}
    return table


def tables_used(sql):
    """Return the tables a query reads, leaving out names defined by WITH."""
    query = sqlglot.parse_one(sql, dialect="postgres")
    with_names = {cte.alias for cte in query.find_all(exp.CTE)}
    names = [
        f"{table.db}.{table.name}" if table.db else table.name
        for table in query.find_all(exp.Table, bfs=False)
        if table.db or table.name not in with_names
    ]
    return list(dict.fromkeys(names))  # drops repeats and keeps the order
