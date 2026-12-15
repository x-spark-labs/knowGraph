import { useEffect, useState } from "react";
import { api, getToken, setToken } from "../api";
import { useI18n } from "../i18n";
import { useTheme } from "../theme";
import type { ThemeMode } from "../theme";

export default function Settings() {
  const { t, lang, setLang } = useI18n();
  const { mode, setMode } = useTheme();
  const [token, setTokenValue] = useState(getToken());
  const [saved, setSaved] = useState(false);
  const [pack, setPack] = useState<Record<string, string> | null>(null);

  useEffect(() => {
    api
      .meta()
      .then((data) => setPack(data.pack))
      .catch(() => setPack(null));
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

        {pack && (
          <div className="settings-row">
            <label>{t("settings.pack")}</label>
            <p className="muted">
              pack {pack.pack_version} · {pack.command_count} {t("browse.count")} · {pack.family}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
