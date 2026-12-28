import type { Content } from "../api";
import { useTheme } from "../theme";
import { Icon } from "./Icon";
import styles from "./Sidebar.module.css";

export const VIEWS = [
  { id: "ask", name: "Ask" },
  { id: "data", name: "Data" },
  { id: "break", name: "Try to break it" },
  { id: "how", name: "How it works" },
] as const;
export type View = (typeof VIEWS)[number]["id"];

type Props = {
  view: View;
  examples: Content["examples"];
  /** False while an answer is running, or when questions are closed. */
  canAsk: boolean;
  onAsk: (question: string) => void;
};

/** The name, navigation and example questions. On phones, a bar at the bottom. */
export function Sidebar({ view, examples, canAsk, onAsk }: Props) {
  const [theme, toggleTheme] = useTheme();
  const other = theme === "dark" ? "light" : "dark";
  return (
    <div className={styles.sidebar}>
      <div className={styles.brand}>
        <img src="/icon.svg" alt="" width="26" height="26" />
        RetailQ
        <button aria-label={`Use the ${other} theme`} onClick={toggleTheme}>
          <Icon name={other} />
        </button>
      </div>
      <nav className={styles.nav} aria-label="Main">
        {VIEWS.map(({ id, name }) => (
          <a key={id} href={`#${id}`} aria-current={view === id ? "page" : undefined}>
            <Icon name={id} />
            {name}
          </a>
        ))}
      </nav>
      <div className={styles.examples}>
        {examples.map(({ title, questions }) => (
          <div key={title}>
            <h2>{title}</h2>
            {questions.map((question) => (
              <button key={question} disabled={!canAsk} onClick={() => onAsk(question)}>
                {question}
              </button>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
