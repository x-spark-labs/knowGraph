import { lazy, Suspense } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { I18nProvider } from "./i18n";
import About from "./pages/About";
import Browse from "./pages/Browse";
import Cheatsheets from "./pages/Cheatsheets";
import Detail from "./pages/Detail";
import Home from "./pages/Home";
import ImportExport from "./pages/ImportExport";
import Settings from "./pages/Settings";
import { ThemeProvider } from "./theme";

const GraphPage = lazy(() => import("./pages/GraphPage"));

export default function App() {
  return (
    <I18nProvider>
      <ThemeProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<Home />} />
              <Route path="c/:name" element={<Detail />} />
              <Route path="browse" element={<Browse />} />
              <Route path="browse/:category" element={<Browse />} />
              <Route path="cheatsheets" element={<Cheatsheets />} />
              <Route path="import-export" element={<ImportExport />} />
              <Route
                path="graph"
                element={
                  <Suspense fallback={<div className="skeleton" />}>
                    <GraphPage />
                  </Suspense>
                }
              />
              <Route path="settings" element={<Settings />} />
              <Route path="about" element={<About />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </ThemeProvider>
    </I18nProvider>
  );
}
