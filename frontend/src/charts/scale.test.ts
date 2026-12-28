import { expect, test } from "vitest";
import { niceTicks } from "./scale";

test.each([
  [0, 1427125, [0, 500000, 1000000, 1500000]],
  [-54810, 0, [-60000, -40000, -20000, 0]],
  [0, 0.3, [0, 0.1, 0.2, 0.3]],
])("niceTicks(%s, %s)", (min, max, ticks) => {
  expect(niceTicks(min, max)).toEqual(ticks);
});

test("always covers the data, includes zero and stays short", () => {
  for (const [min, max] of [[5, 7], [-3, 4], [1e-7, 2e-7], [-9e9, -8e9], [99, 101], [0, 0]]) {
    const ticks = niceTicks(min!, max!);
    expect(ticks).toContain(0);
    expect(ticks[0]).toBeLessThanOrEqual(min!);
    expect(ticks.at(-1)).toBeGreaterThanOrEqual(max!);
    expect(ticks.length).toBeGreaterThanOrEqual(2);
    expect(ticks.length).toBeLessThanOrEqual(6);
  }
});
