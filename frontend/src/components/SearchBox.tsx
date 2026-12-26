import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { SearchScope } from "../api";
import { useI18n } from "../i18n";

interface Props {
  initial?: string;
  scope?: SearchScope;
  onSubmit: (query: string) => void;
}

export default function SearchBox({ initial = "", scope = "all", onSubmit }: Props) {
  const { t } = useI18n();
  const [value, setValue] = useState(initial);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setValue(initial);
  }, [initial]);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (event.key === "/" && target?.tagName !== "INPUT" && target?.tagName !== "SELECT") {
        event.preventDefault();
        inputRef.current?.focus();
      }
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, []);

  useEffect(() => {
    if (!value.trim()) {
      setSuggestions([]);
      return;
    }
    const timer = window.setTimeout(async () => {
      try {
        const data = await api.suggest(value.trim());
        setSuggestions(data.suggestions.slice(0, 6));
      } catch {
        setSuggestions([]);
      }
    }, 180);
    return () => window.clearTimeout(timer);
  }, [value]);

  const placeholder =
    scope === "function"
      ? t("home.placeholderFunction")
      : scope === "command"
        ? t("home.placeholderCommand")
        : t("home.placeholder");

  const submit = (query: string) => {
    if (!query.trim()) return;
    setSuggestions([]);
    onSubmit(query.trim());
  };

  return (
    <div className="search-shell">
      <svg className="search-icon" viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="M20 20l-3.5-3.5" />
      </svg>
      <input
        ref={inputRef}
        type="search"
        value={value}
        placeholder={placeholder}
        onChange={(event) => setValue(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter") submit(value);
        }}
      />
      <span className="kbd search-kbd" title={t("home.hint")}>
        /
      </span>
      {suggestions.length > 0 && (
        <div className="suggestions">
          {suggestions.map((name) => (
            <button key={name} onClick={() => submit(name)}>
              {name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
