import { useMemo } from "react";

interface UsageToken {
  text: string;
  kind: "cmd" | "opt" | "pattern" | "file" | "bracket" | "plain";
}

interface UsagePart {
  tokens: UsageToken[];
}

const FILE_WORDS = new Set([
  "file",
  "files",
  "file1",
  "file2",
  "file3",
  "skip",
  "skip1",
  "skip2",
  "directory",
  "directories",
  "dir",
  "dirs",
  "path",
  "paths",
  "source",
  "sources",
  "dest",
  "destination",
  "input",
  "inputs",
  "output",
  "outputs",
]);

function classifyWord(word: string, first: boolean): UsageToken["kind"] {
  if (first) return "cmd";
  if (word.startsWith("-")) return "opt";
  const lower = word.toLowerCase();
  if (lower.startsWith("pattern")) return "pattern";
  if (lower.startsWith("option")) return "opt";
  if (FILE_WORDS.has(lower)) return "file";
  if (/^[A-Z][A-Z0-9_]*$/.test(word)) return "opt";
  return "plain";
}

function parseUsage(text: string): UsagePart[] {
  const rawParts = text.trim().split(/\s+/).filter(Boolean);
  let firstWord = true;
  return rawParts.map((part, partIndex) => {
    const tokens: UsageToken[] = [];
    const matcher = /\[|\]|\.\.\.|[^[\]\.]+|\./g;
    let match: RegExpExecArray | null;
    while ((match = matcher.exec(part)) !== null) {
      const chunk = match[0];
      if (chunk === "[" || chunk === "]") {
        tokens.push({ text: chunk, kind: "bracket" });
      } else if (chunk === "...") {
        tokens.push({ text: chunk, kind: "plain" });
      } else {
        const isFirst = firstWord && partIndex === 0 && /[A-Za-z]/.test(chunk);
        tokens.push({ text: chunk, kind: classifyWord(chunk, isFirst) });
        if (isFirst) firstWord = false;
      }
    }
    return { tokens };
  });
}

export default function UsageSynopsis({ text }: { text: string }) {
  const parts = useMemo(() => parseUsage(text), [text]);
  return (
    <div className="usage">
      {parts.map((part, index) => (
        <span className="usage-part" key={index}>
          {part.tokens.map((token, tokenIndex) =>
            token.kind === "plain" ? (
              <span key={tokenIndex}>{token.text}</span>
            ) : (
              <span
                key={tokenIndex}
                className={token.kind === "cmd" ? "cmd-name" : token.kind}
              >
                {token.text}
              </span>
            ),
          )}
          {index < parts.length - 1 ? " " : null}
        </span>
      ))}
    </div>
  );
}
