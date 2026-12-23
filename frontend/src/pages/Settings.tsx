import { useEffect, useState } from "react";
import { api, getToken, setToken } from "../api";
import type { Meta } from "../api";
import { useI18n } from "../i18n";
import { useTheme } from "../theme";
import type { ThemeMode } from "../theme";

export default function Settings() {
  const { t, lang, setLang } = useI18n();
  const { mode, setMode } = useTheme();
  const [token, setTokenValue] = useState(getToken());
  const [saved, setSaved] = useState(false);
  const [meta, setMeta] = useState<Meta | null>(null);

  useEffect(() => {
    api
      .meta()
      .then(setMeta)
      .catch(() => setMeta(null));
  }, []);

  function save() {
    setToken(token.trim());
    setSaved(true);
    window.setTimeout(() => setSaved(false), 1200);
  }

  return (
    <div>
      <span className="section-tag">{t("nav.settings")}</span>
      <h1>{t("settings.title")}</h1>
      <div className="settings-grid">
        <div className="settings-row">
          <label>{t("settings.language")}</label>
          <select value={lang} onChange={(event) => setLang(event.target.value as "zh" | "en")}>
            <option value="zh">中文</option>
            <option value="en">English</option>
          </select>
        </div>

        <div className="settings-row">
          <label>{t("settings.theme")}</label>
          <select value={mode} onChange={(event) => setMode(event.target.value as ThemeMode)}>
            <option value="auto">{t("settings.theme.auto")}</option>
            <option value="light">{t("settings.theme.light")}</option>
            <option value="dark">{t("settings.theme.dark")}</option>
          </select>
        </div>

        <div className="settings-row">
          <label>{t("settings.token")}</label>
          <input
            type="text"
            value={token}
            placeholder={t("settings.tokenHint")}
            onChange={(event) => setTokenValue(event.target.value)}
          />
          <div>
            <button className="primary" onClick={save}>
              {saved ? t("settings.saved") : t("settings.save")}
            </button>
          </div>
        </div>

        {meta && (
          <>
            <div className="settings-row">
              <label>{t("settings.pack")}</label>
              <p className="muted">
                pack {meta.pack.pack_version} · {meta.pack.command_count} {t("browse.count")} ·{" "}
                {meta.pack.family}
              </p>
            </div>
            <div className="settings-row">
              <label>{t("settings.engine")}</label>
              <p className="muted">
                {meta.graph.engine}
                {meta.graph.kuzu_version
                  ? ` ${meta.graph.kuzu_version}`
                  : meta.graph.sqlite_version
                    ? ` ${meta.graph.sqlite_version}`
                    : ""}
              </p>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
