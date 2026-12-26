import { useEffect, useState } from "react";
import type { CSSProperties } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, Cheatsheet, SearchHit } from "../api";
import type { SearchScope } from "../api";
import CategoryIcon from "../components/CategoryIcon";
import CopyButton from "../components/CopyButton";
import HighlightedCommand from "../components/HighlightedCommand";
import SearchBox from "../components/SearchBox";
import { categoryColor, sheetAccent } from "../colors";
import { useI18n } from "../i18n";

interface Cluster {
  key: string;
  members: string[];
}

const SHEET_CATEGORY: Record<string, string> = {
  logs: "Text Processing",
  rename: "File Management",
  archives: "Archiving & Compression",
  stats: "Text Processing",
  permissions: "Users & Sessions",
  processes: "Processes & Jobs",
  network: "System Information",
  disk: "Disk & Storage",
};

export default function Home() {
  const { t, tc, lang } = useI18n();
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [clusters, setClusters] = useState<Cluster[]>([]);
  const [sheets, setSheets] = useState<Cheatsheet[]>([]);
  const [commandCount, setCommandCount] = useState(0);
  const [scope, setScope] = useState<SearchScope>("all");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api
      .clusters("category")
      .then((data) => setClusters(data.clusters))
      .catch(() => setClusters([]));
    api
      .cheatsheets()
      .then((data) => setSheets(data.cheatsheets.slice(0, 4)))
      .catch(() => setSheets([]));
    api
      .meta()
      .then((data) => setCommandCount(Number(data.pack.command_count ?? 0)))
      .catch(() => setCommandCount(0));
  }, []);

  useEffect(() => {
    if (!query) {
      setHits([]);
      return;
    }
    setLoading(true);
    setError("");
    api
      .search(query, 20, scope)
      .then((data) => setHits(data.hits))
      .catch((err) => setError(String(err)))
      .finally(() => setLoading(false));
  }, [query, scope]);

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName)) {
        return;
      }
      if (event.key === "Escape") {
        if (query) {
          event.preventDefault();
          setParams({});
        }
        return;
      }
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp") {
        return;
      }
      const items = Array.from(document.querySelectorAll<HTMLAnchorElement>(".result-item"));
      if (items.length === 0) {
        return;
      }
      event.preventDefault();
      const index = items.indexOf(document.activeElement as HTMLAnchorElement);
      const next =
        event.key === "ArrowDown" ? Math.min(items.length - 1, index + 1) : Math.max(0, index - 1);
      items[next]?.focus();
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [query, setParams]);

  return (
    <div>
      <section className="hero hero-banner">
        <h1>
          {t("home.heroLine1")}
          <br />
          <span>{t("home.heroLine2")}</span>
        </h1>
        <p>{t("home.subtitle")}</p>
        <div className="search-modes" role="tablist" aria-label={t("home.searchMode")}>
          {(["all", "function", "command"] as const).map((item) => (
            <button
              key={item}
              type="button"
              role="tab"
              aria-selected={scope === item}
              className={scope === item ? "active" : ""}
              onClick={() => setScope(item)}
            >
              {t(`home.mode.${item}`)}
            </button>
          ))}
        </div>
        <div className="hero-search">
          <SearchBox
            initial={query}
            scope={scope}
            onSubmit={(value) => setParams({ q: value })}
          />
        </div>
      </section>

      {error && <div className="error-banner">{error}</div>}
      {loading && <div className="skeleton" />}
      {!loading && query && hits.length === 0 && !error && (
        <p className="muted">{t("common.empty")}</p>
      )}

      {hits.length > 0 && (
        <section>
          <div className="page-head">
            <h2>
              {t("home.results")}
              <span className="muted"> · {t(`home.mode.${scope}`)}</span>
            </h2>
          </div>
          <div className="result-list">
            {hits.map((hit) => (
              <Link key={hit.name} className="result-item" to={`/c/${encodeURIComponent(hit.name)}`}>
                <strong>{hit.name}</strong>
                <span>{lang === "zh" && hit.summary_zh ? hit.summary_zh : hit.summary}</span>
              </Link>
            ))}
          </div>
        </section>
      )}

      {!query && (
        <>
          <div className="page-head">
            <h2>{t("home.categories")}</h2>
            <span className="muted section-meta">
              {commandCount > 0
                ? `${commandCount} ${t("home.commandsUnit")} · ${clusters.length} ${t("home.categoriesUnit")}`
                : ""}
            </span>
          </div>
          <div className="cat-grid">
            {clusters.map((cluster) => {
              const color = categoryColor(cluster.key);
              return (
                <Link
                  key={cluster.key}
                  className="cat-card"
                  style={
                    {
                      "--cat-accent": color.accent,
                      "--cat-soft": color.tint,
                    } as CSSProperties
                  }
                  to={`/browse/${encodeURIComponent(cluster.key)}`}
                >
                  <div className="cat-top">
                    <span className="cat-icon">
                      <CategoryIcon category={cluster.key} />
                    </span>
                    <div className="cat-meta">
                      <div className="cat-title">{tc(cluster.key)}</div>
                      <div className="cat-count">
                        {cluster.members.length} {t("home.commandsUnit")}
                      </div>
                    </div>
                    <span className="cat-arrow">→</span>
                  </div>
                  <div className="code-pills">
                    {cluster.members.slice(0, 4).map((member) => (
                      <span className="code-pill" key={member}>
                        {member}
                      </span>
                    ))}
                  </div>
                </Link>
              );
            })}
          </div>

          <div className="divider" />
          <div className="page-head">
            <h2>{t("home.cheatsheets")}</h2>
            <span className="muted section-meta">{t("home.sceneHint")}</span>
          </div>
          <div className="scene-grid">
            {sheets.map((sheet) => {
              const first = sheet.items[0];
              const accent = sheetAccent(sheet.slug);
              return (
                <div
                  className="scene-card"
                  key={sheet.slug}
                  style={{ "--sheet-accent": accent } as CSSProperties}
                >
                  <div className="scene-head">
                    <span className="scene-icon">
                      <CategoryIcon category={SHEET_CATEGORY[sheet.slug] ?? "Text Processing"} size={18} />
                    </span>
                    <div className="scene-meta">
                      <div className="scene-title">
                        <Link to="/cheatsheets" className="scene-link">
                          {sheet.title[lang]}
                        </Link>
                        <Link to="/cheatsheets" className="cat-arrow">
                          →
                        </Link>
                      </div>
                      <div className="scene-desc">{sheet.hint[lang]}</div>
                    </div>
                  </div>
                  {first && (
                    <div className="scene-code">
                      <HighlightedCommand command={first.command} />
                      <CopyButton value={first.command} />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
