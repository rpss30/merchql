/** Return round axis values that include zero and cover min to max. */
export function niceTicks(min: number, max: number): number[] {
  const low = Math.min(min, 0);
  const high = Math.max(max, 0);
  if (low === high) return [0, 1];

  // Take the smallest round step (1, 2, 5 or 10 times a power of ten) that
  // needs at most four steps.
  const rough = (high - low) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((n) => n * power).find((s) => s >= rough * 0.999)!;

  const ticks = [];
  for (let n = Math.floor(low / step); n <= Math.ceil(high / step - 1e-9); n++) {
    // Drop rounding noise such as 0.30000000000000004, and turn -0 into 0.
    ticks.push(Number((n * step).toPrecision(12)) + 0);
  }
  return ticks;
}
