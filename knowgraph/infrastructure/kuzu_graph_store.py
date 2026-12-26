"""Kuzu-backed GraphStore: the embedded graph engine for desktop platforms.

Edges are stored in one relationship table per relation kind. Query methods
mirror the SQLite store semantics by loading the compact graph (hundreds of
nodes) and running the same deterministic algorithms in process; this keeps
both implementations behavior-identical under the shared contract tests.
"""

from __future__ import annotations

import os
from collections import defaultdict, deque
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import kuzu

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
from knowgraph.infrastructure.graph_rows import build_graph_rows

REL_TABLES = {
    "similar": "SIMILAR",
    "complementary": "COMPLEMENTARY",
    "alternative": "ALTERNATIVE",
    "predefined": "PREDEFINED",
    "belongs_to": "BELONGS_TO",
    "implemented_in": "IMPLEMENTED_IN",
    "calls": "CALLS",
}

_NODE_TABLE = (
    "CREATE NODE TABLE Node("
    "id STRING, label STRING, kind STRING, category STRING, family STRING, "
    "PRIMARY KEY(id))"
)


def _close(target) -> None:
    closer = getattr(target, "close", None)
    if closer is not None:
        try:
            closer()
        except Exception:  # noqa: BLE001 - close is best effort
            pass


class KuzuGraphStore:
    def __init__(self, db_path: str):
        self.db_path = Path(db_path)

    # -- GraphStore protocol -------------------------------------------------

    def rebuild(self, snapshots: List[CommandSnapshot]) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.db_path.with_suffix(self.db_path.suffix + ".tmp")
        for candidate in (temporary, Path(str(temporary) + "-wal"), Path(str(temporary) + "-shm")):
            if candidate.exists():
                candidate.unlink()

        nodes, edges = build_graph_rows(snapshots)
        database = kuzu.Database(str(temporary))
        connection = kuzu.Connection(database)
        try:
            connection.execute(_NODE_TABLE)
            for table in REL_TABLES.values():
                connection.execute(f"CREATE REL TABLE {table}(FROM Node TO Node)")
            try:
                connection.execute("BEGIN TRANSACTION")
                transactional = True
            except Exception:  # noqa: BLE001 - older versions auto-commit
                transactional = False
            for node_id, label, kind, category, family in nodes:
                connection.execute(
                    "CREATE (:Node {id: $id, label: $label, kind: $kind, "
                    "category: $category, family: $family})",
                    {
                        "id": node_id,
                        "label": label,
                        "kind": kind,
                        "category": category,
                        "family": family,
                    },
                )
            for src, dst, kind, _weight in edges:
                table = REL_TABLES.get(kind)
                if table is None:
                    continue
                connection.execute(
                    f"MATCH (a:Node {{id: $src}}), (b:Node {{id: $dst}}) "
                    f"CREATE (a)-[:{table}]->(b)",
                    {"src": src, "dst": dst},
                )
            if transactional:
                connection.execute("COMMIT")
        finally:
            _close(connection)
            _close(database)
        os.replace(temporary, self.db_path)

    def neighborhood(
        self, name: str, depth: int = 1, edge_types: Optional[List[str]] = None
    ) -> GraphResult:
        loaded = self._load()
        if loaded is None:
            return GraphResult()
        nodes, edges = loaded
        if name not in nodes:
            return GraphResult()

        depth = max(1, min(int(depth), 3))
        allowed = set(edge_types) if edge_types else None
        adjacency: Dict[str, List[str]] = defaultdict(list)
        for edge in edges:
            if allowed is not None and edge.kind not in allowed:
                continue
            adjacency[edge.source].append(edge.target)
            adjacency[edge.target].append(edge.source)

        collected = {name}
        frontier = [name]
        for _ in range(depth):
            next_frontier: List[str] = []
            for node in frontier:
                for neighbor in adjacency.get(node, []):
                    if neighbor not in collected:
                        collected.add(neighbor)
                        next_frontier.append(neighbor)
            frontier = next_frontier
            if len(collected) >= 50:
                break

        node_ids = sorted(collected)[:50]
        node_objects = [nodes[node_id] for node_id in node_ids if node_id in nodes]
        node_set = set(node_ids)
        edge_objects = [
            edge
            for edge in edges
            if edge.source in node_set
            and edge.target in node_set
            and (allowed is None or edge.kind in allowed)
        ]
        return GraphResult(nodes=node_objects, edges=edge_objects)

    def shortest_path(self, source: str, target: str, max_depth: int = 4) -> PathResult:
        loaded = self._load()
        if loaded is None:
            return PathResult(found=False)
        nodes, edges = loaded
        command_ids = {node.id for node in nodes.values() if node.kind == "command"}
        adjacency: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
        for edge in edges:
            if edge.source in command_ids and edge.target in command_ids:
                adjacency[edge.source].append((edge.target, edge.kind))
                adjacency[edge.target].append((edge.source, edge.kind))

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
        loaded = self._load()
        if loaded is None:
            return []
        _nodes, edges = loaded
        adjacency: Dict[str, List[str]] = defaultdict(list)
        for edge in edges:
            if edge.kind == "complementary":
                adjacency[edge.source].append(edge.target)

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
            path_edges = [
                GraphEdge(source=path[index], target=path[index + 1], kind="complementary")
                for index in range(len(path) - 1)
            ]
            results.append(Pipeline(commands=path, edges=path_edges))
        return results

    def alternatives(self, name: str) -> List[Alternative]:
        loaded = self._load()
        if loaded is None:
            return []
        nodes, edges = loaded
        command_ids = {node.id for node in nodes.values() if node.kind == "command"}
        names = sorted(
            {
                edge.target if edge.source == name else edge.source
                for edge in edges
                if edge.kind == "alternative"
                and name in (edge.source, edge.target)
                and edge.source in command_ids
                and edge.target in command_ids
            }
            - {name}
        )
        return [Alternative(name=other) for other in names]

    def clusters(self, by: str = "category") -> List[Cluster]:
        loaded = self._load()
        if loaded is None:
            return []
        nodes, _edges = loaded
        column = "family" if by == "family" else "category"
        groups: Dict[str, List[str]] = defaultdict(list)
        for node in nodes.values():
            if node.kind != "command":
                continue
            key = getattr(node, column) or "Uncategorized"
            groups[key].append(node.id)
        clusters = [
            Cluster(key=key, kind=by, members=sorted(members)) for key, members in groups.items()
        ]
        clusters.sort(key=lambda cluster: (-len(cluster.members), cluster.key))
        return clusters

    def engine_info(self) -> Dict[str, str]:
        info = {"engine": "kuzu", "kuzu_version": getattr(kuzu, "__version__", "unknown")}
        loaded = self._load()
        if loaded is None:
            return info
        nodes, edges = loaded
        info["nodes"] = str(len(nodes))
        info["edges"] = str(len(edges))
        return info

    # -- helpers -------------------------------------------------------------

    def _load(self) -> Optional[Tuple[Dict[str, GraphNode], List[GraphEdge]]]:
        if not self.db_path.exists():
            return None
        try:
            database = kuzu.Database(str(self.db_path))
            connection = kuzu.Connection(database)
        except Exception:  # noqa: BLE001 - wrong format or unreadable database
            return None
        try:
            nodes: Dict[str, GraphNode] = {}
            result = connection.execute(
                "MATCH (n:Node) RETURN n.id, n.label, n.kind, n.category, n.family"
            )
            while result.has_next():
                row = result.get_next()
                nodes[row[0]] = GraphNode(
                    id=row[0],
                    label=row[1],
                    kind=row[2],
                    category=row[3] or "",
                    family=row[4] or "",
                )
            edges: List[GraphEdge] = []
            for kind, table in REL_TABLES.items():
                result = connection.execute(
                    f"MATCH (a:Node)-[:{table}]->(b:Node) RETURN a.id, b.id"
                )
                while result.has_next():
                    row = result.get_next()
                    edges.append(GraphEdge(source=row[0], target=row[1], kind=kind))
        finally:
            _close(connection)
            _close(database)
        return nodes, edges
