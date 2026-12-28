import { largest, type Point } from "./Chart";
import styles from "./Columns.module.css";

const HEIGHT = 190;

type Props = { points: Point[]; name: string; partial: string | null };

/** Upright columns, for a few periods side by side. */
export function Columns({ points, name, partial }: Props) {
  const values = points.map((point) => point.value);
  const above = Math.max(0, ...values);
  const below = Math.max(0, ...values.map((value) => -value));
  const scale = HEIGHT / (above + below || 1);
  const top = largest(points);

  return (
    <ul className={styles.columns} aria-label={name}>
      {points.map((point, index) => {
        const height = Math.abs(point.value) * scale;
        const start = (above - Math.max(0, point.value)) * scale;
        const isPartial = partial !== null && index === points.length - 1;
        const kind = isPartial ? styles.partial : index === top ? styles.top : "";
        return (
          <li key={index} title={`${point.label}: ${point.text}`}>
            <span className={styles.plot} style={{ height: HEIGHT + 26 }}>
              <span className={styles.value} style={{ top: start }}>
                {point.shortText}
              </span>
              <i className={kind} style={{ top: start + 26, height }} />
            </span>
            <span className={styles.label}>{point.shortLabel}</span>
            {isPartial && <span className={styles.note}>{partial}</span>}
          </li>
        );
      })}
    </ul>
  );
}
