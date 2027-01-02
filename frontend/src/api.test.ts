import { afterEach, expect, test, vi } from "vitest";
import {
  ApiError,
  ask,
  type AskEvent,
  getContent,
  getRows,
  getStatus,
  getTables,
  runAttack,
} from "./api";

const STREAM = [
  'event: started\ndata: {"conversation_id": "c1", "questions_left": 19}\n\n',
  ": ping\n\n",
  'event: step\ndata: {"name": "list_tables", "output": "£1 – ok"}\n\n',
  'event: answer\ndata: {"text": "Ireland, £603,117."}\n\n',
].join("");

afterEach(() => {
  vi.unstubAllGlobals();
  history.replaceState(null, "", "/");
});

/** Make fetch return these pieces of a stream, one network chunk each. */
function serve(pieces: Uint8Array[], breaks = false) {
  const body = new ReadableStream({
    start(controller) {
      pieces.forEach((piece) => controller.enqueue(piece));
      if (breaks) controller.error(new TypeError("network error"));
      else controller.close();
    },
  });
  const fetch = vi.fn(async (_url: string, _options?: RequestInit) => new Response(body));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

const bytes = (text: string) => new TextEncoder().encode(text);

async function collect(): Promise<AskEvent[]> {
  const events = [];
  for await (const event of ask("a question", "c1", "")) events.push(event);
  return events;
}

async function failure(): Promise<ApiError> {
  try {
    await collect();
  } catch (error) {
    return error as ApiError;
  }
  throw new Error("expected a failure");
}

test("reads events split anywhere, even inside a £ sign", async () => {
  const whole = bytes(STREAM);
  for (let cut = 1; cut < whole.length; cut++) {
    serve([whole.slice(0, cut), whole.slice(cut)]);
    const events = await collect();
    expect(events.map((event) => event.type)).toEqual(["started", "step", "answer"]);
    expect(events[1]!.data).toMatchObject({ output: "£1 – ok" });
  }
});

test("sends the question, conversation and access code", async () => {
  const fetch = serve([bytes(STREAM)]);
  for await (const _ of ask("a question", "c1", "test-code"));
  const [url, options] = fetch.mock.calls[0]!;
  expect(url).toBe("/api/ask");
  expect(JSON.parse(options!.body as string)).toEqual({
    question: "a question",
    conversation_id: "c1",
  });
  expect(options!.headers).toMatchObject({ "X-Access-Code": "test-code" });
});

test("every request about the data names the dataset in the address", async () => {
  history.replaceState(null, "", "/?data=amazon_us#data");
  const fetch = vi.fn(async (_url: string) => Response.json({}));
  vi.stubGlobal("fetch", fetch);
  await Promise.all([getContent(), getTables(), getRows("a.b"), runAttack("x"), getStatus()]);
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([
    "/api/demo?dataset=amazon_us",
    "/api/tables?dataset=amazon_us",
    "/api/tables/a.b/rows?dataset=amazon_us",
    "/api/attacks/x?dataset=amazon_us",
    "/api/status", // the limits are shared
  ]);

  const asked = serve([bytes(STREAM)]);
  await collect();
  expect(asked.mock.calls[0]![0]).toBe("/api/ask?dataset=amazon_us");
});

test("an odd dataset name can't change the request", async () => {
  history.replaceState(null, "", "/?data=a%26b%3Dc%23");
  const fetch = vi.fn(async (_url: string) => Response.json({}));
  vi.stubGlobal("fetch", fetch);
  await getTables();
  expect(fetch.mock.calls[0]![0]).toBe("/api/tables?dataset=a%26b%3Dc%23");
});

test("an odd character in the access code does not break the request", async () => {
  // Headers can only hold simple characters, so fetch would throw on this.
  const fetch = serve([bytes(STREAM)]);
  for await (const _ of ask("a question", null, "códe–1"));
  expect(() => new Headers(fetch.mock.calls[0]![1]!.headers)).not.toThrow();
});

test("a refusal carries the server's code and message", async () => {
  const body = { code: "visitor_limit", message: "Try again in 4 minutes." };
  vi.stubGlobal("fetch", async () => Response.json(body, { status: 429 }));
  const error = await failure();
  expect([error.code, error.message]).toEqual([body.code, body.message]);
});

test("an unexpected error page gets a plain message", async () => {
  vi.stubGlobal("fetch", async () => new Response("<html>", { status: 502 }));
  expect((await failure()).code).toBe("connection");
});

test("a server that can't be reached is reported", async () => {
  vi.stubGlobal("fetch", async () => {
    throw new TypeError("Failed to fetch");
  });
  const error = await failure();
  expect(error.code).toBe("connection");
  expect(error.message).toContain("can't be reached");
});

test("a stream that stops early or breaks is reported", async () => {
  const start = STREAM.slice(0, STREAM.indexOf("event: answer"));
  serve([bytes(start)]);
  expect((await failure()).message).toContain("connection was lost");
  serve([bytes(start)], true);
  expect((await failure()).code).toBe("connection");
});
