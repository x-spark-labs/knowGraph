import { useMemo, useState } from "react";
import type { CallGraphNode } from "./CallGraph";
import { useI18n } from "../i18n";

function fileLabel(path: string): string {
  const parts = path.split("/");
  return parts[parts.length - 1] || path;
}

interface Props {
  nodes: CallGraphNode[];
  selectedName?: string | null;
  pathNames?: string[];
  onSelect?: (name: string) => void;
  filterable?: boolean;
}

export default function FunctionNotes({
  nodes,
  selectedName = null,
  pathNames = [],
  onSelect,
  filterable = false,
}: Props) {
  const { t, lang } = useI18n();
  const [filter, setFilter] = useState("");
  const [expanded, setExpanded] = useState(false);

  const visible = useMemo(() => {
    const query = filter.trim().toLowerCase();
    if (!query) return nodes;
    return nodes.filter(
      (node) =>
        node.name.toLowerCase().includes(query) ||
        (node.purpose ?? "").toLowerCase().includes(query) ||
        (node.purpose_zh ?? "").toLowerCase().includes(query),
    );
  }, [nodes, filter]);

  return (
    <div className="function-notes-wrap">
      {filterable && (
        <div className="fn-toolbar">
          <input
            type="search"
            value={filter}
            placeholder={t("detail.fnFilter")}
            onChange={(event) => setFilter(event.target.value)}
          />
          <span className="muted">{`${visible.length} / ${nodes.length}`}</span>
          {nodes.length > 6 && (
            <button
              type="button"
              className="btn fn-toggle"
              onClick={() => setExpanded((value) => !value)}
            >
              {expanded ? t("detail.fnCollapse") : t("detail.fnShowAll")}
            </button>
          )}
        </div>
      )}
      <div className={`function-notes${expanded ? " is-expanded" : ""}`}>
        {visible.map((sourceFunction) => {
          const purpose =
            lang === "zh" && sourceFunction.purpose_zh
              ? sourceFunction.purpose_zh
              : sourceFunction.purpose;
          const isActive = selectedName === sourceFunction.name;
          const isOnPath =
            !isActive && pathNames.includes(sourceFunction.name);
          const className = `function-note fn-card${isActive ? " is-active" : ""}${
            isOnPath ? " is-on-path" : ""
          }${onSelect ? " is-clickable" : ""}`;
          return (
            <div
              className={className}
              key={sourceFunction.name}
              onClick={onSelect ? () => onSelect(sourceFunction.name) : undefined}
            >
              <div className="fn-card-main">
                <div className="fn-card-title">
                  <span className="fn">{sourceFunction.name}()</span>
                  <span className="loc muted">
                    {fileLabel(sourceFunction.file_path)}:{sourceFunction.line_number}
                  </span>
                </div>
                <p className="fd muted">{purpose}</p>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
