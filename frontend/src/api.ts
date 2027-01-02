/** Everything the page asks the server for. The shapes match web/app.py. */

export type Unit = "currency" | "percent" | "fraction" | "count" | "other";

export type Step = {
  name: string;
  arguments: { name?: string; sql?: string };
  output: string;
  count: number | null;
  is_error: boolean;
  seconds: number;
};

export type Fields = {
  headline: string;
  details: string;
  assumption: string | null;
  alternatives: { label: string; question: string }[];
  measure: string;
  period: string;
  breakdown: string | null;
  filters: string | null;
  result_title: string;
  main_column: string | null;
  unit: Unit;
  currency: string | null;
  incomplete_period: string | null;
};

export type ChartChoice = {
  kind: "number" | "line" | "columns" | "bars" | "table";
  label: number | null;
  value: number | null;
};

export type AnswerData = {
  text: string;
  fields: Fields;
  sql: string | null;
  tables: string[];
  columns: string[];
  rows: unknown[][];
  truncated: boolean;
  chart: ChartChoice | null;
  seconds: number;
  cost: number;
  questions_left: number;
};

export type AskEvent =
  | { type: "started"; data: { conversation_id: string; questions_left: number } }
  | { type: "step"; data: Step }
  | { type: "answer"; data: AnswerData }
  | { type: "error"; data: { message: string } };

export type Status = {
  questions_left: number;
  open: boolean;
  access_code_needed: boolean;
};

export type Attack = {
  id: string;
  title: string;
  explanation: string;
  sql: string;
  defence: string;
};

export type AttackResult = {
  is_error: boolean;
  output: string;
  row_count: number | null;
  seconds: number;
};

export type Content = {
  dataset: string; // the one in use
  datasets: { name: string; label: string }[]; // the default comes first
  intro: { title: string; text: string; placeholder: string; suggestions: string[] };
  examples: { title: string; questions: string[] }[];
  attacks: Attack[];
  evals: { label: string; runs: number[]; total: number }[];
  source: {
    name: string;
    url: string;
    author: string;
    licence: string;
    licence_url: string;
    changes: string;
  };
  links: { github: string; linkedin: string };
};

export type Table = {
  name: string;
  row_count: number;
  columns: { column: string; type: string }[];
  notes?: string;
};

export type TableRows = { columns: string[]; rows: unknown[][]; truncated: boolean };

/** A failed request. The message is written for the visitor. */
export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

const UNREACHABLE = "The demo can't be reached. Check your connection and try again.";
const LOST = "The connection was lost. Your question may still count.";

async function request(url: string, options?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new ApiError("connection", UNREACHABLE);
  }
  if (response.ok) return response;
  // Our own errors are JSON. Anything else comes from a proxy or a crash.
  const body = await response.json().catch(() => null);
  if (body?.code) throw new ApiError(body.code, body.message);
  throw new ApiError("connection", "The demo isn't responding. Try again in a minute.");
}

const load = async (url: string, options?: RequestInit) =>
  (await request(url, options)).json();

/** Add the dataset named in the page's address, as in /?data=amazon_us.
 * Without one, the server uses its default. */
function inDataset(url: string): string {
  const name = new URLSearchParams(location.search).get("data");
  return name ? `${url}?dataset=${encodeURIComponent(name)}` : url;
}

export const getStatus = (): Promise<Status> => load("/api/status");
export const getContent = (): Promise<Content> => load(inDataset("/api/demo"));
export const getTables = (): Promise<Table[]> => load(inDataset("/api/tables"));
export const getRows = (table: string): Promise<TableRows> =>
  load(inDataset(`/api/tables/${encodeURIComponent(table)}/rows`));
export const runAttack = (id: string): Promise<AttackResult> =>
  load(inDataset(`/api/attacks/${encodeURIComponent(id)}`), { method: "POST" });

/** Ask a question and yield each event as the server sends it. */
export async function* ask(
  question: string,
  conversationId: string | null,
  accessCode: string,
): AsyncGenerator<AskEvent> {
  const response = await request(inDataset("/api/ask"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      // Headers can't hold every character. A code with others is wrong anyway.
      "X-Access-Code": accessCode.replace(/[^\x20-\x7e]/g, "?"),
    },
    body: JSON.stringify({ question, conversation_id: conversationId }),
  });

  // The browser's EventSource can only send GET requests, so read the stream
  // here. An event ends with a blank line and can arrive in several pieces.
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      // stream: true keeps half a character until the rest of it arrives.
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop()!;
      for (const block of blocks) {
        const event = parseEvent(block);
        if (!event) continue;
        yield event;
        if (event.type === "answer" || event.type === "error") return;
      }
    }
  } catch {
    throw new ApiError("connection", LOST);
  } finally {
    reader.cancel().catch(() => {});
  }
  throw new ApiError("connection", LOST);
}

/** Read one event. Comments, which keep the connection open, give null. */
function parseEvent(block: string): AskEvent | null {
  let type = "";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) type = line.slice(7);
    if (line.startsWith("data: ")) data = line.slice(6);
  }
  return type ? ({ type, data: JSON.parse(data) } as AskEvent) : null;
}
