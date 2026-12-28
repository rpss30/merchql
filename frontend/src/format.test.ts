import { expect, test } from "vitest";
import { formatCell, formatPeriod, formatValue, monthly } from "./format";

test.each([
  [603117.33, "currency", "GBP", "£603,117"],
  [9.5, "currency", "GBP", "£9.50"],
  [519.76, "currency", "GBP", "£519.76"],
  [-54809.96, "currency", "GBP", "−£54,810"],
  [1200, "currency", "not a code", "1,200"],
  [1200, "currency", null, "1,200"],
  [3.65, "percent", null, "3.65%"],
  [41.6, "percent", "GBP", "41.6%"],
  [0.125, "fraction", null, "12.5%"],
  [1021272, "count", null, "1,021,272"],
  [0.0042, "count", null, "0.0042"],
  [22, "other", null, "22"],
  [null, "currency", "GBP", "–"],
  ["Thursday", "count", null, "Thursday"],
] as const)("formatValue(%s, %s, %s) is %s", (value, unit, currency, text) => {
  expect(formatValue(value, unit, currency)).toBe(text);
});

test.each([
  [1427124.54, "currency", "£1.43M"],
  [500000, "currency", "£500K"],
  [1500000, "currency", "£1.5M"],
  [0, "currency", "£0"],
  [-60000, "currency", "−£60K"],
  [-16.6, "currency", "−£17"],
  [2.5, "currency", "£2.5"],
  [8167, "count", "8.17K"],
  [5, "percent", "5%"],
] as const)("short formatValue(%s, %s) is %s", (value, unit, text) => {
  expect(formatValue(value, unit, "GBP", "short")).toBe(text);
});

test.each([
  ["2010-11", "month", "November 2010", "Nov 2010"],
  ["2010-11-01T00:00:00", "month_start", "November 2010", "Nov 2010"],
  ["2010-11-05", "day", "5 November 2010", "5 Nov 2010"],
  [11, "month", "November", "Nov"],
  [11, "month_number", "November", "Nov"],
  [2010, "year", "2010", "2010"],
  [3, "quarter", "Q3", "Q3"],
  [45, "week", "45", "45"],
  ["Thursday", "day_name", "Thursday", "Thursday"],
  [null, "month", "–", "–"],
])("formatPeriod(%s, %s)", (value, column, full, short) => {
  expect(formatPeriod(value, column)).toBe(full);
  expect(formatPeriod(value, column, "short")).toBe(short);
});

test("a list of first days is a list of months, whatever the column is called", () => {
  expect(monthly("starting", ["2010-11-01", "2010-12-01"])).toBe(true);
  expect(monthly("starting", ["2010-11-01", "2010-11-02"])).toBe(false);
  expect(monthly("starting", ["2010-11-01"])).toBe(false);
});

test.each([
  [12346, "customer_id", "12346"],
  [2010, "year", "2010"],
  [29359.65, "prior_year", "29,359.65"],
  [136922, "latest_year", "136,922"],
  [12346, "orders", "12,346"],
  [0.5, "share", "0.5"],
  ["2009-12-01T00:00:00", "full_date", "2009-12-01"],
  ["2009-12-01T07:45:00", "invoice_timestamp", "2009-12-01 07:45"],
  [true, "is_partial_month", "yes"],
  [null, "customer_key", "–"],
  [["a", 1], "list", '["a",1]'],
])("formatCell(%s, %s) is %s", (value, column, text) => {
  expect(formatCell(value, column)).toBe(text);
});
