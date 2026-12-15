import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, Snapshot } from "../api";
import CopyButton from "../components/CopyButton";
import { useI18n } from "../i18n";

const RELATION_ORDER = ["similar", "complementary", "alternative", "predefined"] as const;

export default function Detail() {
  const { name = "" } = useParams();
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    setSnapshot(null);
    setError("");
    api
      .command(name)
      .then(setSnapshot)
      .catch((err) => setError(String(err)));
  }, [name]);

  async function refresh() {
    setRefreshing(true);
    setError("");
    try {
      setSnapshot(await api.refresh(name));
    } catch (err) {
      setError(String(err));
    } finally {
      setRefreshing(false);
    }
  }

  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (!snapshot) {
    return <div className="skeleton" />;
  }

  const description = lang === "zh" && snapshot.description_zh ? snapshot.description_zh : snapshot.description;

  return (
    <div>
      <div className="detail-title">
        <h1>{snapshot.name}</h1>
        {snapshot.category && <span className="badge">{snapshot.category}</span>}
        {snapshot.family && <span className="badge">{snapshot.family}</span>}
      </div>
      <p className="muted">{description}</p>

      <div className="detail-grid">
        <div>
          <section className="panel">
            <h2>{t("detail.usage")}</h2>
            <code>{snapshot.usage || snapshot.name}</code>
          </section>

          <section className="panel">
            <h2>{t("detail.examples")}</h2>
            {snapshot.examples.length === 0 && <p className="muted">{t("common.empty")}</p>}
            {snapshot.examples.map((example) => (
              <div className="example" key={example}>
                <code>{example}</code>
                <CopyButton value={example} />
              </div>
            ))}
          </section>

          {snapshot.parameters.length > 0 && (
            <section className="panel">
              <h2>{t("detail.parameters")}</h2>
              {snapshot.parameters.map((parameter) => (
                <div className="option-row" key={parameter.name}>
                  <code>{parameter.name}</code>
                  <span className="muted">{parameter.description}</span>
                </div>
              ))}
            </section>
          )}

          <section className="panel">
            <h2>{t("detail.summary")}</h2>
            <p style={{ whiteSpace: "pre-wrap" }}>{description}</p>
            {snapshot.source_url && (
              <p className="muted">
                <a href={snapshot.source_url} target="_blank" rel="noreferrer">
                  {t("detail.source")}
                </a>{" "}
                {snapshot.license}
              </p>
            )}
          </section>

          {snapshot.source_analysis && (
            <section className="panel">
              <h2>{t("detail.sourceStructure")}</h2>
              <p className="muted">{snapshot.source_analysis.file_path}</p>
              <h4>{t("detail.primaryFunctions")}</h4>
              {snapshot.source_analysis.primary_functions.map((sourceFunction) => (
                <div className="option-row" key={sourceFunction.name}>
                  <code>{sourceFunction.name}</code>
                  <span className="muted">
                    {sourceFunction.purpose}
                    {sourceFunction.callees.length > 0
                      ? ` · → ${sourceFunction.callees.join(", ")}`
                      : ""}
                  </span>
                </div>
              ))}
              {snapshot.source_analysis.secondary_functions.length > 0 && (
                <>
                  <h4>{t("detail.secondaryFunctions")}</h4>
                  <div className="chips">
                    {snapshot.source_analysis.secondary_functions.map((sourceFunction) => (
                      <span className="chip" key={sourceFunction.name}>
                        {sourceFunction.name}
                      </span>
                    ))}
                  </div>
                </>
              )}
              <h4>{t("detail.callChain")}</h4>
              {Object.entries(snapshot.source_analysis.call_chain).map(([source, targets]) => (
                <div className="option-row" key={source}>
                  <code>{source}</code>
                  <span className="muted">→ {targets.join(", ") || "—"}</span>
                </div>
              ))}
            </section>
          )}
        </div>

        <aside>
          <section className="panel">
            <h2>{t("detail.relations")}</h2>
            {RELATION_ORDER.map((kind) => {
              const names = snapshot.relations[kind] ?? [];
              if (names.length === 0) return null;
              return (
                <div className="relation-group" key={kind}>
                  <h4>{t(`relations.${kind}`)}</h4>
                  <div className="chips">
                    {names.map((related) => (
                      <Link key={related} className="chip" to={`/c/${encodeURIComponent(related)}`}>
                        {related}
                      </Link>
                    ))}
                  </div>
                </div>
              );
            })}
            <button onClick={() => navigate(`/graph?start=${encodeURIComponent(name)}`)}>
              {t("detail.openGraph")}
            </button>
          </section>

          <section className="panel">
            <h2>{t("detail.local")}</h2>
            <button onClick={refresh} disabled={refreshing}>
              {refreshing ? t("common.loading") : t("detail.refresh")}
            </button>
          </section>
        </aside>
      </div>
    </div>
  );
}
