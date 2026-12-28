import { useState } from "react";
import { formatCell, heading, needsDecimals } from "../format";
import styles from "./DataTable.module.css";

export type Column = { name: string; type?: string };

type Props = {
  columns: Column[];
  rows: unknown[][];
  /** How to write a value. Null or no function means a plain format. */
  format?: (value: unknown, column: number) => string | null;
  /** Show the real column names and types, for browsing the database. */
  raw?: boolean;
};

const isEmpty = (value: unknown) => value === null || value === undefined;

function compare(a: unknown, b: unknown): number {
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b));
}

/** A table that sorts when you click a heading. */
export function DataTable({ columns, rows, format, raw = false }: Props) {
  const [sort, setSort] = useState<{ column: number; down: boolean } | null>(null);
  if (rows.length === 0) return <p className={styles.none}>No rows came back.</p>;

  const isNumeric = columns.map((_, column) =>
    rows.some((row) => typeof row[column] === "number"),
  );
  const twoDecimals = columns.map((_, column) =>
    needsDecimals(rows.map((row) => row[column])),
  );
  const sorted = [...rows];
  if (sort) {
    const { column, down } = sort;
    sorted.sort((a, b) => {
      // Empty cells go last whichever way the rest is sorted.
      if (isEmpty(a[column]) || isEmpty(b[column])) {
        return Number(isEmpty(a[column])) - Number(isEmpty(b[column]));
      }
      return compare(a[column], b[column]) * (down ? -1 : 1);
    });
  }

  function sortBy(column: number) {
    // Start with the largest number, or with A.
    const down = sort?.column === column ? !sort.down : isNumeric[column]!;
    setSort({ column, down });
  }

  return (
    <div className={`${styles.scroll} ${raw ? styles.raw : ""}`} tabIndex={0}>
      <table>
        <thead>
          <tr>
            {columns.map((column, index) => {
              const sorting = sort?.column === index ? sort : null;
              return (
                <th
                  key={index}
                  className={isNumeric[index] ? styles.number : undefined}
                  aria-sort={
                    sorting ? (sorting.down ? "descending" : "ascending") : undefined
                  }
                >
                  <button onClick={() => sortBy(index)}>
                    {raw ? column.name : heading(column.name)}
                    {column.type && <em>{column.type}</em>}
                    <span className={styles.arrow} aria-hidden="true">
                      {sorting && (sorting.down ? "▼" : "▲")}
                    </span>
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row, index) => (
            <tr key={index}>
              {columns.map((column, position) => {
                const value = row[position];
                const text =
                  format?.(value, position) ??
                  formatCell(value, column.name, twoDecimals[position]);
                return (
                  <td
                    key={position}
                    className={isNumeric[position] ? styles.number : undefined}
                    title={text.length > 40 ? text : undefined}
                  >
                    {text}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
