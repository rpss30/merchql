import { useTheme } from "../theme";
import { Icon } from "./Icon";
import styles from "./ThemeButton.module.css";

/** Switches between light and dark. It shows the theme you would get. */
export function ThemeButton() {
  const [theme, toggleTheme] = useTheme();
  const other = theme === "dark" ? "light" : "dark";
  return (
    <button
      className={styles.button}
      aria-label={`Use the ${other} theme`}
      title={`Use the ${other} theme`}
      onClick={toggleTheme}
    >
      <Icon name={other} />
    </button>
  );
}
