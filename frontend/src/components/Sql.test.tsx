import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { Sql } from "./Sql";

test("colours the parts of a query without changing its text", () => {
  const sql = "SELECT 'it''s from <b>' AS x, 20 -- select me\nFROM t1 WHERE a > 1.5";
  const { container } = render(<Sql text={sql} />);
  expect(container.textContent).toBe(sql);
  const parts = [...container.querySelectorAll("[data-kind]")].map((part) => [
    (part as HTMLElement).dataset.kind,
    part.textContent,
  ]);
  expect(parts).toEqual([
    ["keyword", "SELECT"],
    ["string", "'it''s from <b>'"],
    ["keyword", "AS"],
    ["number", "20"],
    ["comment", "-- select me"],
    ["keyword", "FROM"],
    ["keyword", "WHERE"],
    ["number", "1.5"],
  ]);
});
