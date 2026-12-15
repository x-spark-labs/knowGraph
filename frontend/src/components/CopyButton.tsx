import { useState } from "react";
import { useI18n } from "../i18n";

export default function CopyButton({ value }: { value: string }) {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1200);
    } catch {
      setCopied(false);
    }
  }

  return <button onClick={copy}>{copied ? t("common.copied") : t("common.copy")}</button>;
}
