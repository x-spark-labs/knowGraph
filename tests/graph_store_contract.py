"""Reusable GraphStore contract assertions (shared by SQLite and future Kuzu tests)."""

from knowgraph.application.ports import GraphStore


def build_contract_snapshots():
    from knowgraph.domain.models import CommandSnapshot

    def snapshot(name, category, relations):
        return CommandSnapshot(name=name, summary=f"{name} summary", category=category, relations=relations)

    return [
        snapshot("find", "File Management", {"complementary": ["xargs"], "similar": ["ls"]}),
        snapshot("xargs", "File Management", {"complementary": ["grep"], "similar": ["ls"]}),
        snapshot("grep", "Text Processing", {"similar": ["find"], "alternative": ["egrep"]}),
        snapshot("sort", "Text Processing", {"similar": ["grep"]}),
        snapshot("egrep", "Text Processing", {}),
        snapshot("ls", "File Management", {"similar": ["find"]}),
    ]


def assert_graph_store_contract(store: GraphStore) -> None:
    store.rebuild(build_contract_snapshots())

    neighborhood = store.neighborhood("grep", depth=2)
    node_ids = {node.id for node in neighborhood.nodes}
    assert {"grep", "find", "sort"} <= node_ids
    assert any(edge.source == "grep" and edge.target == "find" for edge in neighborhood.edges)

    filtered = store.neighborhood("grep", depth=1, edge_types=["similar"])
    filtered_ids = {node.id for node in filtered.nodes}
    assert "egrep" not in filtered_ids

    path = store.shortest_path("xargs", "sort")
    assert path.found
    assert path.path[0] == "xargs"
    assert path.path[-1] == "sort"
    assert len(path.path) - 1 <= 4

    pipelines = store.pipelines("find")
    assert pipelines
    assert any("grep" in pipeline.commands for pipeline in pipelines)

    alternatives = store.alternatives("grep")
    assert [alternative.name for alternative in alternatives] == ["egrep"]

    clusters = store.clusters("category")
    text_cluster = next(cluster for cluster in clusters if cluster.key == "Text Processing")
    assert {"grep", "sort", "egrep"} <= set(text_cluster.members)

    info = store.engine_info()
    assert info["engine"]
