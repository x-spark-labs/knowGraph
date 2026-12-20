
from knowgraph.domain.models import CommandSnapshot
from knowgraph.infrastructure.neo4j_exporter import Neo4jExporter


def make_snapshots() -> list[CommandSnapshot]:
    return [
        CommandSnapshot(
            name="grep",
            summary="search patterns",
            category="Text Processing",
            family="GNU",
            pack_version="test.1",
            relations={
                "similar": ["find"],
                "complementary": ["sort"],
                "alternative": ["cmp"],
                "predefined": ["awk"],
            },
        ),
        CommandSnapshot(
            name="find",
            summary="find files",
            category="File Management",
            family="GNU",
            pack_version="test.1",
            relations={"similar": ["grep"]},
        ),
    ]


def test_statements_are_parameterized_and_whitelisted():
    exporter = Neo4jExporter(url="http://localhost:7474", username="neo4j", password="x")
    statements = exporter.build_statements(make_snapshots())

    joined = " ".join(statement["statement"] for statement in statements)
    assert "UNWIND $rows AS row" in joined
    assert ":SIMILAR_TO" in joined
    assert ":CAN_PIPE_TO" in joined
    assert ":ALTERNATIVE_TO" in joined
    assert ":PREDEFINED" in joined
    assert ":BELONGS_TO" in joined
    assert ":IMPLEMENTED_IN" in joined

    for statement in statements:
        assert "$rows" in statement["statement"]
        for value in ("grep", "find", "sort", "cmp", "awk", "Text Processing"):
            assert value not in statement["statement"]

    command_rows = statements[0]["parameters"]["rows"]
    assert command_rows[0]["name"] == "find"
    assert command_rows[1]["pack_version"] == "test.1"

    relation_rows = [
        row
        for statement in statements
        if ":SIMILAR_TO" in statement["statement"]
        for row in statement["parameters"]["rows"]
    ]
    assert relation_rows == [{"src": "find", "dst": "grep"}, {"src": "grep", "dst": "find"}]


def test_export_requires_configuration():
    exporter = Neo4jExporter()
    assert exporter.is_configured() is False
    assert exporter.export(make_snapshots())["ok"] is False


def test_export_posts_batched_statements(monkeypatch):
    exporter = Neo4jExporter(url="http://localhost:7474", username="neo4j", password="x")
    captured = {}

    def fake_request(suffix, payload):
        captured["suffix"] = suffix
        captured["payload"] = payload
        return {"ok": True}

    monkeypatch.setattr(exporter, "_request", fake_request)
    result = exporter.export(make_snapshots())

    assert result["ok"] is True
    assert result["commands"] == 2
    assert result["statements"] == len(captured["payload"]["statements"])
    assert captured["suffix"] == "/tx/commit"
