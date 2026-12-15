"""Select the embedded GraphStore implementation.

Engine choice order: explicit argument, KNOWGRAPH_GRAPH_ENGINE env var,
then "auto" which prefers Kuzu when it is importable and falls back to the
portable SQLite CTE store.
"""

from __future__ import annotations

import importlib.util
import os
from typing import Optional

from knowgraph.application.ports import GraphStore
from knowgraph.infrastructure.sqlite_graph_store import SQLiteGraphStore


def _kuzu_available() -> bool:
    return importlib.util.find_spec("kuzu") is not None


def create_graph_store(db_path: str, engine: Optional[str] = None) -> GraphStore:
    choice = (engine or os.getenv("KNOWGRAPH_GRAPH_ENGINE") or "auto").strip().lower()
    if choice not in {"auto", "sqlite", "kuzu"}:
        raise ValueError(f"unsupported graph engine: {choice}")

    if choice == "auto":
        choice = "kuzu" if _kuzu_available() else "sqlite"

    if choice == "kuzu":
        if not _kuzu_available():
            return SQLiteGraphStore(db_path)
        from knowgraph.infrastructure.kuzu_graph_store import KuzuGraphStore

        return KuzuGraphStore(db_path)

    return SQLiteGraphStore(db_path)
