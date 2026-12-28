import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { DataTable } from "./DataTable";

const columns = [{ name: "country" }, { name: "orders" }];
const rows = [["Spain", 9], ["France", 100], ["Italy", null], ["Austria", 20]];
const firstCells = () =>
  screen.getAllByRole("row").slice(1).map((row) => row.firstElementChild!.textContent);

test("sorts numbers as numbers, both ways, with empty cells last", async () => {
  render(<DataTable columns={columns} rows={rows} />);
  expect(firstCells()).toEqual(["Spain", "France", "Italy", "Austria"]);

  await userEvent.click(screen.getByRole("button", { name: "Orders" }));
  expect(firstCells()).toEqual(["France", "Austria", "Spain", "Italy"]);
  expect(screen.getAllByRole("columnheader")[1]!.ariaSort).toBe("descending");

  await userEvent.click(screen.getByRole("button", { name: "Orders" }));
  expect(firstCells()).toEqual(["Spain", "Austria", "France", "Italy"]);
});

test("sorts text from A to Z first", async () => {
  render(<DataTable columns={columns} rows={rows} />);
  await userEvent.click(screen.getByRole("button", { name: "Country" }));
  expect(firstCells()).toEqual(["Austria", "France", "Italy", "Spain"]);
});

test("numbers in a column have the same number of decimals", () => {
  const sales = [["A", 293431.2], ["B", 84811.56], ["C", 7]];
  const { rerender } = render(
    <DataTable columns={[{ name: "shop" }, { name: "sales" }]} rows={sales} />,
  );
  const cells = () => screen.getAllByRole("cell").map((cell) => cell.textContent);
  expect(cells()).toEqual(["A", "293,431.20", "B", "84,811.56", "C", "7.00"]);
  // Whole numbers stay whole, and tiny ones aren't rounded away to 0.00.
  rerender(<DataTable columns={[{ name: "orders" }]} rows={[[1200], [7]]} />);
  expect(cells()).toEqual(["1,200", "7"]);
  rerender(<DataTable columns={[{ name: "share" }]} rows={[[0.0042], [0.5]]} />);
  expect(cells()).toEqual(["0.0042", "0.5"]);
});

test("says so when there are no rows", () => {
  render(<DataTable columns={columns} rows={[]} />);
  expect(screen.getByText("No rows came back.")).toBeTruthy();
});
