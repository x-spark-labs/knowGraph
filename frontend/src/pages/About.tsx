import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { Meta } from "../api";
import { useI18n } from "../i18n";

export default function About() {
  const { t } = useI18n();
  const [meta, setMeta] = useState<Meta | null>(null);

  useEffect(() => {
    api
      .meta()
      .then(setMeta)
      .catch(() => setMeta(null));
  }, []);

  const engine = meta
    ? `${meta.graph.engine}${meta.graph.kuzu_version ? ` ${meta.graph.kuzu_version}` : ""}`
    : "";

  return (
    <div>
      <h1>{t("about.title")}</h1>
      <section className="panel about-card">
        <p style={{ marginTop: 0 }}>{t("about.body")}</p>
        {meta && (
          <div className="about-grid">
            <div>
              <span className="muted">{t("about.version")}</span>
              <strong>knowGraph {meta.version}</strong>
            </div>
            <div>
              <span className="muted">{t("settings.pack")}</span>
              <strong>
                pack {meta.pack.pack_version} · {meta.pack.command_count} {t("browse.count")}
              </strong>
            </div>
            <div>
              <span className="muted">{t("settings.engine")}</span>
              <strong>{engine}</strong>
            </div>
          </div>
        )}
        <p className="muted">
          {t("about.data")}:{" "}
          <a href="https://github.com/tldr-pages/tldr" target="_blank" rel="noreferrer">
            tldr-pages
          </a>{" "}
          (CC-BY-4.0), GNU command knowledge.
        </p>
        <p className="muted">{t("about.license")}: CC-BY-4.0 · MIT</p>
        <p className="about-links">
          <span className="muted">{t("about.links")}:</span>{" "}
          <Link to="/import-export">{t("nav.importExport")}</Link> ·{" "}
          <Link to="/cheatsheets">{t("nav.cheatsheets")}</Link> ·{" "}
          <Link to="/graph">{t("nav.graph")}</Link> ·{" "}
          <Link to="/browse">{t("nav.browse")}</Link>
        </p>
      </section>
    </div>
  );
}
