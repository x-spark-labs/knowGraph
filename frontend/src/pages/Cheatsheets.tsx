import { useEffect, useState } from "react";
import type { CSSProperties } from "react";
import { api } from "../api";
import type { Cheatsheet } from "../api";
import CopyButton from "../components/CopyButton";
import { sheetAccent } from "../colors";
import { useI18n } from "../i18n";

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
      <h1>{t("cheatsheets.title")}</h1>
      {error && <div className="error-banner">{error}</div>}
      {loading && <div className="skeleton" />}
      {!loading && !error && sheets.length === 0 && <p className="muted">{t("common.empty")}</p>}
      {sheets.map((sheet) => (
        <section
          className="panel sheet-panel"
          key={sheet.slug}
          style={{ "--sheet-accent": sheetAccent(sheet.slug), marginTop: 16 } as CSSProperties}
        >
          <h2>{sheet.title[lang]}</h2>
          <p className="muted">{sheet.hint[lang]}</p>
          {sheet.items.map((item) => (
            <div className="example" key={item.command}>
              <div style={{ flex: 1 }}>
                <code>{item.command}</code>
                <div className="muted" style={{ fontSize: 13 }}>
                  {item.note[lang]}
                </div>
              </div>
              <CopyButton value={item.command} />
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
