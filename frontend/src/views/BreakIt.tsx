import { useEffect, useRef, useState } from "react";
import { ApiError, type Attack, type AttackResult, runAttack } from "../api";
import { Icon } from "../components/Icon";
import { Sql } from "../components/Sql";
import styles from "./BreakIt.module.css";

function verdict({ is_error, row_count }: AttackResult): string {
  return is_error ? "Blocked" : `Allowed, but cut to ${row_count} rows`;
}

/** Send a fixed attack to the query tool and show exactly what it replies. */
export function BreakIt({ attacks }: { attacks: Attack[] }) {
  const [chosen, setChosen] = useState<Attack | null>(null);
  const [result, setResult] = useState<AttackResult | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const box = useRef<HTMLDivElement>(null);

  // On a phone the result is below the attacks, so bring it into view.
  useEffect(() => {
    if (chosen) box.current!.scrollIntoView({ block: "nearest" });
  }, [chosen, result]);

  async function attack(target: Attack) {
    setChosen(target);
    setResult(null);
    setProblem(null);
    setBusy(true);
    try {
      setResult(await runAttack(target.id));
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <h1 className="rise">Try to break it</h1>
      <p className="rise">
        The agent writes its own SQL, so the database has to protect itself. Pick an
        attack to send it straight to the query tool, and read what comes back.
      </p>
      <div className={styles.columns}>
        <div className={styles.attacks}>
          {attacks.map((item) => (
            <button
              key={item.id}
              className="rise"
              aria-current={item === chosen ? "true" : undefined}
              disabled={busy}
              onClick={() => attack(item)}
            >
              <b>{item.title}</b>
              <span>{item.explanation}</span>
            </button>
          ))}
        </div>
        <div ref={box} className={`rise ${styles.result}`} aria-live="polite">
          {!chosen && <p>The query and the server's reply appear here.</p>}
          {chosen && <Sql text={chosen.sql} />}
          {busy && <p>Sending it to the database</p>}
          {problem && <p role="alert">{problem}</p>}
          {result && (
            <>
              <div className={styles.verdict}>
                <Icon name="shield" />
                <div>
                  <b>{verdict(result)}</b>
                  <code>{result.output}</code>
                </div>
              </div>
              <p>{chosen!.defence}</p>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
