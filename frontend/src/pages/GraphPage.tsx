import cytoscape from "cytoscape";
import type { Core, ElementDefinition } from "cytoscape";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import type { GraphEdge, GraphNode } from "../api";
import SuggestionInput from "../components/SuggestionInput";
import { CATEGORY_ACCENTS, RELATION_COLORS } from "../colors";
import { useI18n } from "../i18n";

const EDGE_KINDS = [
  "similar",
  "complementary",
  "alternative",
  "predefined",
  "belongs_to",
  "implemented_in",
];

const EDGE_COLORS: Record<string, string> = {
  ...RELATION_COLORS,
  belongs_to: "#FFD24C",
  implemented_in: "#98A0AE",
  path: "#FA4B2D",
};

type Mode = "neighborhood" | "path" | "clusters";
type ClusterBy = "category" | "family";

export default function GraphPage() {
  const { t, tc } = useI18n();
  const [searchParams, setSearchParams] = useSearchParams();
  const [mode, setMode] = useState<Mode>((searchParams.get("mode") as Mode) || "neighborhood");
  const [start, setStart] = useState(searchParams.get("start") ?? "grep");
  const [target, setTarget] = useState(searchParams.get("target") ?? "sort");
  const [depth, setDepth] = useState(Number(searchParams.get("depth") ?? 1));
  const [clusterBy, setClusterBy] = useState<ClusterBy>(
    searchParams.get("by") === "family" ? "family" : "category",
  );
  const [edgeTypes, setEdgeTypes] = useState<string[]>(
    searchParams.get("edges")?.split(",").filter(Boolean) ?? [
      "similar",
      "complementary",
      "alternative",
    ],
  );
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [path, setPath] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;
    const edgeKindStyles = Object.entries(EDGE_COLORS).map(([kind, color]) => ({
      selector: `edge[kind = "${kind}"]`,
      style: {
        "line-color": color,
        "target-arrow-color": color,
        "source-arrow-color": color,
      },
    }));
    const categoryStyles = Object.entries(CATEGORY_ACCENTS)
      .filter(([name]) => name !== "Uncategorized")
      .map(([name, color]) => ({
        selector: `node[kind = "command"][category = "${name}"]`,
        style: { "background-color": color },
      }));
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
        ...categoryStyles,
        {
          selector: "node[kind = 'category']",
          style: {
            "background-color": "#d9a441",
            shape: "round-rectangle",
            width: 58,
            height: 44,
            label: "data(label)",
            "font-size": 9,
            color: "#3a2f12",
            "text-valign": "center",
            "text-halign": "center",
            "text-wrap": "wrap",
            "text-max-width": "64px",
            "text-margin-y": 0,
          },
        },
        {
          selector: "node[kind = 'family']",
          style: {
            "background-color": "#7a7f8a",
            shape: "diamond",
            width: 52,
            height: 42,
            label: "data(label)",
            "font-size": 9,
            color: "#1c2430",
            "text-valign": "center",
            "text-halign": "center",
            "text-wrap": "wrap",
            "text-max-width": "60px",
            "text-margin-y": 0,
          },
        },
        {
          selector: "edge",
          style: {
            width: 1,
            "line-color": "#b9c2cc",
            "target-arrow-color": "#b9c2cc",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
          },
        },
        ...edgeKindStyles,
        { selector: "node.path", style: { "background-color": "#FA4B2D" } },
        { selector: "edge.path-edge", style: { width: 2.5 } },
        { selector: "node:selected", style: { "border-width": 2, "border-color": "#FF6B6B" } },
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

  function render(
    nodes: GraphNode[],
    edges: GraphEdge[],
    highlight: Set<string>,
    pathPairs: Set<string>,
  ) {
    const cy = cyRef.current;
    if (!cy) return;
    const elements: ElementDefinition[] = [
      ...nodes.map((node) => ({
        data: {
          id: node.id,
          label: node.kind === "category" ? tc(node.label) : node.label,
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
          kind: edge.kind,
          label: edge.kind,
        },
      })),
    ];
    cy.elements().remove();
    cy.add(elements);
    cy.nodes()
      .filter((node) => highlight.has(node.id()))
      .addClass("path");
    cy.edges().forEach((edge) => {
      const data = edge.data();
      const forward = `${data.source}->${data.target}`;
      const backward = `${data.target}->${data.source}`;
      if (pathPairs.has(forward) || pathPairs.has(backward)) {
        edge.addClass("path-edge");
      }
    });
    cy.layout({ name: "cose", animate: false }).run();
  }

  function syncUrl() {
    setSearchParams(
      {
        mode,
        start,
        target,
        depth: String(depth),
        edges: edgeTypes.join(","),
        ...(mode === "clusters" ? { by: clusterBy } : {}),
      },
      { replace: true },
    );
  }

  async function run() {
    setError("");
    setPath([]);
    setLoading(true);
    syncUrl();
    try {
      if (mode === "neighborhood") {
        const result = await api.neighborhood(start, depth, edgeTypes);
        render(result.nodes, result.edges, new Set(), new Set());
      } else if (mode === "path") {
        const result = await api.path(start, target);
        setPath(result.path);
        const hood = await api.neighborhood(start, Math.min(depth + 2, 3), edgeTypes);
        const ids = new Set(hood.nodes.map((node) => node.id));
        const extraNodes: GraphNode[] = result.path
          .filter((id) => !ids.has(id))
          .map((id) => ({ id, label: id, kind: "command", category: "", family: "" }));
        const pairs = new Set<string>();
        const extraEdges: GraphEdge[] = [];
        for (let index = 0; index < result.path.length - 1; index += 1) {
          const from = result.path[index];
          const to = result.path[index + 1];
          pairs.add(`${from}->${to}`);
          const exists = hood.edges.some(
            (edge) =>
              (edge.source === from && edge.target === to) ||
              (edge.source === to && edge.target === from),
          );
          if (!exists) {
            extraEdges.push({ source: from, target: to, kind: "path", weight: 1 });
          }
        }
        render(
          [...hood.nodes, ...extraNodes],
          [...hood.edges, ...extraEdges],
          new Set(result.path),
          pairs,
        );
      } else {
        const data = await api.clusters(clusterBy);
        const nodes = new Map<string, GraphNode>();
        const edges: GraphEdge[] = [];
        for (const cluster of data.clusters) {
          const clusterId = `${clusterBy}:${cluster.key}`;
          nodes.set(clusterId, {
            id: clusterId,
            label: clusterBy === "category" ? tc(cluster.key) : cluster.key,
            kind: clusterBy === "family" ? "family" : "category",
            category: clusterBy === "category" ? cluster.key : "",
            family: clusterBy === "family" ? cluster.key : "",
          });
          for (const member of cluster.members) {
            nodes.set(member, {
              id: member,
              label: member,
              kind: "command",
              category: clusterBy === "category" ? cluster.key : "",
              family: clusterBy === "family" ? cluster.key : "",
            });
            edges.push({
              source: member,
              target: clusterId,
              kind: clusterBy === "family" ? "implemented_in" : "belongs_to",
              weight: 1,
            });
          }
        }
        render(Array.from(nodes.values()), edges, new Set(), new Set());
      }
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    run();
    // Run once on mount with the initial form state from the URL.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const legendKinds =
    mode === "clusters"
      ? ["belongs_to", "implemented_in"]
      : [...EDGE_KINDS, ...(mode === "path" ? ["path"] : [])];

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
              <option value="clusters">{t("graph.mode.clusters")}</option>
            </select>
          </div>

          {mode !== "clusters" && (
            <div className="settings-row">
              <label>{t("graph.start")}</label>
              <SuggestionInput value={start} onChange={setStart} onSubmit={run} />
            </div>
          )}

          {mode === "path" && (
            <div className="settings-row">
              <label>{t("graph.target")}</label>
              <SuggestionInput value={target} onChange={setTarget} onSubmit={run} />
            </div>
          )}

          {mode === "clusters" && (
            <div className="settings-row">
              <label>{t("graph.clusterBy")}</label>
              <select
                value={clusterBy}
                onChange={(event) => setClusterBy(event.target.value as ClusterBy)}
              >
                <option value="category">{t("graph.by.category")}</option>
                <option value="family">{t("graph.by.family")}</option>
              </select>
            </div>
          )}

          {mode !== "clusters" && (
            <>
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
            </>
          )}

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
                {selected.category ? ` · ${tc(selected.category)}` : ""}
              </p>
              <Link to={`/c/${encodeURIComponent(selected.id)}`}>{t("graph.openDetail")}</Link>
            </div>
          )}
        </div>

        <div>
          {loading && <p className="muted graph-loading">{t("common.loading")}</p>}
          <div className="graph-canvas" ref={containerRef} />
          <div className="legend">
            <span className="muted">{t("graph.legend")}</span>
            {legendKinds.map((kind) => (
              <span className="legend-item" key={kind}>
                <span className="legend-dot" style={{ background: EDGE_COLORS[kind] }} />
                {t(`relations.${kind}`)}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
