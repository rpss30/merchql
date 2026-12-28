import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { useTheme } from "./theme";

const device = Object.assign(new EventTarget(), { matches: false });

function setDevice(dark: boolean) {
  device.matches = dark;
  device.dispatchEvent(new Event("change"));
}

beforeEach(() => {
  localStorage.clear();
  document.documentElement.dataset.theme = "";
  device.matches = false;
  vi.stubGlobal("matchMedia", () => device);
});
afterEach(() => vi.unstubAllGlobals());

test("follows the device until the visitor picks a theme, then remembers it", () => {
  const { result } = renderHook(useTheme);
  expect(result.current[0]).toBe("light");
  act(() => setDevice(true));
  expect(result.current[0]).toBe("dark");

  act(() => result.current[1]());
  expect(result.current[0]).toBe("light");
  expect(document.documentElement.dataset.theme).toBe("light");
  expect(localStorage.getItem("theme")).toBe("light");
  act(() => setDevice(false));
  act(() => setDevice(true));
  expect(result.current[0]).toBe("light");
});
