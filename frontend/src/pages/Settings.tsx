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
  const [showToken, setShowToken] = useState(false);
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
          <label htmlFor="settings-token">{t("settings.token")}</label>
          <div className="token-field">
            <input
              id="settings-token"
              type={showToken ? "text" : "password"}
              value={token}
              placeholder={t("settings.tokenHint")}
              autoComplete="off"
              onChange={(event) => setTokenValue(event.target.value)}
            />
            <button
              type="button"
              className="btn token-toggle"
              aria-label={showToken ? t("settings.hideToken") : t("settings.showToken")}
              title={showToken ? t("settings.hideToken") : t("settings.showToken")}
              onClick={() => setShowToken((value) => !value)}
            >
              {showToken ? (
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M3 3l18 18M10.6 10.7a2 2 0 0 0 2.7 2.7M9.9 5.2A10.4 10.4 0 0 1 12 5c5 0 8.5 4.4 9.5 7-.4 1-1.3 2.4-2.6 3.6M6.3 6.6C4.5 8 3.2 10 2.5 12c1 2.6 4.5 7 9.5 7 1.4 0 2.6-.3 3.7-.8" />
                </svg>
              ) : (
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M2.5 12C3.5 9.4 7 5 12 5s8.5 4.4 9.5 7c-1 2.6-4.5 7-9.5 7s-8.5-4.4-9.5-7z" />
                  <circle cx="12" cy="12" r="2.5" />
                </svg>
              )}
            </button>
          </div>
          <div>
            <button className="primary btn-fixed" onClick={save}>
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
