import { useEffect, useState } from "react";

export type Theme = "light" | "dark";

/** The theme in use, and a way to switch it. The choice is remembered. */
export function useTheme(): [Theme, () => void] {
  // index.html puts a saved choice on the page before anything is drawn.
  const root = document.documentElement;
  const [chosen, setChosen] = useState(root.dataset.theme as Theme | "" | undefined);
  const [deviceIsDark, setDeviceIsDark] = useState(false);

  useEffect(() => {
    const device = globalThis.matchMedia?.("(prefers-color-scheme: dark)");
    const update = () => setDeviceIsDark(device.matches);
    if (device) update();
    device?.addEventListener("change", update);
    return () => device?.removeEventListener("change", update);
  }, []);

  const theme = chosen || (deviceIsDark ? "dark" : "light");
  function toggle() {
    const next = theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    setChosen(next);
    try {
      localStorage.setItem("theme", next);
    } catch {
      // Private windows can refuse storage. The switch still works for now.
    }
  }
  return [theme, toggle];
}
