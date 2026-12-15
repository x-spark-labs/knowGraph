"""Read a source deep pack (source_analysis.jsonl + meta.json)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Tuple

from knowgraph.domain.models import SourceCommandAnalysis

SUPPORTED_SCHEMA_VERSION = 1


def read_deep_pack(pack_dir: str) -> Tuple[dict, Dict[str, SourceCommandAnalysis]]:
    path = Path(pack_dir)
    meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
    if meta.get("format") != "deep-source-analysis":
        raise ValueError("not a deep source analysis pack")
    if int(meta.get("schema_version", 0)) != SUPPORTED_SCHEMA_VERSION:
        raise ValueError(f"unsupported deep pack schema_version: {meta.get('schema_version')}")

    lines = (path / "source_analysis.jsonl").read_text(encoding="utf-8").splitlines()
    entries: Dict[str, SourceCommandAnalysis] = {}
    for line in lines:
        if not line.strip():
            continue
        analysis = SourceCommandAnalysis.model_validate_json(line)
        entries[analysis.command_name] = analysis
    expected = meta.get("command_count")
    if expected is not None and int(expected) != len(entries):
        raise ValueError(f"deep pack command_count mismatch: {expected} vs {len(entries)}")
    return meta, entries
