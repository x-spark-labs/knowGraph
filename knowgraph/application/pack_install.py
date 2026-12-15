"""Application use case: install a knowledge pack into the local stores."""

from __future__ import annotations

from typing import Dict, List

from knowgraph.application.ports import CommandRepository, GraphStore
from knowgraph.domain.models import CommandSnapshot

SUPPORTED_SCHEMA_VERSION = 1


def install_knowledge_pack(
    meta: Dict,
    snapshots: List[CommandSnapshot],
    repository: CommandRepository,
    graph_store: GraphStore,
) -> Dict:
    schema_version = int(meta.get("schema_version", 0))
    if schema_version != SUPPORTED_SCHEMA_VERSION:
        raise ValueError(f"unsupported pack schema_version: {schema_version}")

    repository.rebuild_knowledge(snapshots, meta)
    graph_store.rebuild(snapshots)

    return {
        "pack_version": meta.get("pack_version", ""),
        "command_count": len(snapshots),
        "corpus_hash": meta.get("corpus_hash", ""),
        "engine": graph_store.engine_info().get("engine", ""),
    }
