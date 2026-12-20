"""Application use case: install a knowledge pack into the local stores."""

from __future__ import annotations

from typing import Dict, List, Optional

from knowgraph.application.ports import CommandRepository, GraphStore
from knowgraph.domain.models import CommandSnapshot

SUPPORTED_SCHEMA_VERSION = 1


def install_knowledge_pack(
    meta: Dict,
    snapshots: List[CommandSnapshot],
    repository: CommandRepository,
    graph_store: GraphStore,
    cheatsheets: Optional[List[Dict]] = None,
) -> Dict:
    schema_version = int(meta.get("schema_version", 0))
    if schema_version != SUPPORTED_SCHEMA_VERSION:
        raise ValueError(f"unsupported pack schema_version: {schema_version}")

    existing = {snapshot.name: snapshot for snapshot in repository.load_all_snapshots()}
    for snapshot in snapshots:
        if snapshot.source_analysis is None:
            previous = existing.get(snapshot.name)
            if previous is not None and previous.source_analysis is not None:
                snapshot.source_analysis = previous.source_analysis

    repository.rebuild_knowledge(snapshots, meta, cheatsheets)
    graph_store.rebuild(snapshots)

    return {
        "pack_version": meta.get("pack_version", ""),
        "command_count": len(snapshots),
        "cheatsheet_count": len(cheatsheets or []),
        "corpus_hash": meta.get("corpus_hash", ""),
        "engine": graph_store.engine_info().get("engine", ""),
    }
