import type { SourceAnalysis, SourceFunction } from "./api";
import type { CallGraphEdge, CallGraphNode } from "./components/CallGraph";

export interface CallGraphData {
  nodes: CallGraphNode[];
  edges: CallGraphEdge[];
  rootId: string;
  parents: Record<string, string | null>;
  labels: Record<string, string>;
}

/** Labels along the tree path from the entry node down to `name`. */
export function callGraphPath(data: CallGraphData, name: string): string[] {
  const labels: string[] = [];
  const seen = new Set<string>();
  let current: string | null | undefined = name;
  while (current && !seen.has(current)) {
    seen.add(current);
    labels.unshift(data.labels[current] ?? current);
    current = data.parents[current] ?? null;
  }
  return labels;
}

export function buildCallGraph(analysis: SourceAnalysis): CallGraphData | null {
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

  const labels: Record<string, string> = {};
  for (const node of nodes) labels[node.name] = node.name;
  let roots = nodes
    .filter((node) => node.depth === 0)
    .map((node) => node.name)
    .sort((a, b) => a.localeCompare(b));
  if (roots.length === 0) {
    roots = nodes.map((node) => node.name).sort((a, b) => a.localeCompare(b));
  }
  const parents: Record<string, string | null> = {};
  let rootId: string;
  if (roots.length === 1) {
    rootId = roots[0];
    parents[rootId] = null;
  } else {
    rootId = "__center__";
    labels[rootId] = analysis.command_name || roots[0];
    parents[rootId] = null;
    for (const root of roots) parents[root] = rootId;
  }
  const visited = new Set(roots);
  const treeQueue = [...roots];
  while (treeQueue.length > 0) {
    const current = treeQueue.shift() as string;
    for (const target of (adjacency.get(current) ?? [])
      .slice()
      .sort((a, b) => a.localeCompare(b))) {
      if (visited.has(target)) continue;
      visited.add(target);
      parents[target] = current;
      treeQueue.push(target);
    }
  }
  for (const node of nodes) {
    if (!(node.name in parents)) parents[node.name] = rootId;
  }

  return {
    nodes,
    edges: edges.map(([source, target]) => ({ source, target })),
    rootId,
    parents,
    labels,
  };
}

/** Selected node plus the functions that call it and the functions it calls. */
export function callGraphNeighbors(data: CallGraphData, name: string): string[] {
  const names = new Set<string>([name]);
  for (const edge of data.edges) {
    if (edge.source === name) names.add(edge.target);
    else if (edge.target === name) names.add(edge.source);
  }
  return Array.from(names);
}
