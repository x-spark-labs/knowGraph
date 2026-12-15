from pathlib import Path

import pytest

from knowgraph.infrastructure.graph_store_factory import create_graph_store


def test_factory_explicit_sqlite(tmp_path: Path):
    store = create_graph_store(str(tmp_path / "graph.db"), engine="sqlite")
    assert store.engine_info()["engine"] == "sqlite-cte"


def test_factory_explicit_kuzu(tmp_path: Path):
    pytest.importorskip("kuzu")
    store = create_graph_store(str(tmp_path / "graph.db"), engine="kuzu")
    info = store.engine_info()
    assert info["engine"] == "kuzu"
    assert info["kuzu_version"]


def test_factory_auto_prefers_kuzu_when_available(tmp_path: Path, monkeypatch):
    pytest.importorskip("kuzu")
    monkeypatch.delenv("KNOWGRAPH_GRAPH_ENGINE", raising=False)
    store = create_graph_store(str(tmp_path / "graph.db"))
    assert store.engine_info()["engine"] == "kuzu"


def test_factory_reads_environment(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("KNOWGRAPH_GRAPH_ENGINE", "sqlite")
    store = create_graph_store(str(tmp_path / "graph.db"))
    assert store.engine_info()["engine"] == "sqlite-cte"


def test_factory_rejects_unknown_engine(tmp_path: Path):
    with pytest.raises(ValueError):
        create_graph_store(str(tmp_path / "graph.db"), engine="neo4j")
