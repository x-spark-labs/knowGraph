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
        if snapshot.source_analysis is not None:
            analysis = snapshot.source_analysis
            function_names: List[str] = []
            for function in [*analysis.primary_functions, *analysis.secondary_functions]:
                if function.name not in function_names:
                    function_names.append(function.name)
            for function_name in function_names:
                function_id = f"function:{snapshot.name}:{function_name}"
                nodes[function_id] = (
                    function_id,
                    function_name,
                    "function",
                    snapshot.category,
                    snapshot.family,
                )
            primary = [
                function.name
                for function in analysis.primary_functions
                if function.name in function_names
            ]
            if not primary and function_names:
                primary = [sorted(function_names)[0]]
            for function_name in primary:
                edges.add((snapshot.name, f"function:{snapshot.name}:{function_name}", "implemented_in", 1.0))
            for caller, callees in analysis.call_chain.items():
                if caller not in function_names:
                    continue
                for callee in callees:
                    if callee in function_names and callee != caller:
                        edges.add(
                            (
                                f"function:{snapshot.name}:{caller}",
                                f"function:{snapshot.name}:{callee}",
                                "calls",
                                1.0,
                            )
                        )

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
