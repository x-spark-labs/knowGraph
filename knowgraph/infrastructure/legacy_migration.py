"""One-time migration: legacy graph-document SQLite -> knowledge.db + graph.db."""

from __future__ import annotations

from typing import Dict, Optional

from knowgraph.application.ports import GraphStore
from knowgraph.domain.models import CommandSnapshot
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository
from knowgraph.infrastructure.sqlite_graph_store import SQLiteGraphStore
from knowgraph.infrastructure.sqlite_repository import SQLiteRepository


def rebuild_from_legacy(
    legacy_db_path: str,
    knowledge_db_path: str,
    graph_db_path: Optional[str] = None,
    graph_store: Optional[GraphStore] = None,
) -> Dict[str, object]:
    legacy = SQLiteRepository(legacy_db_path)
    documents = legacy.load_all_graph_documents()
    snapshots = [
        CommandSnapshot.from_command(
            document.command,
            relations=document.relations,
            source_analysis=document.source_analysis,
        )
        for document in documents
    ]
    SQLiteSnapshotRepository.build_knowledge_db(
        knowledge_db_path,
        snapshots,
        pack_version="legacy",
        corpus_hash="",
    )
    if graph_store is not None:
        graph_store.rebuild(snapshots)
    elif graph_db_path:
        SQLiteGraphStore(graph_db_path).rebuild(snapshots)
    return {
        "commands": len(snapshots),
        "knowledge_db": str(knowledge_db_path),
        "graph_db": str(graph_db_path) if graph_db_path else None,
    }
