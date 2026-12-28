import { type RefObject, useEffect } from "react";

/** Animate each `.reveal` part of a page when it is scrolled into view. The
 * motion itself is in styles.css, and starts when a part gets data-shown. */
export function useReveal(page: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const parts = page.current!.querySelectorAll<HTMLElement>(".reveal");
    if (!globalThis.IntersectionObserver) {
      parts.forEach((part) => (part.dataset.shown = ""));
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        const arrived = entries.filter((entry) => entry.isIntersecting);
        arrived.forEach(({ target }, index) => {
          const part = target as HTMLElement;
          // Parts that arrive together follow each other, with a limit so that
          // the last one on a tall screen doesn't wait long.
          part.style.setProperty("--delay", `${Math.min(index * 110, 700)}ms`);
          part.dataset.shown = "";
          observer.unobserve(part);
        });
      },
      { threshold: 0.3 },
    );
    parts.forEach((part) => observer.observe(part));
    return () => observer.disconnect();
  }, [page]);
}
