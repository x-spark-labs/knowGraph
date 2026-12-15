from pathlib import Path

from knowgraph.domain.models import Command, GraphDocument, Triple
from knowgraph.infrastructure.legacy_migration import rebuild_from_legacy
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository
from knowgraph.infrastructure.sqlite_graph_store import SQLiteGraphStore
from knowgraph.infrastructure.sqlite_repository import SQLiteRepository


def test_rebuild_from_legacy_database(tmp_path: Path):
    legacy_path = tmp_path / "legacy.db"
    legacy = SQLiteRepository(str(legacy_path))
    legacy.save_graph_document(
        GraphDocument(
            command=Command(
                name="grep",
                description="search text patterns",
                category="Text Processing",
                related_commands=["find"],
            ),
            relations={"complementary": ["find"]},
            triples=[Triple(subject="grep", predicate="complementary", object="find")],
        )
    )

    knowledge_path = tmp_path / "knowledge.db"
    graph_path = tmp_path / "graph.db"
    result = rebuild_from_legacy(str(legacy_path), str(knowledge_path), str(graph_path))

    assert result["commands"] == 1
    repository = SQLiteSnapshotRepository(str(knowledge_path))
    snapshot = repository.load_snapshot("grep")
    assert snapshot is not None
    assert snapshot.name == "grep"
    assert snapshot.relations == {"complementary": ["find"]}

    store = SQLiteGraphStore(str(graph_path))
    info = store.engine_info()
    assert int(info["nodes"]) >= 1
    assert int(info["edges"]) >= 1
    cluster_keys = {cluster.key for cluster in store.clusters("category")}
    assert "Text Processing" in cluster_keys
