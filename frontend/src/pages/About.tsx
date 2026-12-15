import { useI18n } from "../i18n";

export default function About() {
  const { t } = useI18n();
  return (
    <div>
      <h1>{t("about.title")}</h1>
      <section className="panel">
        <p>{t("about.body")}</p>
        <p className="muted">{t("about.data")}: tldr-pages (CC-BY-4.0), GNU command knowledge.</p>
        <p className="muted">{t("about.license")}: CC-BY-4.0 · MIT</p>
      </section>
    </div>
  );
}
