import styles from "./Sql.module.css";

// In order: text in quotes, a comment, a keyword, a number.
const PARTS =
  /('(?:[^']|'')*')|(--[^\n]*|\/\*[\s\S]*?\*\/)|\b(SELECT|FROM|JOIN|LEFT|RIGHT|INNER|OUTER|FULL|CROSS|ON|USING|WHERE|AND|OR|NOT|IN|IS|NULL|LIKE|ILIKE|BETWEEN|GROUP|ORDER|PARTITION|BY|HAVING|ASC|DESC|NULLS|LAST|FIRST|LIMIT|OFFSET|AS|WITH|UNION|ALL|DISTINCT|FILTER|OVER|CASE|WHEN|THEN|ELSE|END|INTERVAL|DELETE|INSERT|UPDATE|DROP|TABLE|RETURNING|SUM|COUNT|AVG|MIN|MAX|ROUND|COALESCE|NULLIF|LAG|LEAD|RANK|ROW_NUMBER|DATE_TRUNC|EXTRACT)\b|\b(\d+(?:\.\d+)?)\b/gi;
const KINDS = ["string", "comment", "keyword", "number"];

/** Split a query into coloured and plain parts. */
function split(text: string) {
  const parts: { text: string; kind?: string }[] = [];
  let end = 0;
  for (const match of text.matchAll(PARTS)) {
    if (match.index > end) parts.push({ text: text.slice(end, match.index) });
    const kind = KINDS[match.slice(1).findIndex((group) => group !== undefined)];
    parts.push({ text: match[0], kind });
    end = match.index + match[0].length;
  }
  parts.push({ text: text.slice(end) });
  return parts;
}

/** A query with its keywords, text and numbers coloured. */
export function Sql({ text }: { text: string }) {
  return (
    <pre className={styles.sql} tabIndex={0}>
      <code data-testid="sql">
        {split(text).map(({ text, kind }, index) =>
          kind ? (
            <span key={index} data-kind={kind}>
              {text}
            </span>
          ) : (
            text
          ),
        )}
      </code>
    </pre>
  );
}
