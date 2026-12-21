import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useI18n } from "../i18n";
import { useTheme } from "../theme";

export default function Layout() {
  const { lang, setLang, t } = useI18n();
  const { mode, setMode } = useTheme();
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <NavLink to="/" className="brand">
            know<span>Graph</span>
          </NavLink>
          <nav className={menuOpen ? "nav open" : "nav"}>
            <NavLink to="/" end>
              {t("nav.home")}
            </NavLink>
            <NavLink to="/browse">{t("nav.browse")}</NavLink>
            <NavLink to="/graph">{t("nav.graph")}</NavLink>
            <NavLink to="/cheatsheets">{t("nav.cheatsheets")}</NavLink>
            <NavLink to="/settings">{t("nav.settings")}</NavLink>
            <NavLink to="/about">{t("nav.about")}</NavLink>
          </nav>
          <div className="toggles">
            <button onClick={() => setLang(lang === "zh" ? "en" : "zh")}>
              {lang === "zh" ? "EN" : "中文"}
            </button>
            <button onClick={() => setMode(mode === "dark" ? "light" : "dark")}>
              {mode === "dark" ? "☀" : "☾"}
            </button>
          </div>
          <button
            className="menu-toggle"
            aria-label={t("nav.menu")}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
          >
            {menuOpen ? "✕" : "☰"}
          </button>
        </div>
      </header>
      <main className="page">
        <Outlet />
      </main>
      <footer className="footer">knowGraph · offline command knowledge</footer>
    </div>
  );
}
