import CopyButton from "../components/CopyButton";
import { useI18n } from "../i18n";

interface Sheet {
  slug: string;
  commands: string[];
}

const SHEETS: Sheet[] = [
  {
    slug: "logs",
    commands: [
      'grep -n "ERROR" app.log',
      "tail -f app.log",
      'sed -n "/START/,/END/p" app.log',
      "awk '{print $1}' app.log | sort | uniq -c | sort -rn | head",
    ],
  },
  {
    slug: "rename",
    commands: [
      "find . -name '*.txt' -exec rename 's/old/new/' {} +",
      'for f in *.txt; do mv "$f" "prefix_$f"; done',
      "find . -type f -name '*.log' -mtime +7 -delete",
    ],
  },
  {
    slug: "archives",
    commands: [
      "tar -czf archive.tar.gz dir/",
      "tar -xzf archive.tar.gz",
      "gzip -k file.txt",
      "unzip archive.zip -d target/",
    ],
  },
  {
    slug: "stats",
    commands: [
      "wc -l file.txt",
      "sort file.txt | uniq -c",
      "cut -d, -f2 data.csv | sort | uniq -c",
      "awk '{sum+=$1} END {print sum}' numbers.txt",
    ],
  },
];

export default function Cheatsheets() {
  const { t } = useI18n();
  return (
    <div>
      <h1>{t("cheatsheets.title")}</h1>
      {SHEETS.map((sheet) => (
        <section className="panel" key={sheet.slug} style={{ marginTop: 16 }}>
          <h2>{t(`cheatsheet.${sheet.slug}.title`)}</h2>
          <p className="muted">{t(`cheatsheet.${sheet.slug}.hint`)}</p>
          {sheet.commands.map((command) => (
            <div className="example" key={command}>
              <code>{command}</code>
              <CopyButton value={command} />
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}
