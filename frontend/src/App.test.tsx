import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import * as api from "./api";
import { App } from "./App";
import { answerWith, CONTENT, FakeStream, queryStep, started } from "./test-data";

vi.mock("./api", async (original) => ({
  ...(await original<typeof api>()),
  ask: vi.fn(),
  getContent: vi.fn(),
  getStatus: vi.fn(),
}));

const OPEN = { questions_left: 20, open: true, access_code_needed: false };
const BARS = { kind: "bars", label: 0, value: 1 } as const;
const ROWS = [["Ireland", 600], ["France", 300]];

function answer(fields = {}): api.AskEvent {
  const data = answerWith(["country", "net_sales"], ROWS, BARS, {
    headline: "Ireland is your best market.",
    assumption: "“Best” means highest net sales.",
    alternatives: [{ label: "Most orders", question: "Which market has most orders?" }],
    filters: "Outside the UK",
    ...fields,
  });
  return { type: "answer", data: { ...data, questions_left: 18 } };
}

let streams: FakeStream[];

beforeEach(() => {
  streams = [];
  localStorage.clear();
  sessionStorage.clear();
  location.hash = "";
  vi.mocked(api.getContent).mockResolvedValue(CONTENT);
  vi.mocked(api.getStatus).mockResolvedValue(OPEN);
  vi.mocked(api.ask).mockReset();
  vi.mocked(api.ask).mockImplementation(() => {
    const stream = new FakeStream();
    streams.push(stream);
    return stream.events();
  });
});

const box = () => screen.getByRole<HTMLTextAreaElement>("textbox");
const push = (...events: Parameters<FakeStream["push"]>[0][]) =>
  act(async () => events.forEach((event) => streams.at(-1)!.push(event)));

async function open() {
  render(<App />);
  await screen.findByRole("heading", { name: CONTENT.intro.title });
}

async function submit(question = "Best market?") {
  await userEvent.type(box(), `${question}{Enter}`);
}

test("shows each step as it arrives, then the answer", async () => {
  await open();
  await submit();
  expect(screen.getByText("Best market?")).toBeTruthy();

  await push(started, queryStep);
  expect(screen.getByRole("button", { name: /run_query.*2 rows.*0\.31 s/ })).toBeTruthy();

  await push(answer());
  expect(screen.getByRole("heading", { name: "Ireland is your best market." })).toBeTruthy();
  expect(screen.getAllByTestId("bar")).toHaveLength(2);
  // The steps fold away, and can be opened again.
  expect(screen.queryByRole("button", { name: /run_query/ })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Show work" }));
  expect(screen.getByRole("button", { name: /run_query/ })).toBeTruthy();
  expect(screen.getByText("2.4¢")).toBeTruthy();
});

test("a step opens to show its SQL and output", async () => {
  await open();
  await submit();
  await push(started, queryStep);
  await userEvent.click(screen.getByRole("button", { name: /run_query/ }));
  expect(screen.getByTestId("step-detail").textContent).toContain(
    "SELECT country FROM shop.sales",
  );
  expect(screen.getByTestId("step-detail").textContent).toContain("Ireland");
});

test("follow-ups stay in the conversation, and a new chat leaves it", async () => {
  await open();
  await submit("First");
  await push(started, answer());
  await submit("Second");
  await push(started, answer());
  await userEvent.click(screen.getByRole("button", { name: "New chat" }));
  await submit("Third");
  const calls = vi.mocked(api.ask).mock.calls.map(([question, id]) => [question, id]);
  expect(calls).toEqual([["First", null], ["Second", "c1"], ["Third", null]]);
});

test("an alternative asks its full question", async () => {
  await open();
  await submit();
  await push(started, answer());
  await userEvent.click(screen.getByRole("button", { name: "Most orders" }));
  expect(vi.mocked(api.ask).mock.lastCall![0]).toBe("Which market has most orders?");
});

test("a refused question shows the message and gives the text back", async () => {
  await open();
  await submit("Best market?");
  await push(new api.ApiError("visitor_limit", "Try again in 4 minutes."));
  expect(screen.getByRole("alert").textContent).toBe("Try again in 4 minutes.");
  expect(box().value).toBe("Best market?");
  await submit("");
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a lost connection offers to try again", async () => {
  await open();
  await submit();
  await push(started, new api.ApiError("connection", "The connection was lost."));
  expect(screen.getByRole("alert").textContent).toContain("The connection was lost.");
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(vi.mocked(api.ask).mock.lastCall!.slice(0, 2)).toEqual(["Best market?", "c1"]);
  // The failed attempt is replaced, not left above the new one.
  expect(screen.getAllByText("Best market?")).toHaveLength(1);
});

test("nothing can be sent while an answer is running, and typed text stays", async () => {
  await open();
  await submit("First");
  await submit("Second");
  expect(api.ask).toHaveBeenCalledTimes(1);
  expect(box().value).toBe("Second");
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Ask" }).disabled).toBe(true);
  await push(started, answer());
  expect(box().value).toBe("Second");
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Ask" }).disabled).toBe(false);
});

test("a blank question is not sent", async () => {
  await open();
  await submit("   ");
  expect(api.ask).not.toHaveBeenCalled();
});

test("the counter follows the server", async () => {
  await open();
  expect(screen.getAllByText("20 questions left today")).toBeTruthy();
  await submit();
  await push(started);
  expect(screen.getAllByText("19 questions left today")).toBeTruthy();
  await push(answer());
  expect(screen.getAllByText("18 questions left today")).toBeTruthy();
});

test("when the budget is used up, a message replaces the box", async () => {
  vi.mocked(api.getStatus).mockResolvedValue({ ...OPEN, open: false });
  await open();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.getByText(/used up today's budget/)).toBeTruthy();
});

test("a question refused for the budget closes the box too", async () => {
  await open();
  await submit();
  await push(new api.ApiError("daily_cap", "The budget is used up."));
  expect(screen.queryByRole("textbox")).toBeNull();
});

test("asks for the access code only when needed, and sends it", async () => {
  vi.mocked(api.getStatus).mockResolvedValue({ ...OPEN, access_code_needed: true });
  await open();
  await userEvent.type(screen.getByLabelText("Access code"), "wrong{Enter}");
  await submit();
  expect(vi.mocked(api.ask).mock.lastCall![2]).toBe("wrong");

  // A wrong code brings the form back, and the question isn't lost.
  await push(new api.ApiError("access_code", "Enter the access code."));
  await userEvent.type(screen.getByLabelText("Access code"), "right{Enter}");
  expect(box().value).toBe("Best market?");
  await submit("");
  expect(vi.mocked(api.ask).mock.lastCall![2]).toBe("right");
});

test("the panel explains the answer, leaves out empty rows and closes with Escape", async () => {
  await open();
  await submit();
  await push(started, answer());
  const opener = screen.getByRole("button", { name: "How I read this" });
  await userEvent.click(opener);

  const panel = screen.getByRole("complementary", { name: "How I read this" });
  expect(within(panel).getByText("Outside the UK")).toBeTruthy();
  expect(within(panel).queryByText("Breakdown")).toBeNull();
  await userEvent.click(within(panel).getByRole("tab", { name: "SQL" }));
  expect(within(panel).getByText("Copy SQL")).toBeTruthy();
  expect(within(panel).getByTestId("sql").textContent).toBe("SELECT 1");

  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("complementary", { name: "How I read this" })).toBeNull();
  expect(document.activeElement).toBe(opener);
});

test("a new answer updates the open panel without taking the cursor", async () => {
  await open();
  await submit();
  await push(started, answer());
  await userEvent.click(screen.getByRole("button", { name: "How I read this" }));
  await submit("Second question");
  await push(started, answer({ measure: "Orders" }));
  const panel = screen.getByRole("complementary", { name: "How I read this" });
  expect(within(panel).getByText("Orders")).toBeTruthy();
  expect(document.activeElement).toBe(box());
});

test("an answer without a query has no chart or explanation", async () => {
  await open();
  await submit("What is our profit?");
  const event = answer({ headline: "There is no cost data." });
  Object.assign(event.data, { sql: null, chart: null, rows: [], columns: [], tables: [] });
  await push(started, event);
  expect(screen.getByRole("heading", { name: "There is no cost data." })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "How I read this" })).toBeNull();
  expect(screen.queryByText("No rows came back.")).toBeNull();
});

test("the logo links to the home page", async () => {
  await open();
  const logo = screen.getByRole("link", { name: "MerchQL" });
  expect(logo.getAttribute("href")).toBe("/");
});

test("the switch links to each dataset and marks the one in use", async () => {
  await open();
  const links = within(screen.getByRole("navigation", { name: "Dataset" }));
  const shop = links.getByRole("link", { name: "Gift shop" });
  const prices = links.getByRole("link", { name: "Online prices" });
  // The first one is the default, so its address stays short.
  expect(shop.getAttribute("href")).toBe("/#ask");
  expect(prices.getAttribute("href")).toBe("/?data=prices#ask");
  expect(shop.getAttribute("aria-current")).toBe("true");
  expect(prices.getAttribute("aria-current")).toBeNull();
});

test("switching keeps the visitor on the same page", async () => {
  location.hash = "#how";
  render(<App />);
  const link = await screen.findByRole("link", { name: "Online prices" });
  expect(link.getAttribute("href")).toBe("/?data=prices#how");
});

test("an unknown dataset in the address offers the way back", async () => {
  vi.mocked(api.getContent).mockRejectedValue(
    new api.ApiError("unknown_dataset", "There is no dataset with that name."),
  );
  render(<App />);
  const alert = within(await screen.findByRole("alert"));
  expect(alert.getByText("There is no dataset with that name.")).toBeTruthy();
  expect(alert.getByRole("link", { name: "Go to the demo" }).getAttribute("href")).toBe("/");
  expect(alert.queryByRole("button", { name: "Try again" })).toBeNull();
});

test("an example in the sidebar is asked, from any page", async () => {
  location.hash = "#how";
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Which day is busiest?" }));
  expect(vi.mocked(api.ask).mock.lastCall![0]).toBe("Which day is busiest?");
  await waitFor(() => expect(location.hash).toBe("#ask"));
});

test("the examples are on the Ask page too, as phones have no sidebar", async () => {
  await open();
  const page = within(screen.getByRole("main"));
  expect(page.getByRole("heading", { name: "Trends" })).toBeTruthy();
  await userEvent.click(page.getByRole("button", { name: "Which day is busiest?" }));
  expect(vi.mocked(api.ask).mock.lastCall![0]).toBe("Which day is busiest?");
});

test("an example starts a new conversation, so it isn't read as a follow-up", async () => {
  await open();
  await submit("Sales in Australia?");
  await push(started, answer());
  await userEvent.click(screen.getByRole("button", { name: "Which day is busiest?" }));
  expect(vi.mocked(api.ask).mock.lastCall![1]).toBeNull();
  // The earlier answer stays on the page.
  expect(screen.getByText("Sales in Australia?")).toBeTruthy();
});

test("says so when the demo can't be reached, and loads on a second try", async () => {
  vi.mocked(api.getContent).mockRejectedValueOnce(
    new api.ApiError("connection", "The demo can't be reached."),
  );
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain("can't be reached");
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  await screen.findByRole("heading", { name: CONTENT.intro.title });
});
