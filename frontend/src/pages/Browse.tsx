import { useEffect, useMemo, useState } from "react";
import type { CSSProperties } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import CategoryIcon from "../components/CategoryIcon";
import { categoryColor } from "../colors";
import { useI18n } from "../i18n";

interface Cluster {
  key: string;
  members: string[];
}

export default function Browse() {
  const { category } = useParams();
  const { t, tc } = useI18n();
  const [clusters, setClusters] = useState<Cluster[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("");

  useEffect(() => {
    api
      .clusters("category")
      .then((data) => setClusters(data.clusters))
      .catch((err) => setError(String(err)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    setFilter("");
  }, [category]);

  const active = useMemo(
    () => (category ? clusters.find((item) => item.key === category) : undefined),
    [clusters, category],
  );

  const members = useMemo(() => {
    const list = active?.members ?? [];
    const query = filter.trim().toLowerCase();
    return query ? list.filter((name) => name.toLowerCase().includes(query)) : list;
  }, [active, filter]);

  if (error) {
    return <div className="error-banner">{error}</div>;
  }

  if (loading && clusters.length === 0) {
    return <div className="skeleton" />;
  }

  if (category) {
    const color = categoryColor(category);
    return (
      <div>
        <span className="section-tag">
          {tc(category)}
          {active ? ` · ${active.members.length}` : ""}
        </span>
        <div className="page-head">
          <h1 className="cat-page-title">
            <span
              className="cat-icon"
              style={
                {
                  "--cat-accent": color.accent,
                  "--cat-soft": color.tint,
                } as CSSProperties
              }
            >
              <CategoryIcon category={category} size={18} />
            </span>
            {tc(category)}{" "}
            <span className="muted cat-count-inline">{active?.members.length ?? 0}</span>
          </h1>
          <span className="muted section-meta">{t("browse.sortNote")}</span>
        </div>
        <div className="filter-bar">
          <input
            type="search"
            value={filter}
            placeholder={t("browse.filter")}
            onChange={(event) => setFilter(event.target.value)}
          />
        </div>
        <div className="cmd-grid">
          {members.map((name) => (
            <Link
              key={name}
              className="cmd-card"
              style={{ "--cat-accent": color.accent, "--cat-soft": color.tint } as CSSProperties}
              to={`/c/${encodeURIComponent(name)}`}
            >
              <div className="cmd-card-top">
                <span className="name">{name}</span>
                <span className="cat-arrow">→</span>
              </div>
            </Link>
          ))}
        </div>
        {members.length === 0 && <p className="muted">{t("common.empty")}</p>}
      </div>
    );
  }

  return (
    <div>
      <span className="section-tag">{t("browse.title")}</span>
      <div className="page-head">
        <h1>{t("browse.title")}</h1>
        <span className="muted section-meta">
          {clusters.length} {t("home.categoriesUnit")}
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
    </div>
  );
}
