import { type FormEvent, type KeyboardEvent, useState } from "react";
import type { Conversation } from "../useConversation";
import { Icon } from "./Icon";
import styles from "./QuestionBox.module.css";

const LONGEST = 500;

const left = (count: number) => `${count} question${count === 1 ? "" : "s"} left today`;

function AccessForm({ onEnter }: { onEnter: (code: string) => void }) {
  const [code, setCode] = useState("");
  function submit(event: FormEvent) {
    event.preventDefault();
    if (code.trim()) onEnter(code.trim());
  }
  return (
    <form className={styles.closed} onSubmit={submit}>
      <label htmlFor="code">Access code</label>
      <div className={styles.code}>
        <input
          id="code"
          value={code}
          autoComplete="off"
          onChange={(event) => setCode(event.target.value)}
        />
        <button className="pill">Continue</button>
      </div>
    </form>
  );
}

type Props = { chat: Conversation; placeholder: string; followUp?: boolean };

/** Where questions are typed, or the reason they can't be. */
export function QuestionBox({ chat, placeholder, followUp = false }: Props) {
  const { draft, setDraft, busy, notice } = chat;
  if (!chat.open) {
    return (
      <div className={styles.closed}>
        <strong>Visitors have used up today's budget.</strong>
        <p>
          The demo stops at a daily spending limit, so new questions open again
          tomorrow. You can still browse the data and try to break it.
        </p>
      </div>
    );
  }

  const problem = notice && (
    <p className={styles.notice} role="alert">
      {notice}
    </p>
  );
  if (chat.codeNeeded) {
    return (
      <>
        {problem}
        <AccessForm onEnter={chat.enterCode} />
      </>
    );
  }

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (chat.send(draft)) setDraft("");
  }
  function onKeyDown(event: KeyboardEvent) {
    // While typing Japanese, for example, Enter picks a word instead.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    submit();
  }

  const spare = LONGEST - draft.length;
  return (
    <>
      {problem}
      <form
        className={`${styles.box} ${followUp ? styles.followUp : ""}`}
        onSubmit={submit}
      >
        <textarea
          aria-label="Your question"
          placeholder={placeholder}
          rows={1}
          maxLength={LONGEST}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
        />
        <button aria-label="Ask" disabled={busy || !draft.trim()}>
          <Icon name="send" strokeWidth={2.2} />
        </button>
      </form>
      <p className={styles.caption}>
        <span>{spare <= 100 ? `${spare} characters left` : left(chat.questionsLeft)}</span>
        {!followUp && (
          <span>Read-only. Questions are kept for 30 days to improve the demo.</span>
        )}
      </p>
    </>
  );
}
