"""Application use case: merge a source deep pack into installed snapshots."""

from __future__ import annotations

from typing import Dict, List

from knowgraph.application.ports import CommandRepository
from knowgraph.domain.models import SourceCommandAnalysis


def install_deep_pack(
    entries: Dict[str, SourceCommandAnalysis], repository: CommandRepository
) -> Dict:
    snapshots = repository.load_all_snapshots()
    known = {snapshot.name for snapshot in snapshots}
    merged = 0
    for snapshot in snapshots:
        analysis = entries.get(snapshot.name)
        if analysis is None:
            continue
        snapshot.source_analysis = analysis
        merged += 1
    repository.rebuild_knowledge(
        snapshots, repository.load_meta(), repository.list_cheatsheets()
    )
    skipped: List[str] = sorted(set(entries) - known)
    return {"commands_merged": merged, "skipped": skipped}
