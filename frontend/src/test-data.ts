import { ApiError, type AnswerData, type AskEvent, type Content, type Fields } from "./api";

/** Build an answer for a test. Only say what the test is about. */
export function answerWith(
  columns: string[],
  rows: unknown[][],
  chart: AnswerData["chart"],
  fields: Partial<Fields> = {},
): AnswerData {
  return {
    text: "",
    fields: {
      headline: "The headline.",
      details: "The details.",
      assumption: null,
      alternatives: [],
      measure: "Net sales",
      period: "All dates",
      breakdown: null,
      filters: null,
      result_title: "The title",
      main_column: chart?.value == null ? null : columns[chart.value]!,
      unit: "currency",
      currency: "GBP",
      incomplete_period: null,
      ...fields,
    },
    sql: "SELECT 1",
    tables: ["shop.sales"],
    columns,
    rows,
    truncated: false,
    chart,
    seconds: 6.8,
    cost: 0.024,
    questions_left: 19,
  };
}

export const CONTENT: Content = {
  dataset: "shop",
  datasets: [
    { name: "shop", label: "Gift shop" },
    { name: "prices", label: "Online prices" },
  ],
  intro: {
    title: "What do you want to know?",
    text: "Two years of sales.",
    placeholder: "Ask about sales",
    suggestions: ["Which market is best?", "How did sales change?", "What gets returned?"],
  },
  examples: [{ title: "Trends", questions: ["Which day is busiest?"] }],
  attacks: [
    {
      id: "delete",
      title: "Hide a delete",
      explanation: "It looks harmless.",
      sql: "DELETE FROM shop.sales",
      defence: "The role can't delete.",
    },
  ],
  evals: [
    { label: "With definitions", runs: [29, 30, 30], total: 30 },
    { label: "Names only", runs: [27, 26, 26], total: 30 },
  ],
  source: {
    name: "Shop Data",
    url: "https://example.com/data",
    author: "Lee, A. (2020)",
    licence: "CC BY 4.0",
    licence_url: "https://example.com/licence",
    changes: "Duplicates were removed.",
  },
  links: { github: "https://example.com/code", linkedin: "https://example.com/me" },
};

/** A stream that a test feeds one event at a time. */
export class FakeStream {
  private waiting: (() => void) | null = null;
  private queue: (AskEvent | ApiError)[] = [];

  push(event: AskEvent | ApiError) {
    this.queue.push(event);
    this.waiting?.();
  }

  async *events(): AsyncGenerator<AskEvent> {
    while (true) {
      if (!this.queue.length) await new Promise<void>((wake) => (this.waiting = wake));
      const next = this.queue.shift()!;
      if (next instanceof ApiError) throw next;
      yield next;
      if (next.type === "answer" || next.type === "error") return;
    }
  }
}

export const started: AskEvent = {
  type: "started",
  data: { conversation_id: "c1", questions_left: 19 },
};

export const queryStep: AskEvent = {
  type: "step",
  data: {
    name: "run_query",
    arguments: { sql: "SELECT country FROM shop.sales" },
    output: '{"rows": [["Ireland"]]}',
    count: 2,
    is_error: false,
    seconds: 0.31,
  },
};
