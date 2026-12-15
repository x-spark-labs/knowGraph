from pathlib import Path

import pytest

from knowgraph.infrastructure.kuzu_graph_store import KuzuGraphStore
from tests.graph_store_contract import assert_graph_store_contract

pytest.importorskip("kuzu")


def test_kuzu_graph_store_passes_the_graph_contract(tmp_path: Path):
    store = KuzuGraphStore(str(tmp_path / "graph.kuzu"))
    assert_graph_store_contract(store)


def test_kuzu_engine_info_reports_counts(tmp_path: Path):
    from tests.graph_store_contract import build_contract_snapshots

    store = KuzuGraphStore(str(tmp_path / "graph.kuzu"))
    store.rebuild(build_contract_snapshots())
    info = store.engine_info()
    assert info["engine"] == "kuzu"
    assert info["kuzu_version"]
    assert int(info["nodes"]) > 0
    assert int(info["edges"]) > 0


def test_kuzu_store_handles_missing_or_foreign_database(tmp_path: Path):
    missing = KuzuGraphStore(str(tmp_path / "missing.kuzu"))
    assert missing.engine_info()["engine"] == "kuzu"
    assert missing.neighborhood("grep").nodes == []

    foreign = tmp_path / "foreign.kuzu"
    foreign.write_bytes(b"not a kuzu database")
    store = KuzuGraphStore(str(foreign))
    assert store.neighborhood("grep").nodes == []
    assert store.clusters("category") == []
