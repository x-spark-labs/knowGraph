import { useEffect, useState } from "react";
import type { CSSProperties } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, Cheatsheet, SearchHit } from "../api";
import SearchBox from "../components/SearchBox";
import { categoryColor, sheetAccent } from "../colors";
import { useI18n } from "../i18n";

interface Cluster {
  key: string;
  members: string[];
}

export default function Home() {
  const { t, lang } = useI18n();
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [clusters, setClusters] = useState<Cluster[]>([]);
  const [sheets, setSheets] = useState<Cheatsheet[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api
      .clusters("category")
      .then((data) => setClusters(data.clusters.slice(0, 8)))
      .catch(() => setClusters([]));
    api
      .cheatsheets()
      .then((data) => setSheets(data.cheatsheets.slice(0, 4)))
      .catch(() => setSheets([]));
  }, []);

  useEffect(() => {
    if (!query) {
      setHits([]);
      return;
    }
    setLoading(true);
    setError("");
    api
      .search(query, 20)
      .then((data) => setHits(data.hits))
      .catch((err) => setError(String(err)))
      .finally(() => setLoading(false));
  }, [query]);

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
      <section className="hero">
        <h1>{t("home.hero")}</h1>
        <p>{t("home.subtitle")}</p>
        <SearchBox initial={query} onSubmit={(value) => setParams({ q: value })} />
        <div className="kbd-hint">
          {t("home.hint")} <span className="kbd">/</span>
        </div>
      </section>

      {error && <div className="error-banner">{error}</div>}
      {loading && <div className="skeleton" />}
      {!loading && query && hits.length === 0 && !error && <p className="muted">{t("common.empty")}</p>}

      {hits.length > 0 && (
        <section>
          <h2 className="section-title">{t("home.results")}</h2>
          <div className="result-list">
            {hits.map((hit) => (
              <Link key={hit.name} className="result-item" to={`/c/${encodeURIComponent(hit.name)}`}>
                <strong>{hit.name}</strong>
                <span>{hit.summary}</span>
              </Link>
            ))}
          </div>
        </section>
      )}

      {!query && (
        <>
          <h2 className="section-title">{t("home.categories")}</h2>
          <div className="card-grid">
            {clusters.map((cluster) => (
              <Link
                key={cluster.key}
                className="card cat-card"
                style={{ "--cat-accent": categoryColor(cluster.key).accent } as CSSProperties}
                to={`/browse/${encodeURIComponent(cluster.key)}`}
              >
                <h3>{cluster.key}</h3>
                <p>
                  {cluster.members.length} {t("browse.count")}
                </p>
              </Link>
            ))}
          </div>

          <h2 className="section-title">{t("home.cheatsheets")}</h2>
          <div className="card-grid">
            {sheets.map((sheet) => (
              <Link
                key={sheet.slug}
                className="card sheet-card"
                style={{ "--sheet-accent": sheetAccent(sheet.slug) } as CSSProperties}
                to="/cheatsheets"
              >
                <h3>{sheet.title[lang]}</h3>
                <p>{sheet.hint[lang]}</p>
              </Link>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
