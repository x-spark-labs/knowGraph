"""Read a knowledge pack directory (meta.json + snapshots.jsonl)."""

from __future__ import annotations

import json
from pathlib import Path

from knowgraph.domain.models import CommandSnapshot


def read_pack(pack_dir: str) -> tuple[dict, list[CommandSnapshot]]:
    path = Path(pack_dir)
    meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
    lines = (path / "snapshots.jsonl").read_text(encoding="utf-8").splitlines()
    snapshots = [CommandSnapshot.model_validate_json(line) for line in lines if line.strip()]
    expected = meta.get("command_count")
    if expected is not None and int(expected) != len(snapshots):
        raise ValueError(
            f"pack command_count mismatch: meta says {expected}, file has {len(snapshots)}"
        )
    return meta, snapshots
