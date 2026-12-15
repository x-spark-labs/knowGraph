import cytoscape from "cytoscape";
import type { Core, ElementDefinition } from "cytoscape";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import type { GraphEdge, GraphNode } from "../api";
import { useI18n } from "../i18n";

const EDGE_KINDS = [
  "similar",
  "complementary",
  "alternative",
  "predefined",
  "belongs_to",
  "implemented_in",
];

type Mode = "neighborhood" | "path";

export default function GraphPage() {
  const { t } = useI18n();
  const [params] = useSearchParams();
  const [start, setStart] = useState(params.get("start") ?? "grep");
  const [target, setTarget] = useState("sort");
  const [depth, setDepth] = useState(2);
  const [mode, setMode] = useState<Mode>("neighborhood");
  const [edgeTypes, setEdgeTypes] = useState<string[]>(["similar", "complementary", "alternative"]);
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [path, setPath] = useState<string[]>([]);
  const [error, setError] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;
    const cy = cytoscape({
      container: containerRef.current,
      style: [
        {
          selector: "node",
          style: {
            label: "data(label)",
            "font-size": 10,
            color: "#5b6270",
            "background-color": "#8fb8cc",
            "text-valign": "bottom",
            "text-margin-y": 4,
            width: 18,
            height: 18,
          },
        },
        { selector: "node[kind = 'command']", style: { "background-color": "#0a6190" } },
        {
          selector: "node[kind = 'category']",
          style: { "background-color": "#d9a441", shape: "round-rectangle" },
        },
        {
          selector: "node[kind = 'family']",
          style: { "background-color": "#7a7f8a", shape: "diamond" },
        },
        {
          selector: "edge",
          style: {
            width: 1,
            "line-color": "#b9c2cc",
            "target-arrow-color": "#b9c2cc",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
            "font-size": 7,
            label: "data(label)",
            color: "#8a93a0",
          },
        },
        { selector: "node.path", style: { "background-color": "#c2452d" } },
        { selector: "node:selected", style: { "border-width": 2, "border-color": "#c2452d" } },
      ],
      layout: { name: "cose", animate: false },
    });
    cy.on("tap", "node", (event) => {
      const data = event.target.data();
      setSelected({
        id: data.id,
        label: data.label,
        kind: data.kind,
        category: data.category ?? "",
        family: data.family ?? "",
      });
    });
    cy.on("tap", (event) => {
      if (event.target === cy) setSelected(null);
    });
    cyRef.current = cy;
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, []);

  function render(nodes: GraphNode[], edges: GraphEdge[], highlight: Set<string>) {
    const cy = cyRef.current;
    if (!cy) return;
    const elements: ElementDefinition[] = [
      ...nodes.map((node) => ({
        data: {
          id: node.id,
          label: node.label,
          kind: node.kind,
          category: node.category,
          family: node.family,
        },
      })),
      ...edges.map((edge, index) => ({
        data: {
          id: `${edge.source}->${edge.target}:${edge.kind}:${index}`,
          source: edge.source,
          target: edge.target,
          label: edge.kind,
        },
      })),
    ];
    cy.elements().remove();
    cy.add(elements);
    cy.nodes()
      .filter((node) => highlight.has(node.id()))
      .addClass("path");
    cy.layout({ name: "cose", animate: false }).run();
  }

  async function run() {
    setError("");
    setPath([]);
    try {
      if (mode === "neighborhood") {
        const result = await api.neighborhood(start, depth, edgeTypes);
        render(result.nodes, result.edges, new Set());
      } else {
        const result = await api.path(start, target);
        setPath(result.path);
        const hood = await api.neighborhood(start, Math.min(depth + 2, 3), edgeTypes);
        const ids = new Set(hood.nodes.map((node) => node.id));
        const extraNodes: GraphNode[] = result.path
          .filter((id) => !ids.has(id))
          .map((id) => ({ id, label: id, kind: "command", category: "", family: "" }));
        render([...hood.nodes, ...extraNodes], hood.edges, new Set(result.path));
      }
    } catch (err) {
      setError(String(err));
    }
  }

  useEffect(() => {
    run();
    // Run once on mount with the initial form state.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div>
      <h1>{t("graph.title")}</h1>
      {error && <div className="error-banner">{error}</div>}
      <div className="graph-layout">
        <div className="graph-panel">
          <div className="settings-row">
            <label>{t("graph.mode")}</label>
            <select value={mode} onChange={(event) => setMode(event.target.value as Mode)}>
              <option value="neighborhood">{t("graph.mode.neighborhood")}</option>
              <option value="path">{t("graph.mode.path")}</option>
            </select>
          </div>
          <div className="settings-row">
            <label>{t("graph.start")}</label>
            <input type="text" value={start} onChange={(event) => setStart(event.target.value)} />
          </div>
          {mode === "path" && (
            <div className="settings-row">
              <label>{t("graph.target")}</label>
              <input type="text" value={target} onChange={(event) => setTarget(event.target.value)} />
            </div>
          )}
          <div className="settings-row">
            <label>
              {t("graph.depth")}: {depth}
            </label>
            <input
              type="range"
              min={1}
              max={3}
              value={depth}
              onChange={(event) => setDepth(Number(event.target.value))}
            />
          </div>
          <div className="filter-row">
            <span>{t("graph.edgeTypes")}</span>
            {EDGE_KINDS.map((kind) => (
              <label key={kind} style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <input
                  type="checkbox"
                  checked={edgeTypes.includes(kind)}
                  onChange={(event) =>
                    setEdgeTypes((current) =>
                      event.target.checked
                        ? [...current, kind]
                        : current.filter((item) => item !== kind),
                    )
                  }
                />
                {t(`relations.${kind}`)}
              </label>
            ))}
          </div>
          <button className="primary" onClick={run}>
            {mode === "path" ? t("graph.findPath") : t("graph.query")}
          </button>

          {path.length > 0 && (
            <div className="drawer">
              <div className="chips">
                {path.map((name) => (
                  <Link key={name} className="chip" to={`/c/${encodeURIComponent(name)}`}>
                    {name}
                  </Link>
                ))}
              </div>
            </div>
          )}

          {selected && (
            <div className="drawer">
              <strong>{selected.label}</strong>
              <p className="muted">
                {selected.kind}
                {selected.category ? ` · ${selected.category}` : ""}
              </p>
              <Link to={`/c/${encodeURIComponent(selected.id)}`}>{t("graph.openDetail")}</Link>
            </div>
          )}
        </div>
        <div className="graph-canvas" ref={containerRef} />
      </div>
    </div>
  );
}
