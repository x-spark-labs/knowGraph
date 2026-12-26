from pathlib import Path

from knowgraph.infrastructure.sqlite_graph_store import SQLiteGraphStore
from tests.graph_store_contract import assert_graph_store_contract


def test_sqlite_graph_store_passes_the_graph_contract(tmp_path: Path):
    store = SQLiteGraphStore(str(tmp_path / "graph.db"))
    assert_graph_store_contract(store)


def test_neighborhood_limits_depth_and_reports_engine(tmp_path: Path):
    store = SQLiteGraphStore(str(tmp_path / "graph.db"))
    store.rebuild([])
    assert store.neighborhood("grep").nodes == []
    assert store.shortest_path("a", "b").found is False
    assert store.pipelines("grep") == []
    assert store.alternatives("grep") == []
    assert store.clusters("category") == []
    info = store.engine_info()
    assert info["engine"] == "sqlite-cte"
    assert info["nodes"] == "0"


def test_unknown_node_returns_empty_result(tmp_path: Path):
    from tests.graph_store_contract import build_contract_snapshots

    store = SQLiteGraphStore(str(tmp_path / "graph.db"))
    store.rebuild(build_contract_snapshots())
    result = store.neighborhood("does-not-exist", depth=2)
    assert result.nodes == []
    assert result.edges == []


def test_source_analysis_becomes_function_nodes(tmp_path: Path):
    from knowgraph.domain.models import CommandSnapshot, SourceCommandAnalysis, SourceFunction

    analysis = SourceCommandAnalysis(
        command_name="sample",
        file_path="sample.c",
        primary_functions=[SourceFunction(name="main", line_number=1, file_path="sample.c")],
        secondary_functions=[SourceFunction(name="helper", line_number=10, file_path="sample.c")],
        call_chain={"main": ["helper"], "helper": []},
    )
    snapshot = CommandSnapshot(
        name="sample",
        category="Text Processing",
        family="GNU",
        source_analysis=analysis,
    )
    store = SQLiteGraphStore(str(tmp_path / "graph.db"))
    store.rebuild([snapshot])

    result = store.neighborhood("sample", depth=2, edge_types=["implemented_in", "calls"])
    ids = {node.id for node in result.nodes}
    assert {"function:sample:main", "function:sample:helper"} <= ids
    edges = {(edge.source, edge.target, edge.kind) for edge in result.edges}
    assert ("sample", "function:sample:main", "implemented_in") in edges
    assert ("function:sample:main", "function:sample:helper", "calls") in edges
    assert all(node.kind != "family" for node in result.nodes)
    assert all(node.label for node in result.nodes)
