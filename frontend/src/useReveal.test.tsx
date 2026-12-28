import { act, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { afterEach, expect, test, vi } from "vitest";
import { useReveal } from "./useReveal";

afterEach(() => vi.unstubAllGlobals());

function Page() {
  const page = useRef<HTMLDivElement>(null);
  useReveal(page);
  return (
    <div ref={page}>
      <p className="reveal">One</p>
      <p className="reveal">Two</p>
      <p className="reveal">Three</p>
    </div>
  );
}

const isShown = (text: string) => "shown" in screen.getByText(text).dataset;

/** Stands in for the browser, which jsdom can't do: it has no layout. */
function fakeObserver() {
  let report: (entries: object[]) => void;
  const watched = new Set<Element>();
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(callback: typeof report) {
        report = callback;
      }
      observe = (part: Element) => watched.add(part);
      unobserve = (part: Element) => watched.delete(part);
      disconnect = () => watched.clear();
    },
  );
  const scrollTo = (...texts: string[]) =>
    act(() =>
      report(
        [...watched].map((target) => ({
          target,
          isIntersecting: texts.includes(target.textContent!),
        })),
      ),
    );
  return { watched, scrollTo };
}

test("shows a part only once it is on the screen, and then leaves it alone", () => {
  const { watched, scrollTo } = fakeObserver();
  render(<Page />);
  scrollTo("One");
  expect([isShown("One"), isShown("Two")]).toEqual([true, false]);
  expect(watched.size).toBe(2);
  scrollTo("Two");
  expect([isShown("One"), isShown("Two"), isShown("Three")]).toEqual([true, true, false]);
});

test("parts that appear at the same moment follow each other", () => {
  const { scrollTo } = fakeObserver();
  render(<Page />);
  scrollTo("One", "Two");
  const delay = (text: string) =>
    parseInt(screen.getByText(text).style.getPropertyValue("--delay"));
  expect(delay("One")).toBe(0);
  expect(delay("Two")).toBeGreaterThan(0);
  // One that arrives later doesn't wait for the earlier ones.
  scrollTo("Three");
  expect(delay("Three")).toBe(0);
});

test("shows everything in a browser that can't watch for scrolling", () => {
  vi.stubGlobal("IntersectionObserver", undefined);
  render(<Page />);
  expect(["One", "Two", "Three"].every(isShown)).toBe(true);
});
