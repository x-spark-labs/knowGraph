export interface ColorPair {
  accent: string;
  tint: string;
}

const LIGHT_ROW = ["#FFE066", "#FFB3B3", "#AEE8B2", "#6BE6D3", "#B5E6FF", "#70C8FF", "#7F8FE0"];

export interface MindmapBranchColor {
  accent: string;
  tint: string;
}

/** Branch palette for the mind-map style call graph, in call order. */
export const MINDMAP_BRANCH_COLORS: MindmapBranchColor[] = [
  { accent: "#FF6B6B", tint: "#FDE8E8" },
  { accent: "#FFA366", tint: "#FDF0E6" },
  { accent: "#7CC69B", tint: "#EAF6EF" },
  { accent: "#68D8C8", tint: "#E6F9F6" },
  { accent: "#70C8FF", tint: "#E8F5FF" },
  { accent: "#CB7EF0", tint: "#F6EAFD" },
];

export function mindmapBranchColor(index: number): MindmapBranchColor {
  const size = MINDMAP_BRANCH_COLORS.length;
  return MINDMAP_BRANCH_COLORS[((index % size) + size) % size];
}

const ACCENT_POOL = [
  "#FFD24C",
  "#FF6B6B",
  "#5CE667",
  "#4FBFB5",
  "#5EC4E8",
  "#3EA4FF",
  "#3D5EC9",
  "#FFAC36",
  "#FA4B2D",
  "#48BA38",
  "#308E8C",
  "#3D8FB9",
  "#306DB8",
  "#2C419E",
];

const CATEGORY_COLORS: Record<string, ColorPair> = {
  "Text Processing": { accent: "#3EA4FF", tint: "#B5E6FF" },
  "File Management": { accent: "#48BA38", tint: "#AEE8B2" },
  "Viewing & Encoding": { accent: "#4FBFB5", tint: "#6BE6D3" },
  "Users & Sessions": { accent: "#FF6B6B", tint: "#FFB3B3" },
  "Environment & Shell": { accent: "#FFD24C", tint: "#FFE066" },
  "Archiving & Compression": { accent: "#FFAC36", tint: "#FFE066" },
  "System Information": { accent: "#7F8FE0", tint: "#B5E6FF" },
  "Processes & Jobs": { accent: "#FA4B2D", tint: "#FFB3B3" },
  "Disk & Storage": { accent: "#3D8FB9", tint: "#6BE6D3" },
  "Date & Time": { accent: "#3D5EC9", tint: "#7F8FE0" },
  Uncategorized: { accent: "#98A0AE", tint: "#E2E3E5" },
};

export const CATEGORY_ACCENTS: Record<string, string> = Object.fromEntries(
  Object.entries(CATEGORY_COLORS).map(([name, pair]) => [name, pair.accent]),
);

export const RELATION_COLORS: Record<string, string> = {
  similar: "#3EA4FF",
  complementary: "#FFAC36",
  alternative: "#5CE667",
  predefined: "#7F8FE0",
};

const SHEET_COLORS: Record<string, string> = {
  logs: "#FF6B6B",
  rename: "#FFD24C",
  archives: "#FFAC36",
  stats: "#3EA4FF",
  permissions: "#FA4B2D",
  processes: "#4FBFB5",
  network: "#7F8FE0",
  disk: "#48BA38",
};

function hashIndex(value: string, size: number): number {
  let hash = 0;
  for (const char of value) {
    hash = (hash * 31 + char.charCodeAt(0)) % 100000;
  }
  return hash % size;
}

export function categoryColor(name: string): ColorPair {
  const known = CATEGORY_COLORS[name];
  if (known) {
    return known;
  }
  const index = hashIndex(name || "unknown", ACCENT_POOL.length);
  return { accent: ACCENT_POOL[index], tint: LIGHT_ROW[index % LIGHT_ROW.length] };
}

export function categoryAccent(name: string): string {
  return categoryColor(name).accent;
}

export function sheetAccent(slug: string): string {
  return SHEET_COLORS[slug] ?? ACCENT_POOL[hashIndex(slug, ACCENT_POOL.length)];
}
