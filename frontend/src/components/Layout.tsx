import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useI18n } from "../i18n";
import { useTheme } from "../theme";

export default function Layout() {
  const { lang, setLang, t } = useI18n();
  const { mode, setMode } = useTheme();
  const [menuOpen, setMenuOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const location = useLocation();
  const moreRef = useRef<HTMLDivElement>(null);
  const moreButtonRef = useRef<HTMLButtonElement>(null);
  const moreMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMenuOpen(false);
    setMoreOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!moreOpen) return;
    const frame = window.requestAnimationFrame(() => {
      moreMenuRef.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus();
    });
    const handleMouseDown = (event: MouseEvent) => {
      if (!moreRef.current?.contains(event.target as Node)) {
        setMoreOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setMoreOpen(false);
        moreButtonRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", handleMouseDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      window.cancelAnimationFrame(frame);
      document.removeEventListener("mousedown", handleMouseDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [moreOpen]);

  const handleMenuKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const items = Array.from(
      event.currentTarget.querySelectorAll<HTMLElement>('[role="menuitem"]'),
    );
    if (items.length === 0) return;
    const currentIndex = items.indexOf(document.activeElement as HTMLElement);
    const nextIndex =
      event.key === "ArrowDown"
        ? (currentIndex + 1) % items.length
        : (currentIndex - 1 + items.length) % items.length;
    items[nextIndex]?.focus();
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <NavLink to="/" className="brand">
            <svg className="brand-logo" viewBox="0 0 512 512" aria-hidden="true">
              <rect width="512" height="512" rx="112" fill="#FFFFFF" />
              <rect
                x="6"
                y="6"
                width="500"
                height="500"
                rx="106"
                fill="none"
                stroke="#E5E9EF"
                strokeWidth="4"
              />
              <g fill="none" stroke="#8B5A36" strokeWidth="15" strokeLinecap="round">
                <line x1="242" y1="280" x2="242" y2="378" />
                <line x1="270" y1="280" x2="270" y2="378" />
                <line x1="206" y1="378" x2="306" y2="378" />
              </g>
              <g
                fill="#CDEFD9"
                stroke="#2E8B68"
                strokeWidth="16"
                strokeLinejoin="round"
                strokeLinecap="round"
              >
                <path d="M256 64 L182 172 H330 Z" />
                <path d="M256 126 L150 234 H362 Z" />
                <path d="M256 190 L114 298 H398 Z" />
              </g>
              <g stroke="#E0A93B" strokeLinecap="round" fill="none">
                <line x1="202" y1="148" x2="252" y2="244" strokeWidth="13" />
                <line x1="252" y1="244" x2="318" y2="190" strokeWidth="11" />
              </g>
              <circle cx="202" cy="148" r="33" fill="#FFF6D8" stroke="#E0A93B" strokeWidth="9" />
              <circle cx="252" cy="244" r="27" fill="#FFF6D8" stroke="#E0A93B" strokeWidth="9" />
              <circle cx="318" cy="190" r="18" fill="#FFF6D8" stroke="#E0A93B" strokeWidth="8.5" />
            </svg>
            <span>
              know<b>Graph</b>
            </span>
          </NavLink>
          <nav className={menuOpen ? "nav open" : "nav"}>
            <NavLink to="/" end>
              {t("nav.home")}
            </NavLink>
            <NavLink to="/browse">{t("nav.browse")}</NavLink>
            <NavLink to="/graph">{t("nav.graph")}</NavLink>
            <NavLink to="/cheatsheets">{t("nav.cheatsheets")}</NavLink>
            <NavLink className="nav-mobile-only" to="/import-export">
              {t("nav.importExport")}
            </NavLink>
            <NavLink className="nav-mobile-only" to="/settings">
              {t("nav.settings")}
            </NavLink>
            <NavLink className="nav-mobile-only" to="/about">
              {t("nav.about")}
            </NavLink>
          </nav>
          <div className="topbar-actions">
            <div className="toggles">
              <button onClick={() => setLang(lang === "zh" ? "en" : "zh")}>
                {lang === "zh" ? "EN" : "中文"}
              </button>
              <button onClick={() => setMode(mode === "dark" ? "light" : "dark")}>
                {mode === "dark" ? "☀" : "☾"}
              </button>
            </div>
            <div
              className="nav-more"
              ref={moreRef}
              onBlur={(event) => {
                if (!event.currentTarget.contains(event.relatedTarget as Node)) {
                  setMoreOpen(false);
                }
              }}
            >
              <button
                type="button"
                ref={moreButtonRef}
                className={`more-trigger${moreOpen ? " open" : ""}`}
                aria-haspopup="menu"
                aria-expanded={moreOpen}
                aria-controls="nav-more-menu"
                onClick={() => setMoreOpen((open) => !open)}
                onKeyDown={(event) => {
                  if (event.key === "ArrowDown" && !moreOpen) {
                    event.preventDefault();
                    setMoreOpen(true);
                  }
                }}
              >
                <span>{t("nav.more")}</span>
                <svg className="chevron" viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M6 9l6 6 6-6" />
                </svg>
              </button>
              {moreOpen && (
                <div
                  id="nav-more-menu"
                  className="nav-menu"
                  role="menu"
                  aria-label={t("nav.more")}
                  ref={moreMenuRef}
                  onKeyDown={handleMenuKeyDown}
                >
                  <NavLink
                    role="menuitem"
                    to="/import-export"
                    className={({ isActive }) => `menu-item${isActive ? " active" : ""}`}
                    onClick={() => setMoreOpen(false)}
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M8 4v13M5 7l3-3 3 3M16 20V7M13 17l3 3 3-3" />
                    </svg>
                    {t("nav.importExport")}
                  </NavLink>
                  <NavLink
                    role="menuitem"
                    to="/settings"
                    className={({ isActive }) => `menu-item${isActive ? " active" : ""}`}
                    onClick={() => setMoreOpen(false)}
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h7M15 18h5" />
                      <circle cx="15" cy="6" r="2" />
                      <circle cx="9" cy="12" r="2" />
                      <circle cx="13" cy="18" r="2" />
                    </svg>
                    {t("nav.settings")}
                  </NavLink>
                  <NavLink
                    role="menuitem"
                    to="/about"
                    className={({ isActive }) => `menu-item${isActive ? " active" : ""}`}
                    onClick={() => setMoreOpen(false)}
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <circle cx="12" cy="12" r="9" />
                      <path d="M12 11v5M12 8h.01" />
                    </svg>
                    {t("nav.about")}
                  </NavLink>
                </div>
              )}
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
        </div>
      </header>
      <main className="page">
        <Outlet />
      </main>
      <footer className="footer">knowGraph · offline command knowledge</footer>
    </div>
  );
}
