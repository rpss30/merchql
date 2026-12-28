import { type KeyboardEvent, useEffect, useRef, useState } from "react";
import type { Turn } from "../useConversation";
import { Icon } from "./Icon";
import { Sql } from "./Sql";
import styles from "./Explain.module.css";

const TITLE = "How I read this";
const TABS = ["Interpretation", "SQL"];

function CopyButton({ text }: { text: string }) {
  const [label, setLabel] = useState("Copy SQL");
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setLabel("Copied");
    } catch {
      setLabel("Couldn't copy");
    }
    setTimeout(() => setLabel("Copy SQL"), 2000);
  }
  return (
    <button className={styles.copy} onClick={copy}>
      {label}
    </button>
  );
}

/** The panel that shows how a question was understood, and the query it ran. */
export function Explain({ turn, onClose }: { turn: Turn; onClose: () => void }) {
  const [tab, setTab] = useState(0);
  const panel = useRef<HTMLElement>(null);
  const { fields, sql, tables, rows, truncated } = turn.answer!;

  // Move into the panel when it opens, and back to the button when it closes.
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    panel.current!.focus();
    return () => opener?.focus();
  }, []);

  function moveTab(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    const other = event.currentTarget.parentElement!.children[1 - tab] as HTMLElement;
    setTab(1 - tab);
    other.focus();
  }

  const facts = {
    Question: turn.question,
    Measure: fields.measure,
    Period: fields.period,
    Incomplete: fields.incomplete_period,
    Breakdown: fields.breakdown,
    Filter: fields.filters,
    Tables: tables.join(", "),
  };

  return (
    <>
      <div className={styles.backdrop} onClick={onClose} />
      <aside
        ref={panel}
        className={styles.panel}
        aria-label={TITLE}
        tabIndex={-1}
        onKeyDown={(event) => event.key === "Escape" && onClose()}
      >
        <header>
          <h2>{TITLE}</h2>
          <button aria-label="Close" onClick={onClose}>
            <Icon name="close" />
          </button>
        </header>
        <div className={styles.tabs} role="tablist">
          {TABS.map((name, index) => (
            <button
              key={name}
              role="tab"
              aria-selected={tab === index}
              tabIndex={tab === index ? 0 : -1}
              onClick={() => setTab(index)}
              onKeyDown={moveTab}
            >
              {name}
            </button>
          ))}
        </div>
        <div role="tabpanel" aria-label={TABS[tab]}>
          {tab === 0 ? (
            <dl>
              {Object.entries(facts).map(
                ([name, value]) =>
                  value && (
                    <div key={name}>
                      <dt>{name}</dt>
                      <dd>{value}</dd>
                    </div>
                  ),
              )}
            </dl>
          ) : (
            <div className={styles.sql}>
              <Sql text={sql ?? ""} />
              <CopyButton text={sql ?? ""} />
              <p>
                Returned {rows.length} {rows.length === 1 ? "row" : "rows"}
                {truncated && ", with more cut off"}.
              </p>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
