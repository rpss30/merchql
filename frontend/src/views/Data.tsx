import { useEffect, useState } from "react";
import { ApiError, getRows, getTables, type Table, type TableRows } from "../api";
import { DataTable } from "../components/DataTable";
import styles from "./Data.module.css";

const count = (number: number) => number.toLocaleString("en-GB");

/** Show `names` like this as code. The notes use no other formatting. */
function withCode(text: string) {
  return text
    .split("`")
    .map((part, index) => (index % 2 ? <code key={index}>{part}</code> : part));
}

/** What a table holds. The first line is the summary, and the rest folds away. */
function Notes({ text }: { text: string }) {
  const [summary, ...rest] = text.split("\n").filter((line) => line.trim());
  return (
    <>
      <p>{withCode(summary ?? "")}</p>
      {rest.length > 0 && (
        <details>
          <summary>Notes the agent reads about this table</summary>
          <ul>
            {rest.map((line, index) => {
              const isItem = line.startsWith("- ");
              return (
                <li key={index} className={isItem ? undefined : styles.plain}>
                  {withCode(isItem ? line.slice(2) : line)}
                </li>
              );
            })}
          </ul>
        </details>
      )}
    </>
  );
}

/** Browse the tables that the agent can read. */
export function Data() {
  const [tables, setTables] = useState<Table[]>([]);
  const [chosen, setChosen] = useState<Table | null>(null);
  const [rows, setRows] = useState<TableRows | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  // Load the list of tables, then the rows of the chosen one. `stale` drops a
  // slow reply that arrives after another table was chosen.
  useEffect(() => {
    let stale = false;
    async function load() {
      try {
        if (!chosen) {
          const list = await getTables();
          if (stale) return;
          // The largest table goes first, as it usually holds the main facts.
          list.sort((a, b) => b.row_count - a.row_count);
          setTables(list);
          setChosen(list[0] ?? null);
        } else {
          const result = await getRows(chosen.name);
          if (!stale) setRows(result);
        }
      } catch (error) {
        if (!stale) {
          setProblem(error instanceof ApiError ? error.message : "Something went wrong.");
        }
      }
    }
    setRows(null);
    setProblem(null);
    load();
    return () => {
      stale = true;
    };
  }, [chosen, attempt]);

  const failure = problem && (
    <div className={styles.problem} role="alert">
      <p>{problem}</p>
      <button className="pill" onClick={() => setAttempt(attempt + 1)}>
        Try again
      </button>
    </div>
  );
  if (!chosen) return failure || <p className={styles.loading}>Loading tables</p>;

  const types = new Map(chosen.columns.map(({ column, type }) => [column, type]));
  return (
    <div className={styles.data}>
      <nav className={`rise ${styles.tables}`} aria-label="Tables">
        <h2>Tables</h2>
        {tables.map((table) => (
          <button
            key={table.name}
            aria-current={table === chosen ? "true" : undefined}
            onClick={() => setChosen(table)}
          >
            {table.name}
            <span>{count(table.row_count)}</span>
          </button>
        ))}
      </nav>
      <section className={styles.sheet} aria-busy={!rows}>
        <header className="rise">
          <h1>{chosen.name}</h1>
          {chosen.notes && <Notes key={chosen.name} text={chosen.notes} />}
        </header>
        {failure}
        {!rows && !problem && <p className={styles.loading}>Loading rows</p>}
        {rows && (
          <DataTable
            key={chosen.name}
            raw
            columns={rows.columns.map((name) => ({ name, type: types.get(name) }))}
            rows={rows.rows}
          />
        )}
        {rows && (
          <footer>
            {rows.truncated
              ? `First ${rows.rows.length} of ${count(chosen.row_count)} rows, read-only`
              : `All ${rows.rows.length} rows, read-only`}
          </footer>
        )}
      </section>
    </div>
  );
}
