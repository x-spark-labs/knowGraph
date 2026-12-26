export type SearchScope = "all" | "function" | "command";

export interface SearchHit {
  name: string;
  summary: string;
  summary_zh: string;
  score: number;
}

export interface GraphNode {
  id: string;
  label: string;
  kind: string;
  category: string;
  family: string;
}

export interface GraphEdge {
  source: string;
  target: string;
  kind: string;
  weight: number;
}

export interface GraphResult {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface Parameter {
  name: string;
  description: string;
  is_required: boolean;
  default: string | null;
}

export interface SourceFunction {
  name: string;
  line_number: number;
  file_path: string;
  body: string;
  callees: string[];
  purpose: string;
  purpose_zh: string;
}

export interface SourceAnalysis {
  command_name: string;
  file_path: string;
  description: string;
  primary_functions: SourceFunction[];
  secondary_functions: SourceFunction[];
  call_chain: Record<string, string[]>;
}

export interface SourceInputFile {
  path: string;
  content: string;
}

export type ExportFormat = "markdown" | "txt" | "docx" | "json";

export interface SourceExportPayload {
  format: ExportFormat;
  lang: "zh" | "en";
  filename?: string;
  analysis?: SourceAnalysis;
  command?: string;
}

export interface ExampleDetail {
  template: string;
  template_zh: string;
  description: string;
  description_zh: string;
  command: string;
}

export interface Snapshot {
  name: string;
  aliases: string[];
  summary: string;
  description: string;
  description_zh: string;
  usage: string;
  parameters: Parameter[];
  examples: string[];
  example_details?: ExampleDetail[];
  category: string;
  family: string;
  source_url: string;
  license: string;
  relations: Record<string, string[]>;
  source_analysis: SourceAnalysis | null;
}

export interface Meta {
  name: string;
  version: string;
  pack: Record<string, string>;
  graph: Record<string, string>;
  token_required: boolean;
}

export interface LocalizedText {
  zh: string;
  en: string;
}

export interface CheatsheetItem {
  command: string;
  note: LocalizedText;
}

export interface Cheatsheet {
  slug: string;
  title: LocalizedText;
  hint: LocalizedText;
  items: CheatsheetItem[];
}

const TOKEN_KEY = "knowgraph.token";

export function getToken(): string {
  const injected = (window as unknown as { __KNOWGRAPH_TOKEN__?: string }).__KNOWGRAPH_TOKEN__;
  return injected || localStorage.getItem(TOKEN_KEY) || "";
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      "X-KnowGraph-Token": getToken(),
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const message = payload?.error?.message ?? response.statusText;
    throw new Error(`${response.status}: ${message}`);
  }
  return (await response.json()) as T;
}

export const api = {
  meta: () => request<Meta>("/api/meta"),
  search: (query: string, limit = 10, scope: SearchScope = "all") =>
    request<{ hits: SearchHit[] }>(
      `/api/search?q=${encodeURIComponent(query)}&limit=${limit}&scope=${scope}`,
    ),
  suggest: (prefix: string) =>
    request<{ suggestions: string[] }>(`/api/suggest?prefix=${encodeURIComponent(prefix)}`),
  command: (name: string) => request<Snapshot>(`/api/commands/${encodeURIComponent(name)}`),
  neighborhood: (name: string, depth = 1, edgeTypes?: string[]) => {
    const suffix = edgeTypes && edgeTypes.length > 0 ? `&edge_types=${edgeTypes.join(",")}` : "";
    return request<GraphResult>(
      `/api/graph/neighborhood/${encodeURIComponent(name)}?depth=${depth}${suffix}`,
    );
  },
  path: (source: string, target: string, maxDepth = 4) =>
    request<{ found: boolean; path: string[]; edges: GraphEdge[] }>(
      `/api/graph/path?source=${encodeURIComponent(source)}&target=${encodeURIComponent(target)}&max_depth=${maxDepth}`,
    ),
  pipelines: (name: string) =>
    request<{ pipelines: { commands: string[]; edges: GraphEdge[] }[] }>(
      `/api/graph/pipelines/${encodeURIComponent(name)}`,
    ),
  alternatives: (name: string) =>
    request<{ alternatives: { name: string; reason: string }[] }>(
      `/api/graph/alternatives/${encodeURIComponent(name)}`,
    ),
  clusters: (by = "category") =>
    request<{ clusters: { key: string; kind: string; members: string[] }[] }>(
      `/api/graph/clusters?by=${by}`,
    ),
  cheatsheets: () => request<{ cheatsheets: Cheatsheet[] }>("/api/cheatsheets"),
  refresh: (name: string) =>
    request<Snapshot>(`/api/refresh/${encodeURIComponent(name)}`, { method: "POST" }),
  sourceCommands: () => request<{ commands: string[] }>("/api/source/commands"),
  analyzeSources: (files: SourceInputFile[]) =>
    request<SourceAnalysis>("/api/import/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ files }),
    }),
  exportAnalysis: (payload: SourceExportPayload) => download("/api/export", payload),
};

async function download(
  path: string,
  body: unknown,
): Promise<{ blob: Blob; filename: string }> {
  const response = await fetch(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-KnowGraph-Token": getToken(),
    },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const message = payload?.error?.message ?? response.statusText;
    throw new Error(`${response.status}: ${message}`);
  }
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const encoded = /filename\*=UTF-8''([^;\s]+)/i.exec(disposition);
  let filename = "export";
  if (encoded) {
    try {
      filename = decodeURIComponent(encoded[1]);
    } catch {
      filename = encoded[1];
    }
  } else {
    const match = /filename="?([^";]+)"?/i.exec(disposition);
    filename = match?.[1] ?? "export";
  }
  return { blob: await response.blob(), filename };
}
