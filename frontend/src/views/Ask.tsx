import { useEffect, useRef } from "react";
import type { Content } from "../api";
import { Answer } from "../components/Answer";
import { Examples } from "../components/Examples";
import { QuestionBox } from "../components/QuestionBox";
import { Trace } from "../components/Trace";
import type { Conversation, Turn } from "../useConversation";
import styles from "./Ask.module.css";

type Props = {
  chat: Conversation;
  intro: Content["intro"];
  examples: Content["examples"];
  onExample: (question: string) => void;
  onExplain: (turn: number) => void;
};

/** What a screen reader hears as the last question progresses. */
function progress(turn: Turn): string {
  if (turn.answer) return `${turn.answer.fields.headline} ${turn.answer.fields.details}`;
  return turn.problem ? "" : "Working on it";
}

/** The chat: a welcome with suggestions, then questions and answers. */
export function Ask({ chat, intro, examples, onExample, onExplain }: Props) {
  const { turns, busy } = chat;
  const lastTurn = useRef<HTMLElement>(null);

  // Bring a new question to the top, so its answer has room below it. When the
  // tab opens on an earlier chat, go straight there without scrolling past it.
  const opening = useRef(true);
  useEffect(() => {
    const reduced = globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    lastTurn.current?.scrollIntoView({
      behavior: reduced || opening.current ? "auto" : "smooth",
    });
    opening.current = false;
  }, [turns.length]);

  if (turns.length === 0) {
    return (
      <div className={`${styles.column} ${styles.welcome}`}>
        <h1 className="rise">{intro.title}</h1>
        <p className="rise">{intro.text}</p>
        <div className={`rise ${styles.box}`}>
          <QuestionBox chat={chat} placeholder={intro.placeholder} />
        </div>
        {chat.open && !chat.codeNeeded && (
          <div className={`rise ${styles.suggestions}`}>
            {intro.suggestions.map((question) => (
              <button key={question} className="pill" onClick={() => chat.send(question)}>
                {question}
              </button>
            ))}
          </div>
        )}
        {chat.open && !chat.codeNeeded && (
          <div className={`rise ${styles.examples}`}>
            <Examples examples={examples} canAsk onAsk={onExample} />
          </div>
        )}
      </div>
    );
  }

  return (
    <div className={styles.chat}>
      <h1 className="unseen">Your questions</h1>
      <div className={`rise ${styles.column} ${styles.thread}`}>
        {turns.map((turn, index) => (
          <article key={index} ref={index === turns.length - 1 ? lastTurn : undefined}>
            <p className={styles.question}>{turn.question}</p>
            <Trace turn={turn} />
            {turn.answer && (
              <Answer
                answer={turn.answer}
                busy={busy || !chat.open}
                onAsk={(question) => chat.send(question)}
                onExplain={() => onExplain(index)}
              />
            )}
            {turn.problem && (
              <div className={styles.problem} role="alert">
                <p>{turn.problem}</p>
                {index === turns.length - 1 && chat.open && (
                  <button className="pill" onClick={chat.retry}>
                    Try again
                  </button>
                )}
              </div>
            )}
          </article>
        ))}
      </div>
      <div className="unseen" role="status">
        {progress(turns.at(-1)!)}
      </div>
      <div className={styles.dock}>
        <div className={styles.column}>
          <button className={styles.fresh} disabled={busy} onClick={chat.startOver}>
            New chat
          </button>
          <QuestionBox chat={chat} placeholder="Ask a follow-up" followUp />
        </div>
      </div>
    </div>
  );
}
