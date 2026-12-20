"""Read a knowledge pack directory (meta.json, snapshots.jsonl, cheatsheets.json)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

from knowgraph.domain.models import CommandSnapshot


@dataclass
class KnowledgePack:
    meta: Dict
    snapshots: List[CommandSnapshot]
    cheatsheets: List[Dict] = field(default_factory=list)


def read_pack(pack_dir: str) -> KnowledgePack:
    path = Path(pack_dir)
    meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
    lines = (path / "snapshots.jsonl").read_text(encoding="utf-8").splitlines()
    snapshots = [CommandSnapshot.model_validate_json(line) for line in lines if line.strip()]
    expected = meta.get("command_count")
    if expected is not None and int(expected) != len(snapshots):
        raise ValueError(
            f"pack command_count mismatch: meta says {expected}, file has {len(snapshots)}"
        )

    cheatsheets_path = path / "cheatsheets.json"
    cheatsheets = (
        json.loads(cheatsheets_path.read_text(encoding="utf-8"))
        if cheatsheets_path.exists()
        else []
    )
    expected_sheets = meta.get("cheatsheet_count")
    if expected_sheets is not None and int(expected_sheets) != len(cheatsheets):
        raise ValueError(
            f"pack cheatsheet_count mismatch: meta says {expected_sheets}, file has {len(cheatsheets)}"
        )
    return KnowledgePack(meta=meta, snapshots=snapshots, cheatsheets=cheatsheets)
