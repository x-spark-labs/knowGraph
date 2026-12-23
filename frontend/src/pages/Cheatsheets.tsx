import { useEffect, useState } from "react";
import type { CSSProperties } from "react";
import { api } from "../api";
import type { Cheatsheet } from "../api";
import CategoryIcon from "../components/CategoryIcon";
import CopyButton from "../components/CopyButton";
import HighlightedCommand from "../components/HighlightedCommand";
import { sheetAccent } from "../colors";
import { useI18n } from "../i18n";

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

export default function Cheatsheets() {
  const { t, lang } = useI18n();
  const [sheets, setSheets] = useState<Cheatsheet[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .cheatsheets()
      .then((data) => setSheets(data.cheatsheets))
      .catch((err) => setError(String(err)))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div>
      <span className="section-tag">{t("nav.cheatsheets")}</span>
      <div className="page-head">
        <h1>{t("cheatsheets.title")}</h1>
        <span className="muted section-meta">{t("home.sceneHint")}</span>
      </div>
      {error && <div className="error-banner">{error}</div>}
      {loading && <div className="skeleton" />}
      {!loading && !error && sheets.length === 0 && <p className="muted">{t("common.empty")}</p>}
      <div className="scene-grid">
        {sheets.map((sheet) => (
          <section
            className="scene-card"
            key={sheet.slug}
            style={{ "--sheet-accent": sheetAccent(sheet.slug) } as CSSProperties}
          >
            <div className="scene-head">
              <span className="scene-icon">
                <CategoryIcon
                  category={SHEET_CATEGORY[sheet.slug] ?? "Text Processing"}
                  size={18}
                />
              </span>
              <div className="scene-meta">
                <h2 className="scene-title">{sheet.title[lang]}</h2>
                <div className="scene-desc">{sheet.hint[lang]}</div>
              </div>
            </div>
            <div className="sheet-items">
              {sheet.items.map((item) => (
                <div className="sheet-item" key={item.command}>
                  <div className="scene-code">
                    <HighlightedCommand command={item.command} />
                    <CopyButton value={item.command} />
                  </div>
                  <div className="muted sheet-note">{item.note[lang]}</div>
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
