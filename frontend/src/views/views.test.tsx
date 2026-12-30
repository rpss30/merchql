import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import * as api from "../api";
import { CONTENT } from "../test-data";
import { BreakIt } from "./BreakIt";
import { Data } from "./Data";
import { HowItWorks } from "./HowItWorks";

vi.mock("../api", async (original) => ({
  ...(await original<typeof api>()),
  getTables: vi.fn(),
  getRows: vi.fn(),
  runAttack: vi.fn(),
}));

const TABLES = [
  {
    name: "sales",
    row_count: 1021272,
    columns: [{ column: "sale_id", type: "integer" }],
    notes: "One row per line.\n\n- sale_id: the key",
  },
  { name: "shops", row_count: 2, columns: [{ column: "shop", type: "text" }] },
];

beforeEach(() => {
  vi.mocked(api.getTables).mockReset().mockResolvedValue(TABLES);
  vi.mocked(api.getRows)
    .mockReset()
    .mockImplementation(async (table) =>
      table === "sales"
        ? { columns: ["sale_id"], rows: [[1], [2]], truncated: true }
        : { columns: ["shop"], rows: [["North"], ["South"]], truncated: false },
    );
  vi.mocked(api.runAttack).mockReset();
});

test("lists the largest table first, and opens it", async () => {
  vi.mocked(api.getTables).mockResolvedValue([...TABLES].reverse());
  render(<Data />);
  await screen.findByRole("heading", { name: "sales" });
  const names = within(screen.getByRole("navigation")).getAllByRole("button");
  expect(names.map((name) => name.textContent)).toEqual(["sales1,021,272", "shops2"]);
});

test("shows a table with its notes, types and size", async () => {
  render(<Data />);
  await screen.findByText("First 2 of 1,021,272 rows, read-only");
  expect(screen.getByText(/One row per line/)).toBeTruthy();
  expect(screen.getByRole("columnheader").textContent).toContain("sale_id");
  expect(screen.getByRole("columnheader").textContent).toContain("integer");
});

test("switches to another table, and copes without notes", async () => {
  render(<Data />);
  await userEvent.click(await screen.findByRole("button", { name: /shops/ }));
  await screen.findByText("All 2 rows, read-only");
  expect(screen.getByRole("cell", { name: "North" })).toBeTruthy();
  expect(screen.queryByText(/One row per line/)).toBeNull();
});

test("a slow table does not replace the one chosen after it", async () => {
  let finishSales = (_: api.TableRows) => {};
  vi.mocked(api.getRows).mockImplementationOnce(
    () => new Promise((resolve) => (finishSales = resolve)),
  );
  render(<Data />);
  await userEvent.click(await screen.findByRole("button", { name: /shops/ }));
  await screen.findByRole("cell", { name: "North" });
  finishSales({ columns: ["sale_id"], rows: [[1]], truncated: true });
  await new Promise((resolve) => setTimeout(resolve));
  expect(screen.getByRole("cell", { name: "North" })).toBeTruthy();
});

test("a failed table can be loaded again", async () => {
  vi.mocked(api.getTables).mockRejectedValueOnce(
    new api.ApiError("unavailable", "The database is down."),
  );
  render(<Data />);
  expect((await screen.findByRole("alert")).textContent).toContain("The database is down.");
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  await screen.findByText("First 2 of 1,021,272 rows, read-only");
});

test("an attack shows its SQL, then the server's exact message and why", async () => {
  vi.mocked(api.runAttack).mockResolvedValue({
    is_error: true,
    output: "Only SELECT queries are allowed.",
    row_count: null,
    seconds: 0.01,
  });
  render(<BreakIt attacks={CONTENT.attacks} />);
  expect(screen.queryByText("Blocked")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: /Hide a delete/ }));
  expect(screen.getByTestId("sql").textContent).toBe("DELETE FROM shop.sales");
  await screen.findByText("Blocked");
  expect(screen.getByText("Only SELECT queries are allowed.")).toBeTruthy();
  expect(screen.getByText("The role can't delete.")).toBeTruthy();
});

test("brings the result into view, as it is below the attacks on a phone", async () => {
  const scroll = vi.spyOn(Element.prototype, "scrollIntoView");
  vi.mocked(api.runAttack).mockReturnValue(new Promise(() => {}));
  render(<BreakIt attacks={CONTENT.attacks} />);
  expect(scroll).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: /Hide a delete/ }));
  expect(scroll).toHaveBeenCalled();
});

test("an attack that is allowed says how much came back", async () => {
  vi.mocked(api.runAttack).mockResolvedValue({
    is_error: false,
    output: "Results were capped at 200 rows.",
    row_count: 200,
    seconds: 0.4,
  });
  render(<BreakIt attacks={CONTENT.attacks} />);
  await userEvent.click(screen.getByRole("button", { name: /Hide a delete/ }));
  await screen.findByText("Allowed, but cut to 200 rows");
});

test("an attack refused for coming too fast shows the server's message", async () => {
  vi.mocked(api.runAttack).mockRejectedValue(
    new api.ApiError("visitor_limit", "Too many attacks. Try again in 2 minutes."),
  );
  render(<BreakIt attacks={CONTENT.attacks} />);
  await userEvent.click(screen.getByRole("button", { name: /Hide a delete/ }));
  expect((await screen.findByRole("alert")).textContent).toContain("Too many attacks");
});

test("shows the average and every run of the evals, with both links", () => {
  render(<HowItWorks {...CONTENT} />);
  const [first, second] = screen.getAllByTestId("eval");
  expect(within(first!).getByText("99%")).toBeTruthy();
  expect(within(first!).getByText("29, 30 and 30 of 30")).toBeTruthy();
  expect(within(second!).getByText("88%")).toBeTruthy();
  expect(screen.getByRole<HTMLAnchorElement>("link", { name: /GitHub/ }).href).toBe(
    CONTENT.links.github,
  );
  expect(screen.getByRole<HTMLAnchorElement>("link", { name: /LinkedIn/ }).href).toBe(
    CONTENT.links.linkedin,
  );
});

test("credits the dataset, its licence and what was changed", () => {
  render(<HowItWorks {...CONTENT} />);
  const { source } = CONTENT;
  expect(screen.getByRole<HTMLAnchorElement>("link", { name: source.name }).href).toBe(
    source.url,
  );
  expect(
    screen.getByRole<HTMLAnchorElement>("link", { name: source.licence }).href,
  ).toBe(source.licence_url);
  expect(screen.getByText(/Lee, A\. \(2020\)/).textContent).toContain(source.changes);
});
