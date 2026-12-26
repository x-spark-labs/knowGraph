import { useEffect, useMemo, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { api } from "../api";
import type { ExportFormat, SourceAnalysis, SourceFunction } from "../api";
import { buildCallGraph, callGraphNeighbors, callGraphPath } from "../callGraphData";
import CallGraph from "../components/CallGraph";
import type { CallGraphNode } from "../components/CallGraph";
import FunctionNotes from "../components/FunctionNotes";
import SelectedFunctionBar from "../components/SelectedFunctionBar";
import { useI18n } from "../i18n";

const ACCEPTED =
  ".c,.h,.cpp,.cc,.cxx,.hpp,.hh,.hxx,.ipp,.tpp,.inl,.c++,.h++";
const ACCEPTED_SUFFIXES = ACCEPTED.split(",");
const MAX_TOTAL_BYTES = 5 * 1024 * 1024;
const EXPORT_EXTENSIONS: Record<ExportFormat, string> = {
  markdown: ".md",
  txt: ".txt",
  docx: ".docx",
  json: ".json",
};

function defaultExportBase(commandName: string, format: ExportFormat): string {
  const suffix = format === "json" ? "-source-analysis" : "-call-graph";
  return `${commandName || "source"}${suffix}`;
}

function isSourceFile(file: File): boolean {
  const lower = file.name.toLowerCase();
  return ACCEPTED_SUFFIXES.some((suffix) => lower.endsWith(suffix));
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function sortByName<T extends SourceFunction>(items: T[]): T[] {
  return [...items].sort((a, b) => {
    const left = a.name.toLowerCase();
    const right = b.name.toLowerCase();
    if (left < right) return -1;
    if (left > right) return 1;
    return a.name < b.name ? -1 : a.name > b.name ? 1 : 0;
  });
}

export default function ImportExport() {
  const { t, lang } = useI18n();
  const [analysis, setAnalysis] = useState<SourceAnalysis | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [notice, setNotice] = useState("");
  const [dragging, setDragging] = useState(false);
  const [installed, setInstalled] = useState<string[]>([]);
  const [selectedCommand, setSelectedCommand] = useState("");
  const [format, setFormat] = useState<ExportFormat>("markdown");
  const [exportBase, setExportBase] = useState("");
  const [exportBaseEdited, setExportBaseEdited] = useState(false);
  const [exportLang, setExportLang] = useState<"zh" | "en">(lang);
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  const [selectedName, setSelectedName] = useState<string | null>(null);

  useEffect(() => {
    api
      .sourceCommands()
      .then((data) => setInstalled(data.commands))
      .catch(() => setInstalled([]));
  }, []);

  useEffect(() => {
    setExportLang(lang);
  }, [lang]);

  useEffect(() => {
    if (!analysis) return;
    setExportBase(defaultExportBase(analysis.command_name, format));
    setExportBaseEdited(false);
    // A new analysis resets the suggested name, while format switches only
    // update the extension and keep a user-edited base name.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [analysis]);

  useEffect(() => {
    if (!analysis || exportBaseEdited) return;
    setExportBase(defaultExportBase(analysis.command_name, format));
  }, [analysis, format, exportBaseEdited]);

  const callGraph = useMemo(() => (analysis ? buildCallGraph(analysis) : null), [analysis]);
  const totalSize = useMemo(() => files.reduce((sum, file) => sum + file.size, 0), [files]);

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

  const previewNodes = useMemo<CallGraphNode[]>(() => {
    if (callGraph) return callGraph.nodes;
    if (!analysis) return [];
    const seen = new Set<string>();
    const nodes: CallGraphNode[] = [];
    for (const item of [...analysis.primary_functions, ...analysis.secondary_functions]) {
      if (seen.has(item.name)) continue;
      seen.add(item.name);
      nodes.push({ ...item, depth: 0 });
    }
    return sortByName(nodes);
  }, [analysis, callGraph]);

  const edgeCount = useMemo(() => {
    if (!analysis) return 0;
    const names = new Set(previewNodes.map((node) => node.name));
    const keys = new Set<string>();
    for (const [source, targets] of Object.entries(analysis.call_chain)) {
      if (!names.has(source)) continue;
      for (const target of targets) {
        if (target !== source && names.has(target)) keys.add(`${source}\u0000${target}`);
      }
    }
    return keys.size;
  }, [analysis, previewNodes]);

  const applyFiles = (picked: File[]) => {
    if (picked.length === 0) return;
    const supported = picked.filter(isSourceFile);
    if (supported.length === 0) {
      setError(t("io.unsupportedFiles"));
      setNotice("");
      return;
    }
    const existingNames = new Set(files.map((file) => file.name));
    const fresh: File[] = [];
    let duplicates = 0;
    for (const file of supported) {
      if (existingNames.has(file.name)) {
        duplicates += 1;
        continue;
      }
      existingNames.add(file.name);
      fresh.push(file);
    }
    const next = [...files, ...fresh];
    if (next.reduce((sum, file) => sum + file.size, 0) > MAX_TOTAL_BYTES) {
      setError(t("io.tooLarge"));
      setNotice("");
      return;
    }
    const notes: string[] = [];
    const unsupported = picked.length - supported.length;
    if (unsupported > 0) notes.push(`${t("io.unsupportedSkipped")} (${unsupported})`);
    if (duplicates > 0) notes.push(`${t("io.duplicateSkipped")} (${duplicates})`);
    setFiles(next);
    setError("");
    setNotice(notes.join(" · "));
  };

  const onPickFiles = (event: ChangeEvent<HTMLInputElement>) => {
    applyFiles(Array.from(event.target.files ?? []));
    event.target.value = "";
  };

  const onDropFiles = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setDragging(false);
    applyFiles(Array.from(event.dataTransfer.files ?? []));
  };

  const removeFile = (index: number) => {
    setFiles(files.filter((_, position) => position !== index));
    setNotice("");
  };

  const clearFiles = () => {
    setFiles([]);
    setNotice("");
  };

  async function runAnalysis() {
    if (files.length === 0) return;
    setBusy(true);
    setError("");
    try {
      const payload = await Promise.all(
        files.map(async (file) => ({ path: file.name, content: await file.text() })),
      );
      const result = await api.analyzeSources(payload);
      setAnalysis(result);
      setSelectedName(null);
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function loadInstalled() {
    if (!selectedCommand) return;
    setBusy(true);
    setError("");
    try {
      const snapshot = await api.command(selectedCommand);
      if (!snapshot.source_analysis) {
        throw new Error(t("io.needAnalysis"));
      }
      setAnalysis(snapshot.source_analysis);
      setSelectedName(null);
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function runExport() {
    if (!analysis) return;
    setExporting(true);
    setError("");
    try {
      const { blob, filename } = await api.exportAnalysis({
        format,
        lang: exportLang,
        analysis,
        filename: exportBase.trim() ? `${exportBase.trim()}${EXPORT_EXTENSIONS[format]}` : "",
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(String(err));
    } finally {
      setExporting(false);
    }
  }

  return (
    <div>
      <h1>{t("io.title")}</h1>
      <p className="muted">{t("io.subtitle")}</p>
      {error && <div className="error-banner">{error}</div>}

      <div className="io-grid">
        <section className="panel io-card">
          <h2>{t("io.importTitle")}</h2>
          <p className="muted">{t("io.importHint")}</p>
          <label
            className={`io-drop${dragging ? " is-dragging" : ""}`}
            htmlFor="io-file-input"
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDropFiles}
          >
            <input
              id="io-file-input"
              className="io-file-input"
              type="file"
              multiple
              accept={ACCEPTED}
              onChange={onPickFiles}
            />
            <span className="io-drop-title">
              {files.length > 0 ? t("io.addFiles") : t("io.chooseFiles")}
            </span>
            <span className="muted io-drop-hint">{t("io.dropHint")}</span>
          </label>
          {notice && (
            <p className="muted io-file-note" role="status">
              {notice}
            </p>
          )}
          {files.length > 0 && (
            <div className="io-files">
              <div className="io-files-head">
                <span className="muted">
                  {t("io.filesChosen")} ({files.length}) · {formatSize(totalSize)}
                </span>
                <button type="button" onClick={clearFiles}>
                  {t("io.clearFiles")}
                </button>
              </div>
              <ul>
                {files.map((file, index) => (
                  <li key={`${file.name}-${index}`}>
                    <span className="io-file-name">
                      <code>{file.name}</code>
                      <span className="muted">{formatSize(file.size)}</span>
                    </span>
                    <button
                      type="button"
                      className="io-file-remove"
                      aria-label={`${t("io.removeFile")} ${file.name}`}
                      title={t("io.removeFile")}
                      onClick={() => removeFile(index)}
                    >
                      ×
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="muted io-auto-hint">{t("io.autoNameHint")}</p>
          <div className="io-actions">
            <button
              className="primary btn-fixed"
              type="button"
              onClick={runAnalysis}
              disabled={files.length === 0 || busy}
            >
              {busy ? t("io.analyzing") : t("io.analyze")}
            </button>
          </div>
          {installed.length > 0 && (
            <div className="io-installed">
              <label htmlFor="io-installed">{t("io.loadInstalled")}</label>
              <div className="io-row">
                <select
                  id="io-installed"
                  value={selectedCommand}
                  onChange={(event) => setSelectedCommand(event.target.value)}
                >
                  <option value="">{t("io.selectCommand")}</option>
                  {installed.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={loadInstalled}
                  disabled={!selectedCommand || busy}
                >
                  {t("io.load")}
                </button>
              </div>
            </div>
          )}
        </section>

        <section className="panel io-card">
          <h2>{t("io.exportTitle")}</h2>
          <p className="muted">{t("io.exportHint")}</p>
          <div className="settings-row">
            <label htmlFor="io-format">{t("io.format")}</label>
            <select
              id="io-format"
              value={format}
              onChange={(event) => setFormat(event.target.value as ExportFormat)}
            >
              <option value="markdown">{t("io.formatMarkdown")}</option>
              <option value="txt">{t("io.formatTxt")}</option>
              <option value="docx">{t("io.formatDocx")}</option>
              <option value="json">{t("io.formatJson")}</option>
            </select>
          </div>
          <div className="settings-row">
            <label htmlFor="io-lang">{t("io.exportLang")}</label>
            <select
              id="io-lang"
              value={exportLang}
              onChange={(event) => setExportLang(event.target.value as "zh" | "en")}
            >
              <option value="zh">中文</option>
              <option value="en">English</option>
            </select>
          </div>
          <div className="settings-row">
            <label htmlFor="io-filename">{t("io.filename")}</label>
            <div className="io-filename-field">
              <input
                id="io-filename"
                type="text"
                value={exportBase}
                placeholder={
                  analysis
                    ? defaultExportBase(analysis.command_name, format)
                    : t("io.filenamePlaceholder")
                }
                onChange={(event) => {
                  setExportBase(event.target.value);
                  setExportBaseEdited(true);
                }}
              />
              <span className="io-filename-ext" aria-hidden="true">
                {EXPORT_EXTENSIONS[format]}
              </span>
            </div>
          </div>
          {!analysis && <p className="muted">{t("io.needAnalysis")}</p>}
          <div className="io-actions io-export-actions">
            <button
              className="btn-blue btn-fixed"
              type="button"
              onClick={runExport}
              disabled={!analysis || exporting}
            >
              {exporting ? t("io.exporting") : t("io.export")}
            </button>
          </div>
        </section>
      </div>

      <section className="panel io-preview callout-card">
        <div className="panel-head">
          <h2>
            {t("io.previewTitle")}
            {analysis && <span className="preview-name">{analysis.command_name}</span>}
          </h2>
          <span className="muted section-meta">{t("io.selectHint")}</span>
        </div>
        {!analysis ? (
          <p className="muted">{t("io.empty")}</p>
        ) : (
          <>
            <div className="io-stats stat-badges">
              <span className="chip stat-badge">
                {t("io.statsFunctions")}: {previewNodes.length}
              </span>
              <span className="chip stat-badge">
                {t("io.statsEdges")}: {edgeCount}
              </span>
              <span className="chip stat-badge">
                {t("io.statsFiles")}:{" "}
                {analysis.file_path.split(",").filter((item) => item.trim()).length}
              </span>
            </div>
            {callGraph ? (
              <>
                <CallGraph
                  nodes={callGraph.nodes}
                  edges={callGraph.edges}
                  centerLabel={analysis.command_name}
                  selectedId={selectedName}
                  onSelect={setSelectedName}
                />
                <SelectedFunctionBar
                  node={selectedNode}
                  path={selectedPath}
                  onClear={() => setSelectedName(null)}
                />
              </>
            ) : (
              <p className="muted">{t("io.empty")}</p>
            )}
            {previewNodes.length > 0 && (
              <>
                <div className="panel-head fn-list-head">
                  <h4>{t("detail.functionNotes")}</h4>
                  <span className="muted section-meta">{t("io.fnListHint")}</span>
                </div>
                <FunctionNotes
                  nodes={previewNodes}
                  selectedName={selectedName}
                  pathNames={selectedNeighbors}
                  onSelect={setSelectedName}
                  filterable
                />
              </>
            )}
          </>
        )}
      </section>
    </div>
  );
}
