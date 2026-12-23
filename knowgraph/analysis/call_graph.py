"""Call graph view built from a SourceCommandAnalysis.

This mirrors the tree the frontend draws on the detail page: a BFS tree from
the primary entry function, first-level branches receive a colour index, and
every call edge that is not a tree edge becomes a cross-module edge.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from knowgraph.domain.models import SourceCommandAnalysis, SourceFunction


@dataclass
class CallGraphNode:
    id: str
    label: str
    depth: int
    branch: int
    parent: Optional[str] = None
    children: List[str] = field(default_factory=list)
    function: Optional[SourceFunction] = None


@dataclass
class CallGraphView:
    root: str
    nodes: Dict[str, CallGraphNode]
    order: List[str]
    tree_edges: List[Tuple[str, str]]
    cross_edges: List[Tuple[str, str]]
    functions: List[SourceFunction]
    files: List[str]

    def children_of(self, node_id: str) -> List[str]:
        node = self.nodes.get(node_id)
        return list(node.children) if node else []


def dedupe_functions(analysis: SourceCommandAnalysis) -> List[SourceFunction]:
    seen: Set[str] = set()
    functions: List[SourceFunction] = []
    for item in [*analysis.primary_functions, *analysis.secondary_functions]:
        if item.name in seen:
            continue
        seen.add(item.name)
        functions.append(item)
    return functions


def sorted_functions(analysis: SourceCommandAnalysis) -> List[SourceFunction]:
    """Function notes read in a-z order regardless of primary/secondary grouping."""
    return sorted(
        dedupe_functions(analysis),
        key=lambda item: (item.name.lower(), item.name),
    )


def build_call_graph(analysis: SourceCommandAnalysis, center_label: str = "") -> CallGraphView:
    functions = dedupe_functions(analysis)
    by_name: Dict[str, SourceFunction] = {item.name: item for item in functions}
    names = set(by_name)

    adjacency: Dict[str, List[str]] = {}
    edges: List[Tuple[str, str]] = []
    seen_edges: Set[Tuple[str, str]] = set()
    for item in functions:
        targets = sorted(
            {target for target in analysis.call_chain.get(item.name, []) if target in names and target != item.name}
        )
        adjacency[item.name] = targets
        for target in targets:
            key = (item.name, target)
            if key in seen_edges:
                continue
            seen_edges.add(key)
            edges.append(key)

    primary_names = sorted({item.name for item in analysis.primary_functions})
    has_incoming = {target for _source, target in edges}
    if primary_names:
        roots = [name for name in primary_names if name in names]
    else:
        roots = sorted(name for name in names if name not in has_incoming)
        if not roots:
            roots = sorted(names)

    nodes: Dict[str, CallGraphNode] = {}

    def make_node(
        label: str,
        depth: int,
        branch: int,
        parent: Optional[str],
        function: Optional[SourceFunction],
    ) -> str:
        node_id = label if label not in nodes else f"{label}#{len(nodes)}"
        nodes[node_id] = CallGraphNode(
            id=node_id,
            label=label,
            depth=depth,
            branch=branch,
            parent=parent,
            function=function,
        )
        return node_id

    single_root = len(roots) == 1
    if single_root:
        root_id = make_node(roots[0], 0, -1, None, by_name.get(roots[0]))
    else:
        label = center_label or analysis.command_name or (roots[0] if roots else "source")
        root_id = make_node(label, 0, -1, None, None)

    visited: Set[str] = set()
    queue: List[Tuple[str, str]] = []  # (tree node id, source name)
    branch_index = 0
    if single_root:
        visited.add(roots[0])
        queue.append((root_id, roots[0]))
    else:
        for name in roots:
            if name in visited:
                continue
            visited.add(name)
            node_id = make_node(name, 1, branch_index % 6, root_id, by_name.get(name))
            branch_index += 1
            nodes[root_id].children.append(node_id)
            queue.append((node_id, name))

    tree_edges: List[Tuple[str, str]] = []
    while queue:
        tree_id, source_name = queue.pop(0)
        parent_node = nodes[tree_id]
        for target in adjacency.get(source_name, []):
            if target in visited:
                continue
            visited.add(target)
            branch = parent_node.branch
            if parent_node.depth == 0:
                branch = branch_index % 6
                branch_index += 1
            node_id = make_node(target, parent_node.depth + 1, branch, tree_id, by_name.get(target))
            nodes[tree_id].children.append(node_id)
            tree_edges.append((tree_id, node_id))
            queue.append((node_id, target))

    tree_keys = {(nodes[parent].label, nodes[child].label) for parent, child in tree_edges}
    cross_edges: List[Tuple[str, str]] = []
    for source_name, target_name in edges:
        if (source_name, target_name) in tree_keys:
            continue
        source_node = next((n for n in nodes.values() if n.label == source_name), None)
        target_node = next((n for n in nodes.values() if n.label == target_name), None)
        if source_node is None or target_node is None:
            continue
        cross_edges.append((source_node.id, target_node.id))

    preorder: List[str] = []

    def walk(node_id: str) -> None:
        preorder.append(node_id)
        for child in nodes[node_id].children:
            walk(child)

    walk(root_id)

    files = sorted({item.file_path for item in functions if item.file_path})
    return CallGraphView(
        root=root_id,
        nodes=nodes,
        order=preorder,
        tree_edges=tree_edges,
        cross_edges=cross_edges,
        functions=sorted_functions(analysis),
        files=files,
    )
