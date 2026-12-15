"""Shared graph row construction for the SQLite and Kuzu graph stores."""

from __future__ import annotations

from typing import Dict, List, Set, Tuple

from knowgraph.domain.models import CommandSnapshot
from knowgraph.domain.relations import RELATION_TYPES, SYMMETRIC_EDGE_TYPES


def build_graph_rows(snapshots: List[CommandSnapshot]) -> Tuple[List[tuple], List[tuple]]:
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
