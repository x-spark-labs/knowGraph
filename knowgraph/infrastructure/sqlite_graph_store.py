"""SQLite recursive-CTE GraphStore: the portable fallback for all platforms."""

from __future__ import annotations

import os
import sqlite3
from collections import defaultdict, deque
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from knowgraph.application.ports import (
    Alternative,
    Cluster,
    GraphEdge,
    GraphNode,
    GraphResult,
    PathResult,
    Pipeline,
)
from knowgraph.domain.models import CommandSnapshot
from knowgraph.domain.relations import RELATION_TYPES, SYMMETRIC_EDGE_TYPES

GRAPH_SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    kind TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    family TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS edges (
    src TEXT NOT NULL,
    dst TEXT NOT NULL,
    kind TEXT NOT NULL,
    weight REAL NOT NULL DEFAULT 1.0,
    PRIMARY KEY(src, dst, kind)
);
CREATE INDEX IF NOT EXISTS edges_src ON edges(src);
CREATE INDEX IF NOT EXISTS edges_dst ON edges(dst);
"""


def _build_rows(snapshots: List[CommandSnapshot]) -> Tuple[List[tuple], List[tuple]]:
    nodes: Dict[str, tuple] = {}
    edges: Set[tuple] = set()

    for snapshot in snapshots:
        nodes[snapshot.name] = (
            snapshot.name,
            snapshot.name,
            "command",
            snapshot.category,
            snapshot.family,
        )
        if snapshot.category:
            category_id = f"category:{snapshot.category}"
            nodes.setdefault(
                category_id, (category_id, snapshot.category, "category", snapshot.category, "")
            )
            edges.add((snapshot.name, category_id, "belongs_to", 1.0))
        if snapshot.family:
            family_id = f"family:{snapshot.family}"
            nodes.setdefault(family_id, (family_id, snapshot.family, "family", "", snapshot.family))
            edges.add((snapshot.name, family_id, "implemented_in", 1.0))

        for relation_type, targets in snapshot.relations.items():
            if relation_type not in RELATION_TYPES:
                continue
            for target in targets:
                if not target or target == snapshot.name:
                    continue
                edges.add((snapshot.name, target, relation_type, 1.0))
                if relation_type in SYMMETRIC_EDGE_TYPES:
                    edges.add((target, snapshot.name, relation_type, 1.0))

    referenced = {
        endpoint
        for src, dst, kind, _weight in edges
        if kind in RELATION_TYPES
        for endpoint in (src, dst)
    }
    for name in referenced:
        nodes.setdefault(name, (name, name, "command", "", ""))

    return list(nodes.values()), list(edges)


class SQLiteGraphStore:
    """GraphStore implementation backed by SQLite tables and recursive CTEs."""

    def __init__(self, db_path: str):
        self.db_path = Path(db_path)

    # -- GraphStore protocol -------------------------------------------------

    def rebuild(self, snapshots: List[CommandSnapshot]) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.db_path.with_suffix(self.db_path.suffix + ".tmp")
        for candidate in (temporary, Path(str(temporary) + "-wal"), Path(str(temporary) + "-shm")):
            if candidate.exists():
                candidate.unlink()

        nodes, edges = _build_rows(snapshots)
        connection = sqlite3.connect(temporary)
        try:
            connection.executescript(_SCHEMA)
            connection.executemany(
                "INSERT OR REPLACE INTO nodes(id, label, kind, category, family) VALUES(?, ?, ?, ?, ?)",
                nodes,
            )
            connection.executemany(
                "INSERT OR IGNORE INTO edges(src, dst, kind, weight) VALUES(?, ?, ?, ?)", edges
            )
            connection.execute(f"PRAGMA user_version = {GRAPH_SCHEMA_VERSION}")
            connection.commit()
        finally:
            connection.close()
        os.replace(temporary, self.db_path)

    def neighborhood(
        self, name: str, depth: int = 1, edge_types: Optional[List[str]] = None
    ) -> GraphResult:
        connection = self._connect_readonly()
        if connection is None:
            return GraphResult()
        try:
            depth = max(1, min(int(depth), 3))
            params: List[object] = [name, depth]
            kind_filter = ""
            if edge_types:
                placeholders = ",".join("?" for _ in edge_types)
                kind_filter = f" AND e.kind IN ({placeholders})"
                params.extend(edge_types)
            rows = connection.execute(
                f"""
                WITH RECURSIVE walk(id, depth) AS (
                    SELECT ?, 0
                    UNION
                    SELECT CASE WHEN e.src = walk.id THEN e.dst ELSE e.src END, walk.depth + 1
                    FROM walk
                    JOIN edges e ON e.src = walk.id OR e.dst = walk.id
                    WHERE walk.depth < ?{kind_filter}
                )
                SELECT DISTINCT id FROM walk WHERE depth > 0 LIMIT 50
                """,
                params,
            ).fetchall()
            ids = [row["id"] for row in rows]
            if not ids:
                exists = connection.execute(
                    "SELECT 1 FROM nodes WHERE id = ?", (name,)
                ).fetchone()
                if exists is None:
                    return GraphResult()
                ids = []
            node_ids = sorted(set(ids) | {name})
            return self._collect_subgraph(connection, node_ids, edge_types)
        finally:
            connection.close()

    def shortest_path(self, source: str, target: str, max_depth: int = 4) -> PathResult:
        connection = self._connect_readonly()
        if connection is None:
            return PathResult(found=False)
        try:
            adjacency: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
            rows = connection.execute(
                """
                SELECT e.src, e.dst, e.kind
                FROM edges e
                JOIN nodes a ON a.id = e.src
                JOIN nodes b ON b.id = e.dst
                WHERE a.kind = 'command' AND b.kind = 'command'
                """
            ).fetchall()
            for row in rows:
                adjacency[row["src"]].append((row["dst"], row["kind"]))
                adjacency[row["dst"]].append((row["src"], row["kind"]))
        finally:
            connection.close()

        if source == target:
            return PathResult(found=True, path=[source], edges=[])

        queue: deque = deque([(source, [source], [])])
        visited = {source}
        while queue:
            node, path, path_edges = queue.popleft()
            if len(path_edges) >= max_depth:
                continue
            for neighbor, kind in adjacency.get(node, []):
                if neighbor in visited:
                    continue
                new_path = path + [neighbor]
                new_edges = path_edges + [GraphEdge(source=node, target=neighbor, kind=kind)]
                if neighbor == target:
                    return PathResult(found=True, path=new_path, edges=new_edges)
                visited.add(neighbor)
                queue.append((neighbor, new_path, new_edges))
        return PathResult(found=False)

    def pipelines(self, name: str, limit: int = 5) -> List[Pipeline]:
        connection = self._connect_readonly()
        if connection is None:
            return []
        try:
            adjacency: Dict[str, List[str]] = defaultdict(list)
            rows = connection.execute(
                "SELECT src, dst FROM edges WHERE kind = 'complementary'"
            ).fetchall()
            for row in rows:
                adjacency[row["src"]].append(row["dst"])
        finally:
            connection.close()

        paths: List[List[str]] = []

        def walk(node: str, path: List[str], depth: int) -> None:
            if depth > 0:
                paths.append(list(path))
            if depth >= 3:
                return
            for neighbor in adjacency.get(node, []):
                if neighbor in path:
                    continue
                walk(neighbor, path + [neighbor], depth + 1)

        walk(name, [name], 0)
        paths.sort(key=lambda item: (-len(item), item))
        results = []
        for path in paths[:limit]:
            edges = [
                GraphEdge(source=path[index], target=path[index + 1], kind="complementary")
                for index in range(len(path) - 1)
            ]
            results.append(Pipeline(commands=path, edges=edges))
        return results

    def alternatives(self, name: str) -> List[Alternative]:
        connection = self._connect_readonly()
        if connection is None:
            return []
        try:
            rows = connection.execute(
                """
                SELECT e.src, e.dst
                FROM edges e
                JOIN nodes a ON a.id = e.src
                JOIN nodes b ON b.id = e.dst
                WHERE e.kind = 'alternative'
                  AND a.kind = 'command' AND b.kind = 'command'
                  AND (e.src = ? OR e.dst = ?)
                """,
                (name, name),
            ).fetchall()
        finally:
            connection.close()
        names = sorted({row["dst"] if row["src"] == name else row["src"] for row in rows})
        return [Alternative(name=other) for other in names if other != name]

    def clusters(self, by: str = "category") -> List[Cluster]:
        column = "family" if by == "family" else "category"
        connection = self._connect_readonly()
        if connection is None:
            return []
        try:
            rows = connection.execute(
                f"SELECT {column} AS key, id AS name FROM nodes WHERE kind = 'command'"
            ).fetchall()
        finally:
            connection.close()
        groups: Dict[str, List[str]] = defaultdict(list)
        for row in rows:
            groups[row["key"] or "Uncategorized"].append(row["name"])
        clusters = [
            Cluster(key=key, kind=by, members=sorted(members))
            for key, members in groups.items()
        ]
        clusters.sort(key=lambda cluster: (-len(cluster.members), cluster.key))
        return clusters

    def engine_info(self) -> Dict[str, str]:
        info = {"engine": "sqlite-cte", "sqlite_version": sqlite3.sqlite_version}
        connection = self._connect_readonly()
        if connection is None:
            return info
        try:
            info["nodes"] = str(
                connection.execute("SELECT count(*) FROM nodes").fetchone()[0]
            )
            info["edges"] = str(
                connection.execute("SELECT count(*) FROM edges").fetchone()[0]
            )
        finally:
            connection.close()
        return info

    # -- helpers -------------------------------------------------------------

    def _connect_readonly(self) -> Optional[sqlite3.Connection]:
        if not self.db_path.exists():
            return None
        uri = f"file:{self.db_path.resolve().as_posix()}?mode=ro"
        connection = sqlite3.connect(uri, uri=True)
        connection.execute("PRAGMA query_only = ON")
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _collect_subgraph(
        connection: sqlite3.Connection, node_ids: List[str], edge_types: Optional[List[str]]
    ) -> GraphResult:
        placeholders = ",".join("?" for _ in node_ids)
        node_rows = connection.execute(
            f"SELECT id, label, kind, category, family FROM nodes WHERE id IN ({placeholders})",
            node_ids,
        ).fetchall()
        params: List[object] = list(node_ids) + list(node_ids)
        kind_filter = ""
        if edge_types:
            kind_placeholders = ",".join("?" for _ in edge_types)
            kind_filter = f" AND kind IN ({kind_placeholders})"
            params.extend(edge_types)
        edge_rows = connection.execute(
            f"""
            SELECT src, dst, kind, weight FROM edges
            WHERE src IN ({placeholders}) AND dst IN ({placeholders}){kind_filter}
            """,
            params,
        ).fetchall()
        nodes = [
            GraphNode(
                id=row["id"],
                label=row["label"],
                kind=row["kind"],
                category=row["category"],
                family=row["family"],
            )
            for row in node_rows
        ]
        edges = [
            GraphEdge(source=row["src"], target=row["dst"], kind=row["kind"], weight=row["weight"])
            for row in edge_rows
        ]
        return GraphResult(nodes=nodes, edges=edges)
