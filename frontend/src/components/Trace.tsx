import { useEffect, useState } from "react";
import type { Step } from "../api";
import type { Turn } from "../useConversation";
import { Icon } from "./Icon";
import { Sql } from "./Sql";
import styles from "./Trace.module.css";

/** Say what a step found, such as "8 rows". */
function describe(step: Step): string {
  if (step.is_error) return "error";
  if (step.name === "describe_table") return step.arguments.name ?? "";
  const unit = step.name === "run_query" ? "row" : "table";
  return step.count === null ? "" : `${step.count} ${unit}${step.count === 1 ? "" : "s"}`;
}

/** Say what the agent is probably doing now, from the last step it finished. */
function next(last: Step | undefined): string {
  if (!last) return "Reading the question";
  if (last.is_error) return "Fixing the mistake";
  if (last.name === "list_tables") return "Choosing tables";
  return last.name === "describe_table" ? "Writing the query" : "Reading the result";
}

function StepRow({ step }: { step: Step }) {
  const [open, setOpen] = useState(false);
  const { sql, name } = step.arguments;
  return (
    <li>
      <button className={styles.step} aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name="chevron" />
        <b>{step.name}</b>
        <span className={step.is_error ? styles.error : undefined}>{describe(step)}</span>
        <i />
        <span className={styles.time}>{step.seconds.toFixed(2)} s</span>
      </button>
      {open && (
        <div className={styles.detail} data-testid="step-detail">
          <h3>Sent</h3>
          {sql ? <Sql text={sql} /> : <pre tabIndex={0}>{name ?? "Nothing"}</pre>}
          <h3>Came back</h3>
          <pre tabIndex={0}>{step.output}</pre>
        </div>
      )}
    </li>
  );
}

/** Three dots, what is happening, and the seconds so far if it is slow. */
function Working({ label }: { label: string }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setSeconds((seconds) => seconds + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className={styles.working}>
      <i />
      <i />
      <i />
      <span>{label}</span>
      {seconds >= 10 && <span className={styles.time}>{seconds} s so far</span>}
    </div>
  );
}

/** The agent's steps, printed like a receipt. It folds away after the answer. */
export function Trace({ turn }: { turn: Turn }) {
  const { steps, answer, problem } = turn;
  const running = !answer && !problem;
  const [open, setOpen] = useState(false);
  const shown = open || !answer;

  return (
    <div>
      {answer && (
        <button className={styles.toggle} aria-expanded={open} onClick={() => setOpen(!open)}>
          <Icon name="chevron" />
          {open ? "Hide work" : "Show work"}
        </button>
      )}
      {shown && (running || steps.length > 0) && (
        <div className={styles.shadow}>
          <div className={styles.receipt}>
            <ol>
              {steps.map((step, index) => (
                <StepRow key={index} step={step} />
              ))}
            </ol>
            {running && <Working label={next(steps.at(-1))} />}
            {answer && (
              <div className={styles.total}>
                <span>{answer.seconds.toFixed(1)} s in total</span>
                <span>{(answer.cost * 100).toFixed(1)}¢</span>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
