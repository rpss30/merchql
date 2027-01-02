import type { ComponentProps } from "react";
import { DatasetSwitch } from "./DatasetSwitch";
import { Examples } from "./Examples";
import { Icon } from "./Icon";
import styles from "./Sidebar.module.css";

export const VIEWS = [
  { id: "ask", name: "Ask" },
  { id: "data", name: "Data" },
  { id: "break", name: "Try to break it" },
  { id: "how", name: "How it works" },
] as const;
export type View = (typeof VIEWS)[number]["id"];

type Props = { view: View } & Omit<ComponentProps<typeof DatasetSwitch>, "view"> &
  ComponentProps<typeof Examples>;

/** The name, dataset switch, navigation and example questions. On phones, the
 * navigation is a bar at the bottom, and the examples move to the Ask page. */
export function Sidebar({ view, dataset, datasets, examples, canAsk, onAsk }: Props) {
  return (
    <div className={styles.sidebar}>
      <div className={styles.brand}>
        {/* No # in the address, so the browser loads the page again. */}
        <a href="/">
          <img src="/icon.svg" alt="" width="26" height="26" />
          MerchQL
        </a>
      </div>
      <DatasetSwitch dataset={dataset} datasets={datasets} view={view} />
      <nav className={styles.nav} aria-label="Main">
        {VIEWS.map(({ id, name }) => (
          <a key={id} href={`#${id}`} aria-current={view === id ? "page" : undefined}>
            <Icon name={id} />
            {name}
          </a>
        ))}
      </nav>
      <div className={styles.examples}>
        <Examples examples={examples} canAsk={canAsk} onAsk={onAsk} />
      </div>
    </div>
  );
}
