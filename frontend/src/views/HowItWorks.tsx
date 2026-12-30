import { useRef } from "react";
import type { Content } from "../api";
import { useReveal } from "../useReveal";
import styles from "./HowItWorks.module.css";

const PATH = [
  ["You ask", "In plain English, with follow-ups."],
  ["The agent plans", "Claude Sonnet 5.6 picks tables and writes SQL."],
  ["The server checks", "An MCP server with three read-only tools inspects the query."],
  ["Postgres answers", "The rows go back to the agent, which writes the answer."],
];

const LAYERS = [
  [
    "Query check",
    "A SQL parser accepts exactly one SELECT, and rejects functions that change settings or reach outside the data.",
  ],
  [
    "Read-only role",
    "The database login can read the business tables and nothing else. If the check ever missed something, Postgres would still refuse it.",
  ],
  ["Time limit", "A query is stopped after 10 seconds, on a connection used only once."],
  [
    "Size limit",
    "At most 200 rows come back, with a message telling the agent that some are missing.",
  ],
  [
    "Spending limit",
    "Each question, each visitor and each day has its own cap, checked before the model is called.",
  ],
];

const percent = (runs: number[], total: number) =>
  Math.round((100 * runs.reduce((sum, run) => sum + run, 0)) / (runs.length * total));

const list = (runs: number[]) => `${runs.slice(0, -1).join(", ")} and ${runs.at(-1)}`;

type Props = Pick<Content, "evals" | "links" | "source">;

/** How a question is answered, what protects the data, and how it scored. */
export function HowItWorks({ evals, links, source }: Props) {
  const page = useRef<HTMLDivElement>(null);
  useReveal(page);
  return (
    <div className="page" ref={page}>
      <h1 className="reveal">How a question becomes an answer</h1>
      <p className="reveal">
        The agent never sees the whole database. It looks up the tables it needs,
        writes a query, and answers from the rows that come back.
      </p>
      <ol className={`reveal ${styles.path}`}>
        {PATH.map(([name, text]) => (
          <li key={name}>
            <b>{name}</b>
            <span>{text}</span>
          </li>
        ))}
      </ol>

      <h2 className="reveal">What protects the data</h2>
      <dl className={styles.layers}>
        {LAYERS.map(([name, text]) => (
          <div key={name} className="reveal">
            <dt>{name}</dt>
            <dd>{text}</dd>
          </div>
        ))}
      </dl>

      <h2 className="reveal">How often it gets the numbers right</h2>
      <p className={`reveal ${styles.soft}`}>
        {evals[0]?.total} questions, each with a checked answer, asked three times. One dot
        is one question, and each row is one run.
      </p>
      <div className={styles.evals}>
        {evals.map(({ label, runs, total }) => (
          <div key={label} className="reveal" data-testid="eval">
            <h3>
              <span>{label}</span>
              <b>{percent(runs, total)}%</b>
            </h3>
            {runs.map((right, run) => (
              <div key={run} className={styles.dots} aria-hidden="true">
                {Array.from({ length: total }, (_, n) => (
                  <i key={n} className={n < right ? undefined : styles.miss} />
                ))}
              </div>
            ))}
            <p className={styles.soft}>
              {list(runs)} of {total}
            </p>
          </div>
        ))}
      </div>
      <p className={`reveal ${styles.soft}`}>
        This is a small test. The questions, their checked answers and the scoring code
        are all in the repository.
      </p>

      <h2 className="reveal">Where the data comes from</h2>
      <p className={`reveal ${styles.source}`}>
        <a href={source.url}>{source.name}</a> by {source.author}, shared under{" "}
        <a href={source.licence_url}>{source.licence}</a>. {source.changes}
      </p>

      <p className={`reveal ${styles.links}`}>
        <a href={links.github}>Code on GitHub</a>
        <a href={links.linkedin}>Contact me on LinkedIn</a>
      </p>
    </div>
  );
}
