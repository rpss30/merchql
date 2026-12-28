/** Turn values from the database into text for people. */

import type { Unit } from "./api";

type Style = "full" | "short";

const EMPTY = "–";
const LOCALE = "en-GB";

function formatNumber(value: number, options: Intl.NumberFormatOptions): string {
  // A real minus sign is as wide as a digit, unlike a hyphen.
  // Short numbers use US style, which writes 1.4M instead of 1.4m.
  const locale = options.notation === "compact" ? "en-US" : LOCALE;
  return new Intl.NumberFormat(locale, options).format(value).replace("-", "−");
}

/** Keep two decimals, or two meaningful digits if the number is tiny. */
function decimals(value: number): Intl.NumberFormatOptions {
  const tiny = value !== 0 && Math.abs(value) < 0.01;
  return tiny ? { maximumSignificantDigits: 2 } : { maximumFractionDigits: 2 };
}

/** Write 1427125 as 1.43M, and leave the pence off £16.60. */
function shorten(value: number, unit: Unit): Intl.NumberFormatOptions {
  const wholePounds = unit === "currency" && Math.abs(value) >= 10 && Math.abs(value) < 1000;
  if (wholePounds) return { maximumFractionDigits: 0 };
  return { notation: "compact", maximumSignificantDigits: 3 };
}

/** Format the main number of an answer, using the unit the agent gave. */
export function formatValue(
  value: unknown,
  unit: Unit,
  currency: string | null,
  style: Style = "full",
): string {
  if (typeof value !== "number") return formatCell(value, "");
  if (unit === "percent") return `${formatNumber(value, decimals(value))}%`;
  if (unit === "fraction") return `${formatNumber(value * 100, decimals(value * 100))}%`;

  const size: Intl.NumberFormatOptions =
    style === "short" ? shorten(value, unit) : decimals(value);
  if (unit === "currency" && currency) {
    const pence = style === "full" && Math.abs(value) < 1000 ? 2 : 0;
    const digits =
      style === "short"
        ? size
        : { minimumFractionDigits: pence, maximumFractionDigits: pence };
    try {
      return formatNumber(value, { style: "currency", currency, ...digits });
    } catch {
      // Not a real currency code, so show the plain number.
    }
  }
  return formatNumber(value, size);
}

const ISO_DATE = /^\d{4}-\d{2}(-\d{2})?(T.*)?$/;

/** Check whether dates stand for whole months: all of them are a 1st. */
export function monthly(column: string, values: unknown[]): boolean {
  if (/month/i.test(column)) return true;
  const firsts = values.filter((value) => /^\d{4}-\d{2}(-01)?(T00:00:00)?$/.test(String(value)));
  return values.length > 1 && firsts.length === values.length;
}

/** Format a year, month, date or similar, using its column name as a hint. */
export function formatPeriod(value: unknown, column: string, style: Style = "full"): string {
  if (value === null || value === undefined) return EMPTY;
  const month = style === "full" ? "long" : "short";

  if (typeof value === "number") {
    if (/month/i.test(column) && value >= 1 && value <= 12) {
      return new Date(2000, value - 1).toLocaleDateString(LOCALE, { month });
    }
    return /quarter/i.test(column) ? `Q${value}` : String(value);
  }

  const text = String(value);
  if (!ISO_DATE.test(text)) return text;
  const wholeMonth = /month/i.test(column) || text.length === 7;
  const date = new Date(`${text.slice(0, 7)}-${text.slice(8, 10) || "01"}T00:00:00`);
  const options: Intl.DateTimeFormatOptions = { month, year: "numeric" };
  if (!wholeMonth) options.day = "numeric";
  return date.toLocaleDateString(LOCALE, options);
}

/** Check whether a number is a label, such as customer 12346 or the year 2010. */
function isLabel(value: number, column: string): boolean {
  if (!Number.isInteger(value)) return false;
  if (/(^|_)(id|key|code|number|no)$/i.test(column)) return true;
  // A column named prior_year can hold sales, so check the size as well.
  return /(^|_)year$/i.test(column) && value >= 1900 && value <= 2100;
}

/** Check whether a column needs two decimals on every number, so they line up. */
export function needsDecimals(values: unknown[]): boolean {
  const numbers = values.filter((value) => typeof value === "number");
  const isTiny = (value: number) => value !== 0 && Math.abs(value) < 0.01;
  return numbers.some((n) => !Number.isInteger(n)) && !numbers.some(isTiny);
}

/** Format any value for a table. */
export function formatCell(value: unknown, column: string, twoDecimals = false): string {
  if (value === null || value === undefined) return EMPTY;
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (typeof value === "number") {
    if (isLabel(value, column)) return String(value);
    const options = twoDecimals ? { minimumFractionDigits: 2 } : {};
    return formatNumber(value, { ...decimals(value), ...options });
  }
  if (typeof value === "object") return JSON.stringify(value);
  // Shorten 2009-12-01T07:45:00, and drop the time if it is midnight.
  return String(value).replace(
    /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}).*$/,
    (_, day, time) => (time === "00:00" ? day : `${day} ${time}`),
  );
}

/** Turn a column name such as net_sales into a heading: Net sales. */
export function heading(column: string): string {
  const words = column.replaceAll("_", " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
