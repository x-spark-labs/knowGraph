import { useEffect, useState } from "react";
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

  return (
    <div>
      <span className="section-tag">{t("about.title")}</span>
      <h1>{t("about.title")}</h1>
      <section className="panel about-card">
        <p style={{ marginTop: 0 }}>{t("about.body")}</p>
        <p className="muted">{t("about.data")}: tldr-pages (CC-BY-4.0), GNU command knowledge.</p>
        <p className="muted" style={{ marginBottom: 0 }}>
          {t("about.license")}: CC-BY-4.0 · MIT
        </p>
        {meta && (
          <p className="muted" style={{ marginBottom: 0 }}>
            knowGraph {meta.version}
            {meta.pack.pack_version ? ` · pack ${meta.pack.pack_version}` : ""}
          </p>
        )}
      </section>
    </div>
  );
}
