import type { CSSProperties } from "react";
import { largest, type Point } from "./Chart";
import styles from "./Bars.module.css";

/** Horizontal bars, for rankings. Values below zero go left of the zero line. */
export function Bars({ points, name }: { points: Point[]; name: string }) {
  const values = points.map((point) => point.value);
  const above = Math.max(0, ...values);
  const below = Math.max(0, ...values.map((value) => -value));
  // Both sides share one scale, so equal amounts are equally long.
  const range = above + below || 1;
  const top = largest(points);

  const names = points.some((point) => point.label.length > 16) ? "long" : "short";

  const track = {
    "--below": below / range,
    // Leave room for the numbers on each side that has bars.
    "--sides": below > 0 && above > 0 ? 2 : 1,
    "--room-below": below > 0 ? 1 : 0,
  } as CSSProperties;

  return (
    <ul className={styles.bars} data-names={names} aria-label={name}>
      {points.map((point, index) => (
        <li key={index} className={index === top ? styles.top : undefined}>
          <span className={styles.name} title={point.label}>
            {point.label}
          </span>
          <span className={styles.track} style={track}>
            <span
              className={styles.value}
              data-side={point.value < 0 ? "negative" : "positive"}
            >
              <i
                data-testid="bar"
                data-side={point.value < 0 ? "negative" : "positive"}
                style={{ "--share": Math.abs(point.value) / range } as CSSProperties}
              />
              <span>{point.text}</span>
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}
