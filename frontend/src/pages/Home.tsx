import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, SearchHit } from "../api";
import SearchBox from "../components/SearchBox";
import { useI18n } from "../i18n";

interface Cluster {
  key: string;
  members: string[];
}

const CHEATSHEETS = ["logs", "rename", "archives", "stats"];

export default function Home() {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [clusters, setClusters] = useState<Cluster[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api
      .clusters("category")
      .then((data) => setClusters(data.clusters.slice(0, 8)))
      .catch(() => setClusters([]));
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
              <Link key={cluster.key} className="card" to={`/browse/${encodeURIComponent(cluster.key)}`}>
                <h3>{cluster.key}</h3>
                <p>
                  {cluster.members.length} {t("browse.count")}
                </p>
              </Link>
            ))}
          </div>

          <h2 className="section-title">{t("home.cheatsheets")}</h2>
          <div className="card-grid">
            {CHEATSHEETS.map((slug) => (
              <Link key={slug} className="card" to="/cheatsheets">
                <h3>{t(`cheatsheet.${slug}.title`)}</h3>
                <p>{t(`cheatsheet.${slug}.hint`)}</p>
              </Link>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
