import type { CallGraphNode } from "./CallGraph";
import { useI18n } from "../i18n";

function fileLabel(path: string): string {
  const parts = path.split("/");
  return parts[parts.length - 1] || path;
}

interface Props {
  node: CallGraphNode | null;
  path: string[];
  onClear: () => void;
  onLocate?: () => void;
}

export default function SelectedFunctionBar({ node, path, onClear, onLocate }: Props) {
  const { t, lang } = useI18n();
  if (!node) {
    return null;
  }
  const purpose = lang === "zh" && node.purpose_zh ? node.purpose_zh : node.purpose;
  return (
    <div>
      {path.length > 0 && (
        <div className="path-banner">
          <div>
            {t("io.pathLabel")}: <span className="path-chain">{path.join(" → ")}</span>
          </div>
          <button type="button" className="btn" onClick={onClear}>
            {t("io.clearSelection")}
          </button>
        </div>
      )}
      <div className="selected-detail">
        <div>
          <strong>{node.name}()</strong>
          <span className="muted mono" style={{ marginLeft: 8 }}>
            {fileLabel(node.file_path)}:{node.line_number}
          </span>
          <div className="muted" style={{ marginTop: 4, fontSize: 12.5 }}>
            {purpose}
          </div>
        </div>
        {onLocate && (
          <button type="button" className="btn" onClick={onLocate}>
            {t("io.locate")}
          </button>
        )}
      </div>
    </div>
  );
}
