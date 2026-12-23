import type { ReactNode } from "react";

const ICONS: Record<string, ReactNode> = {
  "Text Processing": (
    <>
      <path d="M7 3h7l4 4v14H7z" />
      <path d="M14 3v4h4" />
      <path d="M9.5 12h5M9.5 15.5h5M9.5 8.5h2" />
    </>
  ),
  "File Management": (
    <>
      <path d="M3.5 7.5h6l2 2h9v9.5A1.5 1.5 0 0 1 19 20.5H5A1.5 1.5 0 0 1 3.5 19z" />
      <path d="M3.5 7.5V6A1.5 1.5 0 0 1 5 4.5h4.5l2 2H19A1.5 1.5 0 0 1 20.5 8v1.5" />
    </>
  ),
  "Viewing & Encoding": (
    <>
      <path d="M8.5 7.5L4 12l4.5 4.5M15.5 7.5L20 12l-4.5 4.5M13.5 5l-3 14" />
    </>
  ),
  "Users & Sessions": (
    <>
      <circle cx="9" cy="8" r="3" />
      <path d="M3.5 19c.6-3 2.6-4.5 5.5-4.5s4.9 1.5 5.5 4.5" />
      <circle cx="17" cy="9.5" r="2.2" />
      <path d="M16 14.5c2.2.2 3.7 1.4 4.3 3.7" />
    </>
  ),
  "Environment & Shell": (
    <>
      <rect x="3.5" y="4.5" width="17" height="15" rx="2" />
      <path d="M7.5 9l3 3-3 3M12.5 15h4" />
    </>
  ),
  "Archiving & Compression": (
    <>
      <rect x="4" y="5" width="16" height="4.5" rx="1" />
      <path d="M5.5 9.5v8A1.5 1.5 0 0 0 7 19h10a1.5 1.5 0 0 0 1.5-1.5v-8" />
      <path d="M9.5 13.5h5" />
    </>
  ),
  "System Information": (
    <>
      <rect x="3.5" y="4.5" width="17" height="11.5" rx="2" />
      <path d="M8.5 19.5h7M12 16v3.5" />
    </>
  ),
  "Processes & Jobs": (
    <>
      <rect x="4" y="4.5" width="16" height="15" rx="2" />
      <path d="M12 8.5v7M8.5 12h7" />
    </>
  ),
  "Disk & Storage": (
    <>
      <ellipse cx="12" cy="6.5" rx="6.5" ry="2.5" />
      <path d="M5.5 6.5v5c0 1.4 2.9 2.5 6.5 2.5s6.5-1.1 6.5-2.5v-5" />
      <path d="M5.5 11.5v5c0 1.4 2.9 2.5 6.5 2.5s6.5-1.1 6.5-2.5v-5" />
    </>
  ),
  "Date & Time": (
    <>
      <circle cx="12" cy="12" r="8" />
      <path d="M12 7.5V12l3 2" />
    </>
  ),
  Uncategorized: (
    <>
      <rect x="4.5" y="4.5" width="15" height="15" rx="4" />
      <path d="M9 12h6" />
    </>
  ),
};

export default function CategoryIcon({
  category,
  size = 20,
}: {
  category: string;
  size?: number;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      aria-hidden="true"
      className="cat-icon-svg"
    >
      {ICONS[category] ?? ICONS.Uncategorized}
    </svg>
  );
}
