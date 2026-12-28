import type { Content } from "../api";
import styles from "./Examples.module.css";

type Props = {
  examples: Content["examples"];
  /** False while an answer is running, or when questions are closed. */
  canAsk: boolean;
  onAsk: (question: string) => void;
};

/** Example questions in groups. Click one to ask it. */
export function Examples({ examples, canAsk, onAsk }: Props) {
  return (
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
  );
}
