import styles from "./Figure.module.css";

/** One number, shown large. A sign such as % after it is smaller. */
export function Figure({ text }: { text: string }) {
  const [, number, sign] = /^(.*?)(%?)$/.exec(text)!;
  return (
    <p className={styles.figure} data-testid="figure">
      {number}
      {sign && <span>{sign}</span>}
    </p>
  );
}
