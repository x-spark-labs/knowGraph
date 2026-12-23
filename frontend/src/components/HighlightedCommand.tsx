interface Token {
  text: string;
  kind: "cmd" | "flag" | "str" | "url" | "var" | "plain" | "space";
}

function classify(token: string, previous: string, firstWord: boolean): Token["kind"] {
  if (/^\s+$/.test(token)) return "space";
  if (/^(".*"|'.*')$/.test(token)) return "str";
  if (/^https?:\/\//.test(token)) return "url";
  if (/^--?[A-Za-z0-9]/.test(token)) return "flag";
  if (/^(\{\{.*\}\}|<[A-Z_]+>|[A-Z][A-Z0-9_]{2,})$/.test(token)) return "var";
  if (firstWord || previous === "|" || previous === "&&" || previous === ";") return "cmd";
  return "plain";
}

function tokenize(command: string): Token[] {
  const parts = command.match(/"[^"]*"|'[^']*'|https?:\/\/\S+|\S+|\s+/g) ?? [command];
  let first = true;
  let previous = "";
  return parts.map((text) => {
    const kind = classify(text, previous, first && !/^\s+$/.test(text));
    if (kind !== "space") {
      first = false;
      previous = text;
    }
    return { text, kind };
  });
}

export default function HighlightedCommand({
  command,
  className = "",
}: {
  command: string;
  className?: string;
}) {
  return (
    <code className={`hl-command ${className}`.trim()}>
      {tokenize(command).map((token, index) =>
        token.kind === "space" ? (
          token.text
        ) : (
          <span key={index} className={`code-${token.kind}`}>
            {token.text}
          </span>
        ),
      )}
    </code>
  );
}
