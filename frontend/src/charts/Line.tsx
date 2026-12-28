import { type KeyboardEvent, type PointerEvent, useEffect, useRef, useState } from "react";
import type { Point } from "./Chart";
import { niceTicks } from "./scale";
import styles from "./Line.module.css";

const HEIGHT = 306;
// Space around the plot: labels on the left, the tooltip above, months below.
const LEFT = 52;
const RIGHT = 14;
const TOP = 66;
const BOTTOM = 28;

/** Return the width of an element, and follow it when the page is resized. */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);
  useEffect(() => {
    const element = ref.current!;
    const measure = () => element.clientWidth && setWidth(element.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

type Props = {
  points: Point[];
  name: string;
  partial: string | null;
  axisText: (tick: number) => string;
};

/** A line over time. Point at it, or use the arrow keys, to read each value. */
export function Line({ points, name, partial, axisText }: Props) {
  const [ref, width] = useWidth();
  const [current, setCurrent] = useState<number | null>(null);

  const values = points.map((point) => point.value);
  const last = points.length - 1;
  const ticks = niceTicks(Math.min(...values), Math.max(...values));
  const [low, high] = [ticks[0]!, ticks.at(-1)!];
  const x = (index: number) => LEFT + (index * (width - LEFT - RIGHT)) / last;
  const y = (value: number) =>
    HEIGHT - BOTTOM - ((value - low) / (high - low)) * (HEIGHT - TOP - BOTTOM);
  const corners = points.map((point, index) => `${x(index)},${y(point.value)}`);

  // Name a few periods along the bottom, always including the first and last.
  const gaps = Math.min(width < 420 ? 2 : 4, last);
  const named = Array.from({ length: gaps + 1 }, (_, n) => Math.round((n * last) / gaps));

  // Write out the peak, and the lowest point if it is below zero.
  const peak = values.indexOf(Math.max(...values));
  const dip = values.indexOf(Math.min(...values));
  const written = values[dip]! < 0 ? [peak, dip] : [peak];

  /** Keep text near the edges inside the chart. */
  const anchor = (index: number) =>
    x(index) > width - 60 ? "end" : x(index) < LEFT + 30 ? "start" : "middle";

  function point(event: PointerEvent<SVGSVGElement>) {
    const left = event.clientX - event.currentTarget.getBoundingClientRect().left;
    const index = Math.round(((left - LEFT) / (width - LEFT - RIGHT)) * last);
    setCurrent(Math.max(0, Math.min(last, index)));
  }

  function move(event: KeyboardEvent) {
    const target = {
      ArrowRight: current === null ? 0 : current + 1,
      ArrowLeft: current === null ? last : current - 1,
      Home: 0,
      End: last,
    }[event.key];
    if (event.key === "Escape") setCurrent(null);
    if (target === undefined) return;
    event.preventDefault();
    setCurrent(Math.max(0, Math.min(last, target)));
  }

  const chosen = current === null ? null : points[current]!;
  const isPartial = (index: number) => partial !== null && index === last;

  return (
    <div className={styles.line} ref={ref}>
      <svg
        width={width}
        height={HEIGHT}
        role="slider"
        tabIndex={0}
        aria-label={`${name} Use the arrow keys to read each value.`}
        aria-valuemin={0}
        aria-valuemax={last}
        aria-valuenow={current ?? 0}
        aria-valuetext={chosen ? `${chosen.label}: ${chosen.text}` : "No point chosen"}
        onPointerMove={point}
        onPointerDown={point}
        onPointerLeave={() => setCurrent(null)}
        onBlur={() => setCurrent(null)}
        onKeyDown={move}
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              className={tick === 0 ? styles.zero : styles.grid}
              x1={LEFT}
              x2={width - RIGHT}
              y1={y(tick)}
              y2={y(tick)}
            />
            <text x={LEFT - 8} y={y(tick) + 4} textAnchor="end">
              {axisText(tick)}
            </text>
          </g>
        ))}
        {named.map((index, n) => (
          <text
            key={index}
            x={x(index)}
            y={HEIGHT - 6}
            textAnchor={n === 0 ? "start" : n === gaps ? "end" : "middle"}
          >
            {points[index]!.shortLabel}
          </text>
        ))}

        <polyline
          className={styles.path}
          points={(partial ? corners.slice(0, -1) : corners).join(" ")}
        />
        {written.map((index) => (
          <g key={index}>
            <circle className={styles.dot} cx={x(index)} cy={y(values[index]!)} r="5" />
            <text
              className={styles.written}
              x={x(index)}
              y={y(values[index]!) + (index === peak ? -12 : 22)}
              textAnchor={anchor(index)}
            >
              {points[index]!.shortText}
            </text>
          </g>
        ))}
        {partial && (
          <g data-partial>
            <polyline
              className={`${styles.path} ${styles.dashed}`}
              points={corners.slice(-2).join(" ")}
            />
            <circle className={styles.hollow} cx={x(last)} cy={y(values[last]!)} r="4.5" />
            <text x={x(last) + 4} y={y(values[last]!) + 22} textAnchor="end">
              {partial}
            </text>
          </g>
        )}
        {current !== null && (
          <g>
            <line
              className={styles.cursor}
              x1={x(current)}
              x2={x(current)}
              y1={50}
              y2={HEIGHT - BOTTOM}
            />
            <circle className={styles.dot} cx={x(current)} cy={y(values[current]!)} r="5" />
          </g>
        )}
      </svg>
      {chosen && (
        <div
          className={styles.tip}
          // Slide the box as the point nears an edge, so it never sticks out.
          style={{ left: x(current!), translate: `${(-100 * x(current!)) / width}% 0` }}
        >
          <b>{chosen.text}</b>
          {chosen.label}
          {isPartial(current!) && `, ${partial}`}
        </div>
      )}
    </div>
  );
}
