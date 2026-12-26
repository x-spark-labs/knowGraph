"""Application ports: the only contracts between use cases and adapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Protocol, runtime_checkable

from knowgraph.domain.models import CommandSnapshot


@dataclass
class SearchHit:
    name: str
    summary: str = ""
    summary_zh: str = ""
    score: float = 0.0


@dataclass
class GraphNode:
    id: str
    label: str
    kind: str
    category: str = ""
    family: str = ""


@dataclass
class GraphEdge:
    source: str
    target: str
    kind: str
    weight: float = 1.0


@dataclass
class GraphResult:
    nodes: List[GraphNode] = field(default_factory=list)
    edges: List[GraphEdge] = field(default_factory=list)


@dataclass
class PathResult:
    found: bool
    path: List[str] = field(default_factory=list)
    edges: List[GraphEdge] = field(default_factory=list)


@dataclass
class Pipeline:
    commands: List[str]
    edges: List[GraphEdge] = field(default_factory=list)


@dataclass
class Alternative:
    name: str
    reason: str = ""


@dataclass
class Cluster:
    key: str
    kind: str
    members: List[str] = field(default_factory=list)


@runtime_checkable
class CommandRepository(Protocol):
    def save_snapshot(self, snapshot: CommandSnapshot) -> None: ...

    def load_snapshot(self, name: str) -> Optional[CommandSnapshot]: ...

    def load_all_snapshots(self) -> List[CommandSnapshot]: ...

    def list_commands(self) -> List[str]: ...

    def delete_snapshot(self, name: str) -> None: ...

    def rebuild_knowledge(
        self,
        snapshots: List[CommandSnapshot],
        meta: Dict,
        cheatsheets: Optional[List[Dict]] = None,
    ) -> None: ...

    def list_cheatsheets(self) -> List[Dict]: ...

    def load_cheatsheet(self, slug: str) -> Optional[Dict]: ...


@runtime_checkable
class SearchIndex(Protocol):
    def search(self, query: str, limit: int = 20, scope: str = "all") -> List[SearchHit]: ...

    def suggest(self, prefix: str, limit: int = 10) -> List[str]: ...


@runtime_checkable
class GraphStore(Protocol):
    def rebuild(self, snapshots: List[CommandSnapshot]) -> None: ...

    def neighborhood(
        self, name: str, depth: int = 1, edge_types: Optional[List[str]] = None
    ) -> GraphResult: ...

    def shortest_path(self, source: str, target: str, max_depth: int = 4) -> PathResult: ...

    def pipelines(self, name: str, limit: int = 5) -> List[Pipeline]: ...

    def alternatives(self, name: str) -> List[Alternative]: ...

    def clusters(self, by: str = "category") -> List[Cluster]: ...

    def engine_info(self) -> Dict[str, str]: ...


@runtime_checkable
class CommandDataCollector(Protocol):
    def collect(self, command_name: str): ...


@runtime_checkable
class Translator(Protocol):
    def translate(self, text: str) -> str: ...
