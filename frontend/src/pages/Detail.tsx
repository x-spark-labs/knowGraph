import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import type { ExampleDetail, Snapshot } from "../api";
import { buildCallGraph, callGraphNeighbors, callGraphPath } from "../callGraphData";
import CallGraph from "../components/CallGraph";
import CopyButton from "../components/CopyButton";
import FunctionNotes from "../components/FunctionNotes";
import HighlightedCommand from "../components/HighlightedCommand";
import SelectedFunctionBar from "../components/SelectedFunctionBar";
import UsageSynopsis from "../components/UsageSynopsis";
import { RELATION_COLORS, categoryColor } from "../colors";
import { useI18n } from "../i18n";

const RELATION_ORDER = ["similar", "complementary", "alternative", "predefined"] as const;

/** Split the "More information / 更多信息" sentence out of a description,
 *  so the intro shows clean text and the link is rendered separately in the
 *  full-reference panel, jumping straight to the official manual page. */
function splitMoreInfo(text: string): { clean: string; url: string } {
  const patterns = [
    /(更多信息)\s*[：:]\s*<([^>]+)>\s*。?/,
    /(More information)\s*:\s*<([^>]+)>\s*\.?/,
  ];
  for (const pattern of patterns) {
    const match = text.match(pattern);
    if (match && match.index !== undefined) {
      const clean = (text.slice(0, match.index) + text.slice(match.index + match[0].length))
        .replace(/\s+$/g, "")
        .trim();
      return { clean, url: match[2] };
    }
  }
  return { clean: text.trim(), url: "" };
}

function InlineCode({ text }: { text: string }) {
  const parts = text.split(/(`[^`]+`)/g).filter(Boolean);
  return (
    <>
      {parts.map((part, index) =>
        part.startsWith("`") && part.endsWith("`") ? (
          <code key={index}>{part.slice(1, -1)}</code>
        ) : (
          <span key={index}>{part}</span>
        ),
      )}
    </>
  );
}

function SourceFileTree({ filePath }: { filePath: string }) {
  const files = filePath
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
  const groups = new Map<string, string[]>();
  for (const file of files) {
    const slash = file.lastIndexOf("/");
    const dir = slash >= 0 ? file.slice(0, slash + 1) : "";
    const fileName = slash >= 0 ? file.slice(slash + 1) : file;
    const list = groups.get(dir) ?? [];
    list.push(fileName);
    groups.set(dir, list);
  }
  return (
    <div className="file-tree">
      {Array.from(groups.entries()).map(([dir, names]) => (
        <details key={dir || "."} open={files.length <= 12}>
          <summary>
            <code>{dir || "."}</code>
          </summary>
          <div className="file-tree-files">
            {names.map((fileName, index) => (
              <div key={fileName}>
                <span className="muted">{index === names.length - 1 ? "└─" : "├─"}</span>{" "}
                <code>{fileName}</code>
              </div>
            ))}
          </div>
        </details>
      ))}
    </div>
  );
}

export default function Detail() {
  const { name = "" } = useParams();
  const { t, tc, lang } = useI18n();
  const navigate = useNavigate();
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [tab, setTab] = useState<"quick" | "full">("quick");
  const [pipelines, setPipelines] = useState<string[][]>([]);
  const [selectedName, setSelectedName] = useState<string | null>(null);
  const notesRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setSnapshot(null);
    setError("");
    setTab("quick");
    setPipelines([]);
    setSelectedName(null);
    api
      .command(name)
      .then(setSnapshot)
      .catch((err) => setError(String(err)));
    api
      .pipelines(name)
      .then((data) => setPipelines(data.pipelines.map((pipeline) => pipeline.commands)))
      .catch(() => setPipelines([]));
  }, [name]);

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        if (document.querySelector(".mindmap.is-expanded")) return;
        navigate("/");
      }
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [navigate]);

  async function refresh() {
    setRefreshing(true);
    setError("");
    try {
      setSnapshot(await api.refresh(name));
    } catch (err) {
      setError(String(err));
    } finally {
      setRefreshing(false);
    }
  }

  const callGraph = useMemo(
    () => (snapshot?.source_analysis ? buildCallGraph(snapshot.source_analysis) : null),
    [snapshot],
  );

  const selectedNode = useMemo(
    () => (callGraph && selectedName ? callGraph.nodes.find((node) => node.name === selectedName) ?? null : null),
    [callGraph, selectedName],
  );
  const selectedPath = useMemo(
    () => (callGraph && selectedName ? callGraphPath(callGraph, selectedName) : []),
    [callGraph, selectedName],
  );
  const selectedNeighbors = useMemo(
    () => (callGraph && selectedName ? callGraphNeighbors(callGraph, selectedName) : []),
    [callGraph, selectedName],
  );

  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (!snapshot) {
    return <div className="skeleton" />;
  }

  const rawDescription =
    lang === "zh" && snapshot.description_zh ? snapshot.description_zh : snapshot.description;
  const { clean: description, url: moreInfoUrl } = splitMoreInfo(rawDescription);
  const exampleDetails: ExampleDetail[] =
    snapshot.example_details && snapshot.example_details.length > 0
      ? snapshot.example_details
      : snapshot.examples.map((example) => ({
          template: "",
          template_zh: "",
          description: "",
          description_zh: "",
          command: example,
        }));
  const quickExamples = exampleDetails.slice(0, 3);
  const examples = tab === "quick" ? quickExamples : exampleDetails;

  return (
    <div>
      <header className="detail-head">
        <div className="detail-title">
          <h1>{snapshot.name}</h1>
          {snapshot.category && (
            <span
              className="badge cat"
              style={{ "--cat-accent": categoryColor(snapshot.category).accent } as CSSProperties}
            >
              {tc(snapshot.category)}
            </span>
          )}
          {snapshot.family && <span className="badge family">{snapshot.family}</span>}
        </div>
        <p className="muted detail-intro">
          <InlineCode text={description} />
        </p>
      </header>

      <div className="tabs segmented" role="tablist">
        <button
          role="tab"
          aria-selected={tab === "quick"}
          className={tab === "quick" ? "active" : ""}
          onClick={() => setTab("quick")}
        >
          {t("detail.quick")}
        </button>
        <button
          role="tab"
          aria-selected={tab === "full"}
          className={tab === "full" ? "active" : ""}
          onClick={() => setTab("full")}
        >
          {t("detail.full")}
        </button>
      </div>

      <div className="detail-grid">
        <div className="detail-main">
          <section className="panel usage-card">
            <div className="usage-label">{t("detail.synopsis")}</div>
            <UsageSynopsis text={snapshot.usage || snapshot.name} />
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2>{t("detail.examples")}</h2>
              <span className="muted section-meta">{t("detail.examplesHint")}</span>
            </div>
            {exampleDetails.length === 0 && <p className="muted">{t("common.empty")}</p>}
            {examples.map((example) => {
              const template =
                lang === "zh" && example.template_zh ? example.template_zh : example.template;
              const purpose =
                lang === "zh" && example.description_zh
                  ? example.description_zh
                  : example.description;
              return (
                <div className="example-card" key={example.command}>
                  {template && (
                    <div className="example-template">
                      <span className="example-label">{t("detail.exampleTemplate")}</span>
                      <code>{template}</code>
                    </div>
                  )}
                  {purpose && (
                    <div className="example-purpose">
                      <span className="example-label">{t("detail.examplePurpose")}</span>
                      <span>
                        <InlineCode text={purpose} />
                      </span>
                    </div>
                  )}
                  <div className="example-row">
                    <span className="example-label">{t("detail.exampleReference")}</span>
                    <HighlightedCommand command={example.command} />
                    <CopyButton value={example.command} />
                  </div>
                </div>
              );
            })}
            {tab === "quick" && exampleDetails.length > quickExamples.length && (
              <p>
                <button type="button" className="btn" onClick={() => setTab("full")}>
                  {t("detail.full")}
                </button>
              </p>
            )}
          </section>

          {tab === "full" && snapshot.parameters.length > 0 && (
            <section className="panel">
              <h2>{t("detail.parameters")}</h2>
              {snapshot.parameters.map((parameter) => (
                <div className="option-row" key={parameter.name}>
                  <code>{parameter.name}</code>
                  <span className="muted">{parameter.description}</span>
                </div>
              ))}
            </section>
          )}

          {tab === "full" && moreInfoUrl && (
            <section className="panel">
              <h2>{t("detail.summary")}</h2>
              <p className="muted">
                <a href={moreInfoUrl} target="_blank" rel="noreferrer">
                  {t("detail.officialDocs")}
                </a>
              </p>
            </section>
          )}

          {tab === "full" && snapshot.source_analysis && (
            <section className="panel">
              <h2>{t("detail.sourceStructure")}</h2>
              <SourceFileTree filePath={snapshot.source_analysis.file_path} />
              {callGraph && (
                <>
                  <div className="panel-head">
                    <h4>{t("detail.callGraph")}</h4>
                    <span className="muted section-meta">{t("io.selectHint")}</span>
                  </div>
                  <CallGraph
                    nodes={callGraph.nodes}
                    edges={callGraph.edges}
                    centerLabel={snapshot.name}
                    selectedId={selectedName}
                    onSelect={setSelectedName}
                  />
                  <SelectedFunctionBar
                    node={selectedNode}
                    path={selectedPath}
                    onClear={() => setSelectedName(null)}
                    onLocate={() =>
                      notesRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })
                    }
                  />
                  <div ref={notesRef}>
                    <div className="panel-head">
                      <h4>{t("detail.functionNotes")}</h4>
                      <span className="muted section-meta">{t("io.fnListHint")}</span>
                    </div>
                    <FunctionNotes
                      nodes={callGraph.nodes}
                      selectedName={selectedName}
                      pathNames={selectedNeighbors}
                      onSelect={setSelectedName}
                      filterable
                    />
                  </div>
                </>
              )}
            </section>
          )}
        </div>

        <aside className="sticky-side">
          <section className="panel">
            <h2>{t("detail.relations")}</h2>
            {RELATION_ORDER.map((kind) => {
              const names = snapshot.relations[kind] ?? [];
              if (names.length === 0) return null;
              return (
                <div className="relation-group" key={kind}>
                  <h4>{t(`relations.${kind}`)}</h4>
                  <div className="chips">
                    {names.map((related) => (
                      <Link
                        key={related}
                        className="chip rel"
                        style={{ "--rel-color": RELATION_COLORS[kind] ?? "#98A0AE" } as CSSProperties}
                        to={`/c/${encodeURIComponent(related)}`}
                      >
                        {related}
                      </Link>
                    ))}
                  </div>
                </div>
              );
            })}
            <button
              type="button"
              className="btn full"
              onClick={() => navigate(`/graph?start=${encodeURIComponent(name)}`)}
            >
              {t("detail.openGraph")}
            </button>
          </section>

          {pipelines.length > 0 && (
            <section className="panel">
              <h2>{t("detail.pipelines")}</h2>
              {pipelines.slice(0, 3).map((commands, index) => (
                <div className="pipeline" key={index}>
                  {commands.map((command, position) => (
                    <span key={`${command}-${position}`} className="pipeline-step">
                      <Link className="p" to={`/c/${encodeURIComponent(command)}`}>
                        {command}
                      </Link>
                      {position < commands.length - 1 && <span className="muted">→</span>}
                    </span>
                  ))}
                </div>
              ))}
            </section>
          )}

          <section className="panel">
            <h2>{t("detail.local")}</h2>
            <button type="button" className="btn full" onClick={refresh} disabled={refreshing}>
              {refreshing ? t("common.loading") : t("detail.refresh")}
            </button>
            <p className="kbd-hint">
              <span className="kbd">Esc</span> {t("detail.keyboardHint")}
            </p>
          </section>
        </aside>
      </div>
    </div>
  );
}
