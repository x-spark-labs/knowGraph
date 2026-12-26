import cytoscape from "cytoscape";
import type { Core, ElementDefinition } from "cytoscape";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import type { GraphEdge, GraphNode, Snapshot } from "../api";
import SuggestionInput from "../components/SuggestionInput";
import UsageSynopsis from "../components/UsageSynopsis";
import { useI18n } from "../i18n";

const EDGE_KINDS = [
  "similar",
  "complementary",
  "alternative",
  "belongs_to",
  "implemented_in",
];

function expandEdgeTypes(kinds: string[]): string[] {
  const expanded = new Set(kinds);
  if (expanded.has("implemented_in")) expanded.add("calls");
  return Array.from(expanded);
}

const EDGE_COLORS: Record<string, string> = {
  similar: "#8FB2E0",
  complementary: "#DFAE71",
  alternative: "#86BF89",
  belongs_to: "#CE8B8B",
  implemented_in: "#70AFBA",
  calls: "#70AFBA",
  path: "#9B84D9",
};

const NODE_COLORS = {
  focus: { fill: "#FF5252", stroke: "#D93636" },
  similar: { fill: "#BBD6F5", stroke: "#739FD1" },
  complementary: { fill: "#F6D4A6", stroke: "#D29B59" },
  alternative: { fill: "#C6E5C8", stroke: "#73AD75" },
  belongs_to: { fill: "#F3C4C4", stroke: "#CE8B8B" },
  secondary: { fill: "#B6DCE4", stroke: "#70AFBA" },
};

function nodeClassForKind(kind: string): string {
  switch (kind) {
    case "similar":
      return "rel-blue";
    case "complementary":
      return "rel-pipe";
    case "alternative":
      return "rel-green";
    case "belongs_to":
      return "rel-cat";
    default:
      return "rel-sub";
  }
}

type Mode = "neighborhood" | "path" | "clusters";
type ClusterBy = "category" | "family";

function nodeDestination(node: GraphNode): string | null {
  if (node.kind === "command") return `/c/${encodeURIComponent(node.id)}`;
  if (node.kind === "function") {
    const owner = node.id.split(":")[1] ?? node.id;
    return `/c/${encodeURIComponent(owner)}`;
  }
  if (node.kind === "category") {
    return `/browse/${encodeURIComponent(node.id.replace(/^category:/, ""))}`;
  }
  return null;
}

function cleanDescription(text: string): string {
  return text.replace(/\s*(更多信息|More information)\s*[:：].*$/i, "").trim();
}

export default function GraphPage() {
  const { t, tc, lang } = useI18n();
  const navigate = useNavigate();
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
  const [selectedSnapshot, setSelectedSnapshot] = useState<Snapshot | null>(null);
  const [path, setPath] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const lastTapRef = useRef<{ id: string; time: number }>({ id: "", time: 0 });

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
    const cy = cytoscape({
      container: containerRef.current,
      style: [
        {
          selector: "node",
          style: {
            label: "data(label)",
            "font-size": 12,
            "font-weight": 600,
            color: "#000000",
            "background-color": "#B6DCE4",
            "border-color": "#70AFBA",
            "border-width": 1.5,
            "text-valign": "bottom",
            "text-margin-y": 5,
            "text-wrap": "wrap",
            "text-max-width": "90px",
            "text-background-color": "#ffffff",
            "text-background-opacity": 0.82,
            "text-background-padding": "2px",
            "text-background-shape": "roundrectangle",
            width: 24,
            height: 24,
          },
        },
        {
          selector: "node[kind = 'category']",
          style: {
            "background-color": "#F3C4C4",
            "border-color": "#CE8B8B",
            "border-width": 1.8,
            shape: "round-rectangle",
            width: 62,
            height: 40,
            label: "data(label)",
            "font-size": 10,
            color: "#000000",
            "text-valign": "center",
            "text-halign": "center",
            "text-wrap": "wrap",
            "text-max-width": "62px",
            "text-margin-y": 0,
          },
        },
        {
          selector: "node[kind = 'family']",
          style: {
            "background-color": "#B6DCE4",
            "border-color": "#70AFBA",
            shape: "diamond",
            width: 54,
            height: 44,
            label: "data(label)",
            "font-size": 10,
            color: "#000000",
            "text-valign": "center",
            "text-halign": "center",
            "text-wrap": "wrap",
            "text-max-width": "60px",
            "text-margin-y": 0,
          },
        },
        {
          selector: "node[kind = 'function']",
          style: {
            "background-color": "#B6DCE4",
            "border-color": "#70AFBA",
            "border-width": 1.5,
            shape: "round-rectangle",
            width: 26,
            height: 18,
            "font-size": 10,
          },
        },
        {
          selector: "edge",
          style: {
            width: 1.8,
            opacity: 0.65,
            "line-color": "#A8B3C2",
            "target-arrow-color": "#A8B3C2",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
          },
        },
        ...edgeKindStyles,
        {
          selector: "node.rel-blue",
          style: { "background-color": "#BBD6F5", "border-color": "#739FD1" },
        },
        {
          selector: "node.rel-pipe",
          style: { "background-color": "#F6D4A6", "border-color": "#D29B59" },
        },
        {
          selector: "node.rel-green",
          style: { "background-color": "#C6E5C8", "border-color": "#73AD75" },
        },
        {
          selector: "node.rel-cat",
          style: { "background-color": "#F3C4C4", "border-color": "#CE8B8B" },
        },
        {
          selector: "node.rel-sub",
          style: { "background-color": "#B6DCE4", "border-color": "#70AFBA" },
        },
        {
          selector: "node.focus",
          style: {
            "background-color": "#FF5252",
            "border-color": "#D93636",
            "border-width": 2.4,
            color: "#000000",
            "font-weight": 700,
            "overlay-color": "#FF5252",
            "overlay-opacity": 0.22,
            "overlay-padding": 6,
          },
        },
        {
          selector: "node.path",
          style: {
            "background-color": "#FF5252",
            "border-color": "#D93636",
            color: "#000000",
          },
        },
        {
          selector: "edge.focus-edge",
          style: {
            width: 2.4,
            opacity: 0.95,
            "line-color": "#FF5252",
            "target-arrow-color": "#FF5252",
          },
        },
        {
          selector: "edge.path-edge",
          style: { width: 2.4, opacity: 0.95, "line-color": "#FF5252", "target-arrow-color": "#FF5252" },
        },
        { selector: "node.selected", style: { "border-width": 3, "border-color": "#D29B59" } },
        {
          selector: "node.dim",
          style: {
            "background-color": "#EEF2F6",
            "border-color": "#CBD5E1",
            color: "#000000",
            opacity: 0.45,
          },
        },
        { selector: "edge.dim", style: { opacity: 0.25 } },
      ],
      layout: {
        name: "cose",
        animate: false,
        nodeRepulsion: 26000,
        idealEdgeLength: 90,
        nodeOverlap: 40,
        componentSpacing: 100,
        padding: 36,
      },
    });
    cy.on("tap", "node", (event) => {
      const node = event.target;
      const data = node.data();
      const payload: GraphNode = {
        id: data.id,
        label: data.label,
        kind: data.kind,
        category: data.category ?? "",
        family: data.family ?? "",
      };
      const now = Date.now();
      const previous = lastTapRef.current;
      lastTapRef.current = { id: data.id, time: now };
      if (previous.id === data.id && now - previous.time < 350) {
        const destination = nodeDestination(payload);
        if (destination) {
          navigate(destination);
          return;
        }
      }
      setSelected(payload);
      cy.elements().removeClass("selected dim");
      node.addClass("selected");
      const neighborhood = node.closedNeighborhood();
      cy.nodes().forEach((item) => {
        if (item.id() === node.id()) return;
        if (!neighborhood.contains(item)) item.addClass("dim");
      });
      cy.edges().forEach((edge) => {
        const connected = edge.source().id() === node.id() || edge.target().id() === node.id();
        if (!connected) edge.addClass("dim");
      });
    });
    cy.on("tap", (event) => {
      if (event.target === cy) {
        setSelected(null);
        cy.elements().removeClass("selected dim");
      }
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
    focusId?: string,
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
    if (highlight.size > 0) {
      cy.nodes().forEach((node) => {
        if (!highlight.has(node.id())) node.addClass("dim");
      });
    }
    if (focusId) {
      const focus = cy.getElementById(focusId);
      if (focus.nonempty()) focus.addClass("focus");
      const neighborKinds = new Map<string, string>();
      cy.edges().forEach((edge) => {
        const data = edge.data();
        if (data.source === focusId || data.target === focusId) {
          edge.addClass("focus-edge");
        }
        let neighborId: string | null = null;
        if (data.source === focusId) neighborId = data.target;
        else if (data.target === focusId) neighborId = data.source;
        if (neighborId && !neighborKinds.has(neighborId)) {
          neighborKinds.set(neighborId, data.kind);
        }
      });
      neighborKinds.forEach((kind, neighborId) => {
        const neighbor = cy.getElementById(neighborId);
        if (
          neighbor.nonempty() &&
          !neighbor.hasClass("focus") &&
          !neighbor.hasClass("path")
        ) {
          neighbor.addClass(nodeClassForKind(kind));
        }
      });
    }
    cy.edges().forEach((edge) => {
      const data = edge.data();
      const forward = `${data.source}->${data.target}`;
      const backward = `${data.target}->${data.source}`;
      if (pathPairs.has(forward) || pathPairs.has(backward)) {
        edge.addClass("path-edge");
      } else if (highlight.size > 0) {
        edge.addClass("dim");
      }
    });
    cy.layout({
      name: "cose",
      animate: false,
      nodeRepulsion: 26000,
      idealEdgeLength: 90,
      nodeOverlap: 40,
      componentSpacing: 100,
      padding: 36,
    }).run();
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
      const queryTypes = expandEdgeTypes(edgeTypes);
      if (mode === "neighborhood") {
        const result = await api.neighborhood(start, depth, queryTypes);
        render(result.nodes, result.edges, new Set(), new Set(), start);
      } else if (mode === "path") {
        const result = await api.path(start, target);
        setPath(result.path);
        const hood = await api.neighborhood(start, Math.min(depth + 2, 3), queryTypes);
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
          start,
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
              kind: "belongs_to",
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

  const selectedCommandName = selected
    ? selected.kind === "function"
      ? selected.id.split(":")[1] ?? ""
      : selected.kind === "command"
        ? selected.id
        : ""
    : "";

  useEffect(() => {
    if (!selectedCommandName) {
      setSelectedSnapshot(null);
      return;
    }
    let active = true;
    api
      .command(selectedCommandName)
      .then((snapshot) => {
        if (active) setSelectedSnapshot(snapshot);
      })
      .catch(() => {
        if (active) setSelectedSnapshot(null);
      });
    return () => {
      active = false;
    };
  }, [selectedCommandName]);

  const legendItems = [
    ...(mode === "clusters"
      ? []
      : [{ key: "focus", label: t("graph.focus"), ...NODE_COLORS.focus }]),
    { key: "similar", label: t("relations.similar"), ...NODE_COLORS.similar },
    {
      key: "complementary",
      label: t("relations.complementary"),
      ...NODE_COLORS.complementary,
    },
    { key: "alternative", label: t("relations.alternative"), ...NODE_COLORS.alternative },
    { key: "belongs_to", label: t("relations.belongs_to"), ...NODE_COLORS.belongs_to },
    { key: "secondary", label: t("graph.secondary"), ...NODE_COLORS.secondary },
  ];
  const edgeLegendItems = [
    { key: "similar", label: t("relations.similar"), color: EDGE_COLORS.similar },
    { key: "complementary", label: t("relations.complementary"), color: EDGE_COLORS.complementary },
    { key: "alternative", label: t("relations.alternative"), color: EDGE_COLORS.alternative },
    { key: "belongs_to", label: t("relations.belongs_to"), color: EDGE_COLORS.belongs_to },
    { key: "implemented_in", label: t("relations.implemented_in"), color: EDGE_COLORS.implemented_in },
    { key: "calls", label: t("relations.calls"), color: EDGE_COLORS.calls },
  ];

  return (
    <div>
      <div className="page-head">
        <h1>{t("graph.title")}</h1>
        <span className="muted section-meta">{t("graph.selectHint")}</span>
      </div>
      {error && <div className="error-banner">{error}</div>}
      <div className="graph-layout">
        <aside className="panel graph-controls">
          <div className="panel-label">{t("graph.mode")}</div>
          <select value={mode} onChange={(event) => setMode(event.target.value as Mode)}>
            <option value="neighborhood">{t("graph.mode.neighborhood")}</option>
            <option value="path">{t("graph.mode.path")}</option>
            <option value="clusters">{t("graph.mode.clusters")}</option>
          </select>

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
                  <label key={kind} className="check-row">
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

          <button className="btn-blue full btn-fixed" onClick={run}>
            {mode === "path" ? t("graph.findPath") : t("graph.query")}
          </button>
        </aside>

        <div className="graph-center">
          {loading && <p className="muted graph-loading">{t("common.loading")}</p>}
          <div className="graph-canvas" ref={containerRef} />
          <div className="legend">
            <span className="muted">{t("graph.legendNodes")}</span>
            {legendItems.map((item) => (
              <span className="legend-item" key={item.key}>
                <span
                  className="legend-dot"
                  style={{ background: item.fill, borderColor: item.stroke }}
                />
                {item.label}
              </span>
            ))}
          </div>
          <div className="legend legend-lines">
            <span className="muted">{t("graph.legendLines")}</span>
            {edgeLegendItems.map((item) => (
              <span className="legend-item" key={item.key}>
                <svg className="legend-line" width="22" height="8" viewBox="0 0 22 8" aria-hidden="true">
                  <line x1="1" y1="4" x2="17" y2="4" stroke={item.color} strokeWidth="2" />
                  <path d="M15 1 L21 4 L15 7 Z" fill={item.color} />
                </svg>
                {item.label}
              </span>
            ))}
          </div>
        </div>

        <aside className="panel graph-detail">
          <div className="panel-label">{t("graph.selected")}</div>
          {selected ? (
            <div className="graph-selected">
              <h3 className="mono">{selected.label}</h3>
              <div className="muted">
                {t(`graph.kind.${selected.kind}`)}
                {selected.category ? ` · ${tc(selected.category)}` : ""}
              </div>
              {selected.kind === "function" && selectedCommandName && (
                <div className="muted">
                  {t("graph.ownerCommand")}: <span className="mono">{selectedCommandName}</span>
                </div>
              )}
              {selectedSnapshot && (
                <div className="graph-selected-info">
                  <p className="muted">
                    {cleanDescription(
                      lang === "zh" && selectedSnapshot.description_zh
                        ? selectedSnapshot.description_zh
                        : selectedSnapshot.description,
                    )}
                  </p>
                  <div className="usage-label">{t("detail.synopsis")}</div>
                  <UsageSynopsis text={selectedSnapshot.usage || selectedSnapshot.name} />
                </div>
              )}
              {nodeDestination(selected) && (
                <Link className="btn full" to={nodeDestination(selected) as string}>
                  {t("graph.openDetail")}
                </Link>
              )}
            </div>
          ) : (
            <p className="muted">{t("graph.selectHint")}</p>
          )}
          {path.length > 0 && (
            <div className="graph-path">
              <h4>{t("relations.path")}</h4>
              <div className="chips">
                {path.map((name) => (
                  <Link key={name} className="chip" to={`/c/${encodeURIComponent(name)}`}>
                    {name}
                  </Link>
                ))}
              </div>
            </div>
          )}
          <div className="graph-help">
            <h4>{t("graph.helpTitle")}</h4>
            <ul>
              <li>{t("graph.helpShapes")}</li>
              <li>{t("graph.helpLines")}</li>
              <li>{t("graph.helpSimilar")}</li>
              <li>{t("graph.helpFunctions")}</li>
              <li>{t("graph.helpUsage")}</li>
            </ul>
          </div>
        </aside>
      </div>
    </div>
  );
}
