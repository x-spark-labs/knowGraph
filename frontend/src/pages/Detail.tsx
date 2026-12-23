import { useEffect, useMemo, useState } from "react";
import type { CSSProperties } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import type { Snapshot, SourceAnalysis, SourceFunction } from "../api";
import CallGraph from "../components/CallGraph";
import type { CallGraphEdge, CallGraphNode } from "../components/CallGraph";
import CopyButton from "../components/CopyButton";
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

function fileLabel(path: string): string {
  const parts = path.split("/");
  return parts[parts.length - 1] || path;
}

function functionPurpose(sourceFunction: SourceFunction, lang: string): string {
  return lang === "zh" && sourceFunction.purpose_zh
    ? sourceFunction.purpose_zh
    : sourceFunction.purpose;
}

interface CallGraphData {
  nodes: CallGraphNode[];
  edges: CallGraphEdge[];
}

function buildCallGraph(analysis: SourceAnalysis): CallGraphData | null {
  const primaryNames = new Set(analysis.primary_functions.map((item) => item.name));
  const functions: SourceFunction[] = [];
  const seen = new Set<string>();
  for (const item of [...analysis.primary_functions, ...analysis.secondary_functions]) {
    if (seen.has(item.name)) continue;
    seen.add(item.name);
    functions.push(item);
  }
  if (functions.length === 0) return null;
  // Function notes read in a-z order regardless of primary/secondary grouping.
  functions.sort((a, b) => {
    const left = a.name.toLowerCase();
    const right = b.name.toLowerCase();
    if (left < right) return -1;
    if (left > right) return 1;
    return a.name < b.name ? -1 : a.name > b.name ? 1 : 0;
  });

  const edgeSet = new Set<string>();
  const edges: Array<[string, string]> = [];
  for (const sourceFunction of functions) {
    const targets = analysis.call_chain[sourceFunction.name] ?? [];
    for (const target of targets) {
      if (target === sourceFunction.name || !seen.has(target)) continue;
      const key = `${sourceFunction.name}\u0000${target}`;
      if (edgeSet.has(key)) continue;
      edgeSet.add(key);
      edges.push([sourceFunction.name, target]);
    }
  }
  if (edges.length === 0) return null;

  const adjacency = new Map<string, string[]>();
  for (const [sourceName, targetName] of edges) {
    const list = adjacency.get(sourceName) ?? [];
    list.push(targetName);
    adjacency.set(sourceName, list);
  }
  const depths = new Map<string, number>();
  const queue: string[] = [];
  for (const item of functions) {
    if (primaryNames.has(item.name)) {
      depths.set(item.name, 0);
      queue.push(item.name);
    }
  }
  while (queue.length > 0) {
    const current = queue.shift() as string;
    const currentDepth = depths.get(current) ?? 0;
    for (const target of adjacency.get(current) ?? []) {
      if (depths.has(target)) continue;
      depths.set(target, currentDepth + 1);
      queue.push(target);
    }
  }

  const nodes: CallGraphNode[] = functions.map((item) => ({
    ...item,
    depth: depths.get(item.name) ?? 0,
  }));
  return {
    nodes,
    edges: edges.map(([source, target]) => ({ source, target })),
  };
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

  useEffect(() => {
    setSnapshot(null);
    setError("");
    setTab("quick");
    setPipelines([]);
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

  if (error) {
    return <div className="error-banner">{error}</div>;
  }
  if (!snapshot) {
    return <div className="skeleton" />;
  }

  const rawDescription =
    lang === "zh" && snapshot.description_zh ? snapshot.description_zh : snapshot.description;
  const { clean: description, url: moreInfoUrl } = splitMoreInfo(rawDescription);
  const quickExamples = snapshot.examples.slice(0, 3);
  const examples = tab === "quick" ? quickExamples : snapshot.examples;

  return (
    <div>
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
        {snapshot.family && <span className="badge">{snapshot.family}</span>}
      </div>
      <p className="muted">{description}</p>

      <div className="tabs" role="tablist">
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
        <div>
          <section className="panel">
            <h2>{t("detail.usage")}</h2>
            <code>{snapshot.usage || snapshot.name}</code>
          </section>

          <section className="panel">
            <h2>{t("detail.examples")}</h2>
            {snapshot.examples.length === 0 && <p className="muted">{t("common.empty")}</p>}
            {examples.map((example) => (
              <div className="example" key={example}>
                <code>{example}</code>
                <CopyButton value={example} />
              </div>
            ))}
            {tab === "quick" && snapshot.examples.length > quickExamples.length && (
              <p>
                <button onClick={() => setTab("full")}>{t("detail.full")}</button>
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
                  <h4>{t("detail.callGraph")}</h4>
                  <CallGraph
                    nodes={callGraph.nodes}
                    edges={callGraph.edges}
                    centerLabel={snapshot.name}
                  />
                  <h4>{t("detail.functionNotes")}</h4>
                  <div className="function-notes">
                    {callGraph.nodes.map((sourceFunction) => (
                      <div className="function-note" key={sourceFunction.name}>
                        <div className="function-note-title">
                          <code>{sourceFunction.name}()</code>
                          <span className="muted">
                            {fileLabel(sourceFunction.file_path)}:{sourceFunction.line_number}
                          </span>
                        </div>
                        <p className="muted">{functionPurpose(sourceFunction, lang)}</p>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </section>
          )}
        </div>

        <aside>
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
            <button onClick={() => navigate(`/graph?start=${encodeURIComponent(name)}`)}>
              {t("detail.openGraph")}
            </button>
          </section>

          {pipelines.length > 0 && (
            <section className="panel">
              <h2>{t("detail.pipelines")}</h2>
              {pipelines.slice(0, 3).map((commands, index) => (
                <div className="chips" key={index} style={{ marginBottom: 8 }}>
                  {commands.map((command, position) => (
                    <span key={`${command}-${position}`}>
                      <Link className="chip" to={`/c/${encodeURIComponent(command)}`}>
                        {command}
                      </Link>
                      {position < commands.length - 1 && <span className="muted"> → </span>}
                    </span>
                  ))}
                </div>
              ))}
            </section>
          )}

          <section className="panel">
            <h2>{t("detail.local")}</h2>
            <button onClick={refresh} disabled={refreshing}>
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
