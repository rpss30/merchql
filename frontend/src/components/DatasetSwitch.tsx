import type { Content } from "../api";
import styles from "./DatasetSwitch.module.css";

type Props = Pick<Content, "dataset" | "datasets"> & { view: string };

/** One link per dataset. Following one loads the page again, which starts a new
 * conversation, so a follow-up can't mix two datasets. */
export function DatasetSwitch({ dataset, datasets, view }: Props) {
  return (
    <nav className={styles.switch} aria-label="Dataset">
      {datasets.map(({ name, label }, index) => {
        // The first dataset is the default, so its address doesn't name it.
        const query = index === 0 ? "" : `?data=${encodeURIComponent(name)}`;
        return (
          <a
            key={name}
            href={`/${query}#${view}`}
            aria-current={name === dataset ? "true" : undefined}
          >
            {label}
          </a>
        );
      })}
    </nav>
  );
}
