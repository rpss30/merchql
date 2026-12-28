import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { answerWith } from "../test-data";
import { Chart } from "./Chart";

const share = (element: Element) =>
  Number((element as HTMLElement).style.getPropertyValue("--share"));

test("bars are as long as their values and show them as text", () => {
  const rows = [["Ireland", 600], ["France", 300]];
  const chart = { kind: "bars", label: 0, value: 1 } as const;
  render(<Chart answer={answerWith(["country", "net_sales"], rows, chart)} />);
  const [ireland, france] = screen.getAllByRole("listitem");
  expect(ireland!.textContent).toBe("Ireland£600.00");
  expect(share(within(ireland!).getByTestId("bar"))).toBe(1);
  expect(share(within(france!).getByTestId("bar"))).toBe(0.5);
});

test("negative bars go left of zero on the same scale", () => {
  const rows = [["Lamp", -300], ["Mug", 100]];
  const chart = { kind: "bars", label: 0, value: 1 } as const;
  render(<Chart answer={answerWith(["product", "change"], rows, chart)} />);
  const [lamp, mug] = screen.getAllByTestId("bar");
  expect(lamp!.dataset.side).toBe("negative");
  expect(mug!.dataset.side).toBe("positive");
  expect(share(lamp!)).toBe(0.75);
  expect(share(mug!)).toBe(0.25);
});

test("bars with long names say so, because phones give those their own line", () => {
  const chart = { kind: "bars", label: 0, value: 1 } as const;
  const draw = (name: string) =>
    render(<Chart answer={answerWith(["a", "b"], [[name, 1], ["Mug", 2]], chart)} />)
      .container.querySelector("ul")!.dataset.names;
  expect(draw("Ireland")).toBe("short");
  expect(draw("White hanging heart T-light holder")).toBe("long");
});

test("bars that are all zero have no length", () => {
  const chart = { kind: "bars", label: 0, value: 1 } as const;
  render(<Chart answer={answerWith(["a", "b"], [["x", 0], ["y", 0]], chart)} />);
  expect(screen.getAllByTestId("bar").map(share)).toEqual([0, 0]);
});

test("columns show each period, and mark one that is incomplete", () => {
  const rows = [[2010, 9156080], [2011, 8000000]];
  const chart = { kind: "columns", label: 0, value: 1 } as const;
  const fields = { incomplete_period: "To 9 December" };
  render(<Chart answer={answerWith(["year", "net_sales"], rows, chart, fields)} />);
  const items = screen.getAllByRole("listitem").map((item) => item.textContent);
  expect(items).toEqual(["£9.16M2010", "£8M2011To 9 December"]);
});

const months = Array.from({ length: 12 }, (_, n) => [n + 1, 1000 * (n + 1)]);

test("arrow keys read a line chart point by point", () => {
  const chart = { kind: "line", label: 0, value: 1 } as const;
  render(<Chart answer={answerWith(["month", "net_sales"], months, chart)} />);
  const line = screen.getByRole("slider");
  fireEvent.keyDown(line, { key: "ArrowRight" });
  expect(line.getAttribute("aria-valuetext")).toBe("January: £1,000");
  fireEvent.keyDown(line, { key: "ArrowRight" });
  expect(line.getAttribute("aria-valuetext")).toBe("February: £2,000");
  fireEvent.keyDown(line, { key: "End" });
  fireEvent.keyDown(line, { key: "ArrowRight" });
  expect(line.getAttribute("aria-valuetext")).toBe("December: £12,000");
});

test("an incomplete last point is drawn differently and labelled", () => {
  const chart = { kind: "line", label: 0, value: 1 } as const;
  const answer = answerWith(["month", "net_sales"], months, chart);
  const { container, rerender } = render(<Chart answer={answer} />);
  expect(container.querySelector("[data-partial]")).toBeNull();
  answer.fields.incomplete_period = "9 days only";
  rerender(<Chart answer={{ ...answer }} />);
  expect(container.querySelector("[data-partial]")).not.toBeNull();
  expect(screen.getByText("9 days only")).toBeTruthy();
});

test("a single figure is shown large, with its unit", () => {
  const chart = { kind: "number", label: null, value: 0 } as const;
  const answer = answerWith(["rate"], [[3.65]], chart, { unit: "percent" });
  render(<Chart answer={answer} />);
  expect(screen.getByTestId("figure").textContent).toBe("3.65%");
});
