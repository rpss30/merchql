import { useState } from "react";
import { type AnswerData, ApiError, ask, type Status, type Step } from "./api";

export type Turn = {
  question: string;
  steps: Step[];
  answer: AnswerData | null;
  /** Why the question failed after it started, or null. */
  problem: string | null;
};

/** Everything the chat needs to remember, and the actions that change it. */
export function useConversation(initial: Status) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [questionsLeft, setQuestionsLeft] = useState(initial.questions_left);
  const [open, setOpen] = useState(initial.open);
  const [accessCode, setAccessCode] = useState("");
  const [codeNeeded, setCodeNeeded] = useState(initial.access_code_needed);

  const updateLast = (change: (turn: Turn) => Partial<Turn>) =>
    setTurns((turns) =>
      turns.map((turn, index) =>
        index === turns.length - 1 ? { ...turn, ...change(turn) } : turn,
      ),
    );

  async function run(question: string, earlier: Turn[], conversation = conversationId) {
    setBusy(true);
    setNotice(null);
    setTurns([...earlier, { question, steps: [], answer: null, problem: null }]);
    let started = false;
    try {
      for await (const { type, data } of ask(question, conversation, accessCode)) {
        if (type === "started") {
          started = true;
          setConversationId(data.conversation_id);
          setQuestionsLeft(data.questions_left);
        } else if (type === "step") {
          updateLast((turn) => ({ steps: [...turn.steps, data] }));
        } else if (type === "answer") {
          setQuestionsLeft(data.questions_left);
          updateLast(() => ({ answer: data }));
        } else {
          updateLast(() => ({ problem: data.message }));
        }
      }
    } catch (error) {
      const { code, message } =
        error instanceof ApiError ? error : new ApiError("page", "Something went wrong.");
      if (started) {
        updateLast(() => ({ problem: message }));
      } else {
        // The server never took the question, so give the text back.
        setTurns(earlier);
        setDraft((draft) => draft || question);
        setNotice(message);
        if (code === "daily_cap") setOpen(false);
        if (code === "access_code") setCodeNeeded(true);
      }
    } finally {
      setBusy(false);
    }
  }

  return {
    turns,
    busy,
    draft,
    notice,
    questionsLeft,
    open,
    codeNeeded,
    setDraft,

    /** Ask a question, unless one is running. Returns whether it was sent.
     * A fresh one is not read as a follow-up to the answers above it. */
    send(question: string, fresh = false): boolean {
      const text = question.trim();
      if (busy || !open || codeNeeded || !text) return false;
      run(text, turns, fresh ? null : conversationId);
      return true;
    },
    /** Ask the last question again, in place of the attempt that failed. */
    retry() {
      const last = turns.at(-1);
      if (last && !busy) run(last.question, turns.slice(0, -1));
    },
    startOver() {
      setTurns([]);
      setConversationId(null);
      setNotice(null);
    },
    enterCode(code: string) {
      setAccessCode(code);
      setCodeNeeded(false);
      setNotice(null);
    },
  };
}

export type Conversation = ReturnType<typeof useConversation>;
