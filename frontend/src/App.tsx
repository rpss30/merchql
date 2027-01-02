import { useEffect, useState } from "react";
import { ApiError, type Content, getContent, getStatus, type Status } from "./api";
import { Explain } from "./components/Explain";
import { Sidebar, type View, VIEWS } from "./components/Sidebar";
import { ThemeButton } from "./components/ThemeButton";
import { useConversation } from "./useConversation";
import { Ask } from "./views/Ask";
import { BreakIt } from "./views/BreakIt";
import { Data } from "./views/Data";
import { HowItWorks } from "./views/HowItWorks";
import styles from "./App.module.css";

const asApiError = (error: unknown) =>
  error instanceof ApiError
    ? error
    : new ApiError("unexpected", "Something went wrong. Try again.");

/** Load what every page needs, then show the demo. */
export function App() {
  const [loaded, setLoaded] = useState<[Content, Status] | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);

  function load() {
    setProblem(null);
    Promise.all([getContent(), getStatus()])
      .then(setLoaded)
      .catch((error) => setProblem(asApiError(error)));
  }
  useEffect(load, []);

  if (problem) {
    return (
      <div className={styles.problem} role="alert">
        <p>{problem.message}</p>
        {problem.code === "unknown_dataset" ? (
          <a className="pill" href="/">
            Go to the demo
          </a>
        ) : (
          <button className="pill" onClick={load}>
            Try again
          </button>
        )}
      </div>
    );
  }
  return loaded && <Demo content={loaded[0]} status={loaded[1]} />;
}

/** The page named after the # in the address, so Back and links work. */
function useView(): View {
  const read = () => VIEWS.find(({ id }) => `#${id}` === location.hash)?.id ?? "ask";
  const [view, setView] = useState<View>(read);
  useEffect(() => {
    const update = () => setView(read());
    addEventListener("hashchange", update);
    return () => removeEventListener("hashchange", update);
  }, []);
  return view;
}

function Demo({ content, status }: { content: Content; status: Status }) {
  const view = useView();
  const chat = useConversation(status);
  const [explained, setExplained] = useState<number | null>(null);

  // While the panel is open, a new answer replaces the one it explains.
  const lastAnswer = chat.turns.findLastIndex((turn) => turn.answer?.sql);
  useEffect(() => {
    setExplained((current) => (current === null || lastAnswer < 0 ? null : lastAnswer));
  }, [lastAnswer]);

  const turn = explained === null ? undefined : chat.turns[explained];
  const showPanel = view === "ask" && turn?.answer;

  function askExample(question: string) {
    if (chat.send(question, true)) location.hash = "ask";
  }

  return (
    <div className={`${styles.app} ${showPanel ? styles.withPanel : ""}`}>
      <Sidebar
        view={view}
        dataset={content.dataset}
        datasets={content.datasets}
        examples={content.examples}
        canAsk={!chat.busy && chat.open && !chat.codeNeeded}
        onAsk={askExample}
      />
      <div className={styles.top}>
        <ThemeButton />
      </div>
      <main key={view}>
        {view === "ask" && (
          <Ask
            chat={chat}
            intro={content.intro}
            examples={content.examples}
            onExample={askExample}
            onExplain={setExplained}
          />
        )}
        {view === "data" && <Data />}
        {view === "break" && <BreakIt attacks={content.attacks} />}
        {view === "how" && <HowItWorks {...content} />}
      </main>
      {showPanel && (
        <Explain turn={turn} onClose={() => setExplained(null)} />
      )}
    </div>
  );
}
