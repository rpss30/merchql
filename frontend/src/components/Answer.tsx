import { useState } from "react";
import type { AnswerData } from "../api";
import { Chart } from "../charts/Chart";
import { formatPeriod, formatValue } from "../format";
import { DataTable } from "./DataTable";
import styles from "./Answer.module.css";

type Props = {
  answer: AnswerData;
  busy: boolean;
  onAsk: (question: string) => void;
  onExplain: () => void;
};

/** Return how to write the main column, with its unit, and periods, in words. */
function cellFormat({ chart, columns, fields }: AnswerData) {
  const main = chart?.value ?? columns.indexOf(fields.main_column ?? "");
  const hasPeriods = chart?.kind === "line" || chart?.kind === "columns";
  return (value: unknown, position: number) => {
    if (position === main) return formatValue(value, fields.unit, fields.currency);
    const column = columns[position]!;
    if (hasPeriods && position === chart!.label) return formatPeriod(value, column);
    return null;
  };
}

/** The answer in words, its chart or table, and other ways to ask. */
export function Answer({ answer, busy, onAsk, onExplain }: Props) {
  const [asTable, setAsTable] = useState(false);
  const { fields, chart, columns, rows, truncated } = answer;
  const isFigure = chart?.kind === "number";
  const hasChart = chart !== null && chart.kind !== "table";
  // A single figure already says it all, unless it came with other columns.
  const needsCard = answer.sql !== null && (!isFigure || columns.length > 1);

  const table = (
    <DataTable
      columns={columns.map((name) => ({ name }))}
      rows={rows}
      format={cellFormat(answer)}
    />
  );
  const explain = answer.sql !== null && (
    <div className={styles.meaning}>
      <span>{fields.assumption ?? fields.period}</span>
      <button onClick={onExplain}>How I read this</button>
    </div>
  );

  return (
    <div className={styles.answer}>
      {isFigure && <Chart answer={answer} />}
      <h2>{fields.headline}</h2>
      <p>{fields.details}</p>

      {needsCard ? (
        <div className={styles.card}>
          <header>
            <strong>{fields.result_title}</strong>
            {hasChart && !isFigure && (
              <div className={styles.switch}>
                <button aria-pressed={!asTable} onClick={() => setAsTable(false)}>
                  Chart
                </button>
                <button aria-pressed={asTable} onClick={() => setAsTable(true)}>
                  Table
                </button>
              </div>
            )}
          </header>
          {hasChart && !isFigure && !asTable ? <Chart answer={answer} /> : table}
          {truncated && (
            <p className={styles.cut}>
              Only the first {rows.length} rows came back. There are more.
            </p>
          )}
          {explain}
        </div>
      ) : (
        explain && <div className={styles.card}>{explain}</div>
      )}

      {fields.alternatives.length > 0 && (
        <div className={styles.others}>
          <p>You could also ask</p>
          <div>
            {fields.alternatives.map(({ label, question }) => (
              <button
                key={question}
                className="pill"
                title={question}
                disabled={busy}
                onClick={() => onAsk(question)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
