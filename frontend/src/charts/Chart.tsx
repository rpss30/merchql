import type { AnswerData } from "../api";
import { formatPeriod, formatValue, formatCell, monthly } from "../format";
import { Bars } from "./Bars";
import { Columns } from "./Columns";
import { Figure } from "./Figure";
import { Line } from "./Line";

/** One bar, column or point, with its text ready to show. */
export type Point = {
  label: string;
  shortLabel: string;
  value: number;
  text: string;
  shortText: string;
};

/** Draw the chart that the server chose for an answer. */
export function Chart({ answer }: { answer: AnswerData }) {
  const { chart, fields, columns, rows } = answer;
  if (!chart || chart.value === null) return null;
  const { unit, currency } = fields;
  const value = chart.value;
  if (chart.kind === "number") {
    return <Figure text={formatValue(rows[0]![value], unit, currency)} />;
  }
  if (chart.label === null) return null;

  const position = chart.label;
  const isPeriod = chart.kind !== "bars";
  let column = columns[position]!;
  if (isPeriod && monthly(column, rows.map((row) => row[position]))) column = "month";

  const points = rows.map((row): Point => {
    const number = row[value] as number;
    const label = row[position];
    return {
      label: isPeriod ? formatPeriod(label, column) : formatCell(label, column),
      shortLabel: isPeriod ? formatPeriod(label, column, "short") : "",
      value: number,
      text: formatValue(number, unit, currency),
      shortText: formatValue(number, unit, currency, "short"),
    };
  });
  const name = `${fields.result_title}. ${fields.headline}`;
  const partial = fields.incomplete_period;

  if (chart.kind === "bars") return <Bars points={points} name={name} />;
  if (chart.kind === "columns") {
    return <Columns points={points} name={name} partial={partial} />;
  }
  const axisText = (tick: number) => formatValue(tick, unit, currency, "short");
  return <Line points={points} name={name} partial={partial} axisText={axisText} />;
}

/** Return the position of the value furthest from zero, which is highlighted. */
export function largest(points: Point[]): number {
  const sizes = points.map((point) => Math.abs(point.value));
  return sizes.indexOf(Math.max(...sizes));
}
