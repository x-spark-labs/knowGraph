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
