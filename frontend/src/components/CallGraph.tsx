import { useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
import type { SourceFunction } from "../api";
import { MINDMAP_BRANCH_COLORS, mindmapBranchColor } from "../colors";
import { useI18n } from "../i18n";

export interface CallGraphNode extends SourceFunction {
  depth: number;
}

export interface CallGraphEdge {
  source: string;
  target: string;
}

interface Props {
  nodes: CallGraphNode[];
  edges: CallGraphEdge[];
  centerLabel?: string;
  selectedId?: string | null;
  onSelect?: (id: string | null) => void;
}

const VIEWPORT_HEIGHT = 540;
const MIN_ZOOM = 0.35;
const MAX_ZOOM = 2.5;
const ROOT_FONT = 22;
const L1_FONT = 13;
const L2_FONT = 12.5;
const L3_FONT = 12.5;
const FONT_FAMILY = '"SF Mono", "JetBrains Mono", Menlo, Consolas, monospace';
const ELLIPSIS_LIMIT = 28;
const COLUMN_GAP = 150;
const ROW_GAP = 14;
const L1_MIN_BAND = 58;
const CORRIDOR_MARGIN = 30;
const LANE_SPACING = 8;
const CORNER_RADIUS = 18;
const LOOP_BASE = 34;
const LOOP_LANE = 14;
const MAX_LOOP_BULGE = COLUMN_GAP - 16;
const NEUTRAL_ACCENT = "#98A0AE";

let measureContext: CanvasRenderingContext2D | null | undefined;

function measureText(text: string, size: number, weight: number): number {
  if (measureContext === undefined) {
    measureContext = document.createElement("canvas").getContext("2d");
  }
  if (measureContext) {
    measureContext.font = `${weight} ${size}px ${FONT_FAMILY}`;
    return measureContext.measureText(text).width;
  }
  let width = 0;
  for (const char of text) {
    width += /[　-鿿＀-￯]/.test(char) ? size : size * 0.6;
  }
  return width;
}

function shortLabel(name: string): string {
  return name.length > ELLIPSIS_LIMIT ? `${name.slice(0, ELLIPSIS_LIMIT - 1)}…` : name;
}

interface TreeNode {
  id: string;
  label: string;
  depth: number;
  branch: number;
  parent: TreeNode | null;
  children: TreeNode[];
  w: number;
  h: number;
  x: number;
  y: number;
}

function nodeSize(label: string, depth: number): { w: number; h: number } {
  const text = shortLabel(label);
  if (depth === 0) {
    return { w: measureText(text, ROOT_FONT, 700) + 24, h: 40 };
  }
  if (depth === 1) {
    return { w: Math.max(72, measureText(text, L1_FONT, 600) + 36), h: 32 };
  }
  if (depth === 2) {
    return { w: Math.max(60, measureText(text, L2_FONT, 400) + 32), h: 28 };
  }
  return { w: measureText(text, L3_FONT, 400) + 10, h: 22 };
}

interface Tree {
  root: TreeNode;
  allNodes: TreeNode[];
}

function buildTree(nodes: CallGraphNode[], edges: CallGraphEdge[], centerLabel: string): Tree | null {
  if (nodes.length === 0) return null;
  const names = new Set(nodes.map((node) => node.name));
  const adjacency = new Map<string, string[]>();
  for (const edge of edges) {
    if (edge.source === edge.target || !names.has(edge.source) || !names.has(edge.target)) continue;
    const list = adjacency.get(edge.source) ?? [];
    if (!list.includes(edge.target)) list.push(edge.target);
    adjacency.set(edge.source, list);
  }

  const primary = nodes
    .filter((node) => node.depth === 0)
    .map((node) => node.name)
    .sort((a, b) => a.localeCompare(b));
  const hasIncoming = new Set(edges.map((edge) => edge.target));
  let roots =
    primary.length > 0
      ? primary
      : nodes
          .filter((node) => !hasIncoming.has(node.name))
          .map((node) => node.name)
          .sort((a, b) => a.localeCompare(b));
  if (roots.length === 0) roots = [...names].sort((a, b) => a.localeCompare(b));

  const allNodes: TreeNode[] = [];
  const makeNode = (
    id: string,
    label: string,
    depth: number,
    branch: number,
    parent: TreeNode | null,
  ): TreeNode => {
    const size = nodeSize(label, depth);
    const node: TreeNode = {
      id,
      label,
      depth,
      branch,
      parent,
      children: [],
      w: size.w,
      h: size.h,
      x: 0,
      y: 0,
    };
    allNodes.push(node);
    return node;
  };

  const singleRoot = roots.length === 1;
  const root = singleRoot
    ? makeNode(roots[0], roots[0], 0, -1, null)
    : makeNode("__center__", centerLabel || roots[0], 0, -1, null);

  const visited = new Set<string>();
  if (singleRoot) visited.add(roots[0]);
  let branchIndex = 0;
  const queue: Array<{ tree: TreeNode; source: string }> = [];
  for (const id of roots) {
    if (singleRoot) {
      queue.push({ tree: root, source: id });
    } else {
      const child = makeNode(id, id, 1, branchIndex % 6, root);
      branchIndex += 1;
      root.children.push(child);
      visited.add(id);
      queue.push({ tree: child, source: id });
    }
  }

  while (queue.length > 0) {
    const { tree, source } = queue.shift() as { tree: TreeNode; source: string };
    const targets = (adjacency.get(source) ?? []).slice().sort((a, b) => a.localeCompare(b));
    for (const target of targets) {
      if (visited.has(target)) continue;
      visited.add(target);
      let branch = tree.branch;
      if (tree.depth === 0) {
        branch = branchIndex % 6;
        branchIndex += 1;
      }
      const child = makeNode(target, target, tree.depth + 1, branch, tree);
      tree.children.push(child);
      queue.push({ tree: child, source: target });
    }
  }

  return { root, allNodes };
}

interface LayoutEdge {
  parent: TreeNode;
  child: TreeNode;
  accent: string;
  marker: string;
  isTrunk: boolean;
  path: string;
}

interface RoutePoint {
  x: number;
  y: number;
}

interface CrossRoute {
  source: TreeNode;
  target: TreeNode;
  accent: string;
  marker: string;
  path: string;
}

interface Layout {
  root: TreeNode;
  visible: TreeNode[];
  edges: LayoutEdge[];
  routes: CrossRoute[];
  bounds: { minX: number; minY: number; maxX: number; maxY: number };
}

function markerId(branch: number): string {
  return branch >= 0 ? `mm-arrow-${((branch % 6) + 6) % 6}` : "mm-arrow-neutral";
}

/** Rounded orthogonal path: straight segments joined by quadratic corner curves. */
function roundedPath(points: RoutePoint[], radius: number): string {
  if (points.length < 2) return "";
  let d = `M ${points[0].x} ${points[0].y}`;
  for (let i = 1; i < points.length - 1; i += 1) {
    const prev = points[i - 1];
    const cur = points[i];
    const next = points[i + 1];
    const lenPrev = Math.hypot(cur.x - prev.x, cur.y - prev.y);
    const lenNext = Math.hypot(next.x - cur.x, next.y - cur.y);
    if (lenPrev < 0.5 || lenNext < 0.5) continue;
    const r = Math.min(radius, lenPrev / 2, lenNext / 2);
    const ax = cur.x - ((cur.x - prev.x) / lenPrev) * r;
    const ay = cur.y - ((cur.y - prev.y) / lenPrev) * r;
    const bx = cur.x + ((next.x - cur.x) / lenNext) * r;
    const by = cur.y + ((next.y - cur.y) / lenNext) * r;
    d += ` L ${ax} ${ay} Q ${cur.x} ${cur.y} ${bx} ${by}`;
  }
  const last = points[points.length - 1];
  d += ` L ${last.x} ${last.y}`;
  return d;
}

function layoutTree(tree: Tree, collapsed: Set<string>, rawEdges: CallGraphEdge[]): Layout {
  const visible: TreeNode[] = [];
  const visibleChildren = new Map<string, TreeNode[]>();
  const treePairs: Array<{ parent: TreeNode; child: TreeNode }> = [];

  const collect = (node: TreeNode): void => {
    visible.push(node);
    const children = collapsed.has(node.id) ? [] : node.children;
    visibleChildren.set(node.id, children);
    for (const child of children) {
      treePairs.push({ parent: node, child });
      collect(child);
    }
  };
  collect(tree.root);
  const root = tree.root;

  // Columns: main on the left, each depth in its own column, all nodes in a
  // column sharing the same left edge like an indented outline.
  const maxDepth = visible.reduce((max, node) => Math.max(max, node.depth), 0);
  const widthsByDepth = new Map<number, number>();
  for (const node of visible) {
    widthsByDepth.set(node.depth, Math.max(widthsByDepth.get(node.depth) ?? 0, node.w));
  }
  const colLeft = new Map<number, number>();
  const colRight = new Map<number, number>();
  let left = 0;
  for (let depth = 0; depth <= maxDepth; depth += 1) {
    const width = widthsByDepth.get(depth) ?? 0;
    colLeft.set(depth, left);
    colRight.set(depth, left + width);
    left += width + COLUMN_GAP;
  }

  // Vertical stacking: each subtree owns a horizontal band, children stacked
  // with uniform spacing. First-level modules get an equal minimum band so
  // the direct-call column stays evenly spaced.
  const heights = new Map<string, number>();
  const measure = (node: TreeNode): number => {
    const children = visibleChildren.get(node.id) ?? [];
    let height: number;
    if (children.length === 0) {
      height = node.h + ROW_GAP;
    } else {
      let total = 0;
      for (const child of children) total += measure(child);
      height = Math.max(node.h + ROW_GAP, total);
    }
    heights.set(node.id, height);
    return height;
  };
  measure(root);

  const place = (node: TreeNode, top: number): void => {
    node.x = (colLeft.get(node.depth) ?? 0) + node.w / 2;
    const children = visibleChildren.get(node.id) ?? [];
    const height = heights.get(node.id) ?? node.h + ROW_GAP;
    if (children.length === 0) {
      node.y = top + (height - ROW_GAP) / 2;
      return;
    }
    let childrenHeight = 0;
    for (const child of children) childrenHeight += heights.get(child.id) ?? 0;
    let cursor = top + (height - childrenHeight) / 2;
    for (const child of children) {
      place(child, cursor);
      cursor += heights.get(child.id) ?? 0;
    }
    const first = children[0];
    const last = children[children.length - 1];
    const middle = (first.y + last.y) / 2;
    node.y = Math.min(top + height - node.h / 2, Math.max(top + node.h / 2, middle));
  };

  const rootChildren = visibleChildren.get(root.id) ?? [];
  let bandCursor = 0;
  for (const child of rootChildren) {
    const own = heights.get(child.id) ?? child.h + ROW_GAP;
    const band = Math.max(own, L1_MIN_BAND);
    place(child, bandCursor + (band - own) / 2);
    bandCursor += band;
  }
  root.x = (colLeft.get(0) ?? 0) + root.w / 2;
  if (rootChildren.length > 0) {
    root.y = (rootChildren[0].y + rootChildren[rootChildren.length - 1].y) / 2;
  } else {
    root.y = 0;
  }

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const node of visible) {
    minX = Math.min(minX, node.x - node.w / 2);
    maxX = Math.max(maxX, node.x + node.w / 2);
    minY = Math.min(minY, node.y - node.h / 2);
    maxY = Math.max(maxY, node.y + node.h / 2);
  }

  // ---- Tree edges -------------------------------------------------------
  const rootChildIndex = new Map<string, number>();
  rootChildren.forEach((child, index) => rootChildIndex.set(child.id, index));
  const rootCount = rootChildren.length;

  const edges: LayoutEdge[] = treePairs.map(({ parent, child }) => {
    const accent = mindmapBranchColor(child.branch).accent;
    const marker = markerId(child.branch);
    const isTrunk = parent.depth === 0;
    let path: string;
    if (isTrunk) {
      // Gentle low-curvature fan-out from the entry node: horizontal tangents
      // at both ends, slight vertical offset at the start so lines separate.
      const index = rootChildIndex.get(child.id) ?? 0;
      const spread = rootCount > 1 ? Math.min(10, (rootCount - 1) * 1.4) : 0;
      const offset =
        rootCount > 1 && rootCount > 0 ? ((index / (rootCount - 1)) - 0.5) * 2 * spread : 0;
      const sx = root.x + root.w / 2 - 4;
      const sy = root.y + offset;
      const ex = child.x - child.w / 2;
      const ey = child.y;
      const dx = ex - sx;
      path = `M ${sx} ${sy} C ${sx + dx * 0.45} ${sy}, ${ex - dx * 0.45} ${ey}, ${ex} ${ey}`;
    } else {
      // Smooth S-curve expanding to the next column.
      const sx = parent.x + parent.w / 2;
      const sy = parent.y;
      const ex = child.x - child.w / 2;
      const ey = child.y;
      const midX = sx + (ex - sx) / 2;
      path = `M ${sx} ${sy} C ${midX} ${sy}, ${midX} ${ey}, ${ex} ${ey}`;
    }
    return { parent, child, accent, marker, isTrunk, path };
  });

  // ---- Cross-module calls ----------------------------------------------
  const visibleById = new Map(visible.map((node) => [node.id, node]));
  const treeKeys = new Set(treePairs.map(({ parent, child }) => `${parent.id}\u0000${child.id}`));
  const crossPairs: Array<{ source: TreeNode; target: TreeNode; start: number; end: number; lane: number }> = [];
  const seenCross = new Set<string>();
  for (const edge of rawEdges) {
    const key = `${edge.source}\u0000${edge.target}`;
    if (treeKeys.has(key) || seenCross.has(key)) continue;
    const source = visibleById.get(edge.source);
    const target = visibleById.get(edge.target);
    if (!source || !target || source === target) continue;
    seenCross.add(key);
    crossPairs.push({
      source,
      target,
      start: Math.min(source.y, target.y),
      end: Math.max(source.y, target.y),
      lane: 0,
    });
  }

  // Lanes work like interval partitioning: curves whose vertical spans overlap
  // get different lanes so nested loops stay separated like parentheses.
  const assignLanes = (items: typeof crossPairs): number => {
    const sorted = [...items].sort((a, b) => a.start - b.start);
    const laneEnds: number[] = [];
    for (const item of sorted) {
      let lane = laneEnds.findIndex((end) => end < item.start - 4);
      if (lane === -1) {
        lane = laneEnds.length;
        laneEnds.push(item.end);
      } else {
        laneEnds[lane] = item.end;
      }
      item.lane = lane;
    }
    return laneEnds.length;
  };

  const loopGroups = new Map<number, typeof crossPairs>();
  const adjacentGroups = new Map<number, typeof crossPairs>();
  for (const pair of crossPairs) {
    if (pair.source.depth === pair.target.depth) {
      const list = loopGroups.get(pair.source.depth) ?? [];
      list.push(pair);
      loopGroups.set(pair.source.depth, list);
    } else if (Math.abs(pair.source.depth - pair.target.depth) === 1) {
      const gap = Math.min(pair.source.depth, pair.target.depth);
      const list = adjacentGroups.get(gap) ?? [];
      list.push(pair);
      adjacentGroups.set(gap, list);
    }
  }
  const loopLanes = new Map<number, number>();
  for (const [depth, items] of loopGroups) loopLanes.set(depth, assignLanes(items));
  const adjacentLanes = new Map<number, number>();
  for (const [gapDepth, items] of adjacentGroups) adjacentLanes.set(gapDepth, assignLanes(items));

  // Cross-module calls: smooth dashed curves. Same-column calls arc out into
  // the gap on the right and come back into the target's right side; calls to
  // an adjacent column flow through the gap as a soft S; longer jumps use the
  // outer corridors so they never cut through module boxes.
  let corridorTop = 0;
  let corridorBottom = 0;

  const routes: CrossRoute[] = crossPairs.map(({ source, target, lane }) => {
    const accent = source.branch >= 0 ? mindmapBranchColor(source.branch).accent : NEUTRAL_ACCENT;
    const marker = markerId(source.branch);
    let path: string;
    let extent: RoutePoint[];

    if (source.depth === target.depth) {
      const sx = source.x + source.w / 2;
      const sy = source.y;
      const tx = target.x + target.w / 2;
      const ty = target.y;
      const baseRight = Math.max(sx, tx);
      const lanes = loopLanes.get(source.depth) ?? 1;
      const step = lanes > 1 ? Math.min(LOOP_LANE, (MAX_LOOP_BULGE - LOOP_BASE) / (lanes - 1)) : 0;
      const bulge = Math.min(MAX_LOOP_BULGE, LOOP_BASE + lane * step);
      const c1: RoutePoint = { x: baseRight + bulge, y: sy };
      const c2: RoutePoint = { x: baseRight + bulge, y: ty };
      path = `M ${sx} ${sy} C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${tx} ${ty}`;
      extent = [c1, c2];
    } else if (Math.abs(source.depth - target.depth) === 1) {
      const forward = target.depth > source.depth;
      const sx = forward ? source.x + source.w / 2 : source.x - source.w / 2;
      const tx = forward ? target.x - target.w / 2 : target.x + target.w / 2;
      const sy = source.y;
      const ty = target.y;
      const gap = Math.min(source.depth, target.depth);
      const lanes = adjacentLanes.get(gap) ?? 1;
      const gapLeft = (colRight.get(gap) ?? 0) + 12;
      const gapRight = (colLeft.get(gap + 1) ?? gapLeft + COLUMN_GAP) - 12;
      const midX =
        lanes > 1 ? gapLeft + ((gapRight - gapLeft) * (lane + 0.5)) / lanes : (sx + tx) / 2;
      const c1: RoutePoint = { x: midX, y: sy };
      const c2: RoutePoint = { x: midX, y: ty };
      path = `M ${sx} ${sy} C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${tx} ${ty}`;
      extent = [c1, c2];
    } else {
      const sx = source.x + source.w / 2;
      const sy = source.y;
      const tx = target.x + target.w / 2;
      const ty = target.y;
      const sourceLane = (colRight.get(source.depth) ?? 0) + 24;
      const targetLane = (colRight.get(target.depth) ?? 0) + 24;
      const useTop = sy + ty <= minY + maxY;
      const corridorY = useTop
        ? minY - CORRIDOR_MARGIN - corridorTop++ * LANE_SPACING
        : maxY + CORRIDOR_MARGIN + corridorBottom++ * LANE_SPACING;
      const points: RoutePoint[] = [
        { x: sx, y: sy },
        { x: sourceLane, y: sy },
        { x: sourceLane, y: corridorY },
        { x: targetLane, y: corridorY },
        { x: targetLane, y: ty },
        { x: tx, y: ty },
      ];
      path = roundedPath(points, CORNER_RADIUS);
      extent = points;
    }

    for (const point of extent) {
      minX = Math.min(minX, point.x);
      maxX = Math.max(maxX, point.x);
      minY = Math.min(minY, point.y);
      maxY = Math.max(maxY, point.y);
    }
    return { source, target, accent, marker, path };
  });

  return { root, visible, edges, routes, bounds: { minX, minY, maxX, maxY } };
}

function hiddenCount(node: TreeNode): number {
  let count = 0;
  for (const child of node.children) {
    count += 1 + hiddenCount(child);
  }
  return count;
}

interface Transform {
  x: number;
  y: number;
  k: number;
}

export default function CallGraph({
  nodes,
  edges,
  centerLabel = "",
  selectedId = null,
  onSelect,
}: Props) {
  const { t } = useI18n();
  const tree = useMemo(() => buildTree(nodes, edges, centerLabel), [nodes, edges, centerLabel]);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [collapsedForTree, setCollapsedForTree] = useState<Tree | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [transform, setTransform] = useState<Transform>({ x: 0, y: 0, k: 1 });
  const viewportRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<{
    pointerId: number;
    startX: number;
    startY: number;
    originX: number;
    originY: number;
    moved: boolean;
  } | null>(null);
  const draggedRef = useRef(false);
  const initializedRef = useRef(false);

  const selection = useMemo(() => {
    if (!tree || !selectedId) return null;
    const selectedNode = tree.allNodes.find((node) => node.id === selectedId);
    if (!selectedNode) return null;
    const relatedNodes = new Set<string>([selectedNode.id]);
    if (selectedNode.parent) relatedNodes.add(selectedNode.parent.id);
    for (const childNode of selectedNode.children) relatedNodes.add(childNode.id);
    for (const edge of edges) {
      if (edge.source === selectedId) relatedNodes.add(edge.target);
      else if (edge.target === selectedId) relatedNodes.add(edge.source);
    }
    return { relatedNodes };
  }, [tree, selectedId, edges]);

  // Start with second-level branches collapsed for dense graphs so they stay
  // readable instead of being scaled down to fit. Applied during render so the
  // first centering pass already sees the collapsed layout.
  if (tree !== collapsedForTree) {
    setCollapsedForTree(tree);
    const next = new Set<string>();
    if (tree && tree.allNodes.length > 24) {
      for (const node of tree.allNodes) {
        if (node.depth >= 1 && node.children.length > 0) next.add(node.id);
      }
    }
    setCollapsed(next);
  }

  const layout = useMemo(
    () => (tree ? layoutTree(tree, collapsed, edges) : null),
    [tree, collapsed, edges],
  );

  // Selecting a function from the notes list should reveal it when an ancestor
  // branch is collapsed.
  useEffect(() => {
    if (!tree || !selectedId) return;
    const node = tree.allNodes.find((item) => item.id === selectedId);
    if (!node) return;
    const ancestors = new Set<string>();
    let parent = node.parent;
    while (parent) {
      ancestors.add(parent.id);
      parent = parent.parent;
    }
    setCollapsed((current) => {
      if (![...ancestors].some((id) => current.has(id))) return current;
      const next = new Set(current);
      for (const id of ancestors) next.delete(id);
      return next;
    });
  }, [tree, selectedId]);

  const centerRoot = () => {
    const el = viewportRef.current;
    if (!el || !layout) return;
    const { bounds } = layout;
    const centerX = (bounds.minX + bounds.maxX) / 2;
    const centerY = (bounds.minY + bounds.maxY) / 2;
    const width = Math.max(1, bounds.maxX - bounds.minX);
    const height = Math.max(1, bounds.maxY - bounds.minY);
    const viewportHeight = el.clientHeight || VIEWPORT_HEIGHT;
    const fit = Math.min((el.clientWidth - 32) / width, (viewportHeight - 32) / height);
    const k = Math.min(1, Math.max(MIN_ZOOM, fit));
    setTransform({
      x: el.clientWidth / 2 - centerX * k,
      y: viewportHeight / 2 - centerY * k,
      k,
    });
  };

  useEffect(() => {
    if (!layout) return;
    centerRoot();
    initializedRef.current = true;
    // Only re-center when the graph data changes, not when branches collapse.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tree]);

  useEffect(() => {
    const frame = window.requestAnimationFrame(() => centerRoot());
    return () => window.cancelAnimationFrame(frame);
    // Re-fit when the expanded overlay changes the viewport size.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [expanded]);

  useEffect(() => {
    if (!expanded) return;
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const handler = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        setExpanded(false);
      }
    };
    document.addEventListener("keydown", handler);
    return () => {
      document.body.style.overflow = originalOverflow;
      document.removeEventListener("keydown", handler);
    };
  }, [expanded]);

  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    const observer = new ResizeObserver(() => {
      if (!initializedRef.current) centerRoot();
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    const handler = (event: WheelEvent) => {
      if (!event.ctrlKey && !event.metaKey) return;
      event.preventDefault();
      const rect = el.getBoundingClientRect();
      const factor = event.deltaY < 0 ? 1.12 : 1 / 1.12;
      zoomAt(factor, event.clientX - rect.left, event.clientY - rect.top);
    };
    el.addEventListener("wheel", handler, { passive: false });
    return () => el.removeEventListener("wheel", handler);
  }, []);

  if (!layout) return null;

  const zoomAt = (factor: number, px: number, py: number) => {
    setTransform((current) => {
      const nextK = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, current.k * factor));
      const ratio = nextK / current.k;
      return {
        x: px - (px - current.x) * ratio,
        y: py - (py - current.y) * ratio,
        k: nextK,
      };
    });
  };

  const zoomCenter = (factor: number) => {
    const el = viewportRef.current;
    if (!el) return;
    zoomAt(factor, el.clientWidth / 2, (el.clientHeight || VIEWPORT_HEIGHT) / 2);
  };

  const handlePointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return;
    dragRef.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      originX: transform.x,
      originY: transform.y,
      moved: false,
    };
    draggedRef.current = false;
    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const handlePointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    const dx = event.clientX - drag.startX;
    const dy = event.clientY - drag.startY;
    if (!drag.moved && Math.hypot(dx, dy) > 4) {
      drag.moved = true;
      draggedRef.current = true;
    }
    if (!drag.moved) return;
    setTransform((current) => ({ ...current, x: drag.originX + dx, y: drag.originY + dy }));
  };

  const endDrag = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    if (drag && drag.pointerId === event.pointerId) {
      dragRef.current = null;
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  };

  const toggle = (node: TreeNode) => {
    if (draggedRef.current || node.children.length === 0) return;
    setCollapsed((current) => {
      const next = new Set(current);
      if (next.has(node.id)) next.delete(node.id);
      else next.add(node.id);
      return next;
    });
  };

  const handleNodeClick = (node: TreeNode) => {
    if (draggedRef.current) return;
    if (onSelect) {
      onSelect(selectedId === node.id ? null : node.id);
      return;
    }
    toggle(node);
  };

  const handleNodeDoubleClick = (node: TreeNode) => {
    if (onSelect) toggle(node);
  };

  const expandAll = () => setCollapsed(new Set());
  const collapseBranches = () => {
    const next = new Set<string>();
    for (const node of tree?.allNodes ?? []) {
      if (node.depth >= 1 && node.children.length > 0) next.add(node.id);
    }
    setCollapsed(next);
  };

  const viewportWidth = viewportRef.current?.clientWidth ?? 1200;
  const viewportHeight = viewportRef.current?.clientHeight ?? VIEWPORT_HEIGHT;
  const cullMinX = -transform.x / transform.k - 200;
  const cullMaxX = viewportWidth / transform.k + 200;
  const cullMinY = -transform.y / transform.k - 200;
  const cullMaxY = (viewportHeight - transform.y) / transform.k + 200;
  const inView = (node: TreeNode) =>
    node.x + node.w >= cullMinX &&
    node.x - node.w <= cullMaxX &&
    node.y + node.h >= cullMinY &&
    node.y - node.h <= cullMaxY;

  return (
    <div className={`mindmap${expanded ? " is-expanded" : ""}`}>
      <div className="mindmap-toolbar">
        <button
          type="button"
          onClick={() => zoomCenter(1.2)}
          aria-label={t("detail.graphZoomIn")}
          title={t("detail.graphZoomIn")}
        >
          +
        </button>
        <button
          type="button"
          onClick={() => zoomCenter(1 / 1.2)}
          aria-label={t("detail.graphZoomOut")}
          title={t("detail.graphZoomOut")}
        >
          −
        </button>
        <button type="button" onClick={centerRoot}>
          {t("detail.graphReset")}
        </button>
        <button type="button" onClick={expandAll}>
          {t("detail.graphExpandAll")}
        </button>
        <button type="button" onClick={collapseBranches}>
          {t("detail.graphCollapseAll")}
        </button>
        <button type="button" onClick={() => setExpanded((value) => !value)}>
          {expanded ? t("detail.graphCollapseView") : t("detail.graphExpandView")}
        </button>
        <span className="mindmap-zoom">{Math.round(transform.k * 100)}%</span>
        <span className="mindmap-hint">{t("detail.graphHint")}</span>
      </div>
      <div
        ref={viewportRef}
        className="mindmap-viewport"
        style={expanded ? undefined : { height: VIEWPORT_HEIGHT }}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        onClick={(event) => {
          if (!onSelect || draggedRef.current) return;
          const target = event.target as Element;
          if (target.closest(".mindmap-node")) return;
          onSelect(null);
        }}
      >
        <svg width="100%" height="100%" role="img" aria-label="call graph">
          <defs>
            {MINDMAP_BRANCH_COLORS.map((color, index) => (
              <marker
                key={index}
                id={`mm-arrow-${index}`}
                viewBox="0 0 10 10"
                refX="9"
                refY="5"
                markerWidth="7"
                markerHeight="7"
                markerUnits="userSpaceOnUse"
                orient="auto"
              >
                <path d="M 1 1 L 9 5 L 1 9 z" fill={color.accent} />
              </marker>
            ))}
            <marker
              id="mm-arrow-neutral"
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="7"
              markerHeight="7"
              markerUnits="userSpaceOnUse"
              orient="auto"
            >
              <path d="M 1 1 L 9 5 L 1 9 z" fill={NEUTRAL_ACCENT} />
            </marker>
          </defs>
          <g transform={`translate(${transform.x} ${transform.y}) scale(${transform.k})`}>
            {layout.routes.map((route) => {
              if (!inView(route.source) && !inView(route.target)) return null;
              const onPath = selection
                ? route.source.id === selectedId || route.target.id === selectedId
                : false;
              const dimmed = selection ? !onPath : false;
              return (
                <path
                  key={`cross-${route.source.id}->${route.target.id}`}
                  className={`mindmap-edge is-cross${onPath ? " is-path" : ""}${
                    dimmed ? " is-dim" : ""
                  }`}
                  d={route.path}
                  fill="none"
                  stroke={route.accent}
                  strokeWidth={1.4}
                  strokeOpacity={0.85}
                  strokeDasharray="5 4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  markerEnd={`url(#${route.marker})`}
                >
                  <title>{`${route.source.label} → ${route.target.label}`}</title>
                </path>
              );
            })}

            {layout.edges.map((edge) => {
              if (!inView(edge.parent) && !inView(edge.child)) return null;
              const onPath = selection
                ? edge.parent.id === selectedId || edge.child.id === selectedId
                : false;
              const dimmed = selection ? !onPath : false;
              return (
                <path
                  key={`${edge.parent.id}->${edge.child.id}`}
                  className={`mindmap-edge${onPath ? " is-path" : ""}${dimmed ? " is-dim" : ""}`}
                  d={edge.path}
                  fill="none"
                  stroke={edge.accent}
                  strokeWidth={edge.isTrunk ? 2 : 1.8}
                  strokeOpacity={0.9}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  markerEnd={`url(#${edge.marker})`}
                >
                  <title>{`${edge.parent.label} → ${edge.child.label}`}</title>
                </path>
              );
            })}

            {layout.visible.filter(inView).map((node) => {
              const branch = mindmapBranchColor(node.branch);
              const hasChildren = node.children.length > 0;
              const isCollapsed = collapsed.has(node.id);
              const onPath = selection?.relatedNodes.has(node.id) ?? false;
              const isSelected = selection !== null && selectedId === node.id;
              const dimmed = selection !== null && !onPath;
              const badgeX = node.x + node.w / 2 + 12;
              const badgeY = node.y;
              return (
                <g
                  key={node.id}
                  className={`mindmap-node mindmap-depth-${Math.min(node.depth, 3)}${
                    hasChildren ? " is-toggle" : ""
                  }${isSelected ? " is-selected" : ""}${onPath ? " is-path" : ""}${
                    dimmed ? " is-dim" : ""
                  }`}
                  onClick={() => handleNodeClick(node)}
                  onDoubleClick={() => handleNodeDoubleClick(node)}
                >
                  <title>{node.label}</title>
                  {node.depth === 0 && (
                    <text
                      x={node.x}
                      y={node.y}
                      fontSize={ROOT_FONT}
                      fontWeight={700}
                      fill="#000000"
                      textAnchor="middle"
                      dominantBaseline="central"
                    >
                      {shortLabel(node.label)}
                    </text>
                  )}
                  {node.depth === 1 && (
                    <>
                      <rect
                        x={node.x - node.w / 2}
                        y={node.y - node.h / 2}
                        width={node.w}
                        height={node.h}
                        rx={node.h / 2}
                        fill={branch.accent}
                      />
                      <text
                        x={node.x}
                        y={node.y}
                        fontSize={L1_FONT}
                        fontWeight={600}
                        fill="#1a1a1a"
                        textAnchor="middle"
                        dominantBaseline="central"
                      >
                        {shortLabel(node.label)}
                      </text>
                    </>
                  )}
                  {node.depth === 2 && (
                    <>
                      <rect
                        x={node.x - node.w / 2}
                        y={node.y - node.h / 2}
                        width={node.w}
                        height={node.h}
                        rx={node.h / 2}
                        fill={branch.tint}
                      />
                      <text
                        x={node.x}
                        y={node.y}
                        fontSize={L2_FONT}
                        fontWeight={400}
                        fill="#2b2b2b"
                        textAnchor="middle"
                        dominantBaseline="central"
                      >
                        {shortLabel(node.label)}
                      </text>
                    </>
                  )}
                  {node.depth >= 3 && (
                    <text
                      x={node.x}
                      y={node.y}
                      fontSize={L3_FONT}
                      fontWeight={400}
                      fill="#333333"
                      textAnchor="middle"
                      dominantBaseline="central"
                    >
                      {shortLabel(node.label)}
                    </text>
                  )}
                  {hasChildren && isCollapsed && (
                    <g>
                      <circle
                        cx={badgeX}
                        cy={badgeY}
                        r={8.5}
                        fill="#ffffff"
                        stroke={branch.accent}
                        strokeWidth={1.4}
                      />
                      <text
                        x={badgeX}
                        y={badgeY}
                        fontSize={9}
                        fill={branch.accent}
                        textAnchor="middle"
                        dominantBaseline="central"
                      >
                        +{hiddenCount(node)}
                      </text>
                    </g>
                  )}
                </g>
              );
            })}
          </g>
        </svg>
      </div>
    </div>
  );
}
