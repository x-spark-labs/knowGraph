from pathlib import Path

from knowgraph.domain.models import CommandSnapshot
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository


def make_snapshot(name: str, **overrides) -> CommandSnapshot:
    defaults = {
        "name": name,
        "summary": f"{name} summary",
        "description": f"{name} description",
        "description_zh": f"{name} 描述",
        "usage": f"{name} [options]",
        "examples": [f"{name} --help"],
        "category": "Text Processing",
        "family": "GNU",
    }
    defaults.update(overrides)
    return CommandSnapshot(**defaults)


def test_knowledge_round_trip(tmp_path: Path):
    db_path = tmp_path / "knowledge.db"
    snapshots = [
        make_snapshot("grep"),
        make_snapshot("ls", category="File Management"),
    ]
    SQLiteSnapshotRepository.build_knowledge_db(db_path, snapshots, pack_version="v1", corpus_hash="abc")

    repository = SQLiteSnapshotRepository(str(db_path))
    loaded = repository.load_snapshot("grep")
    assert loaded is not None
    assert loaded.name == "grep"
    assert loaded.examples == ["grep --help"]
    assert loaded.relations == {}
    assert repository.list_commands() == ["grep", "ls"]
    assert [snapshot.name for snapshot in repository.load_all_snapshots()] == ["grep", "ls"]

    meta = repository.load_meta()
    assert meta["pack_version"] == "v1"
    assert meta["corpus_hash"] == "abc"
    assert meta["schema_version"] == "2"
    assert meta["command_count"] == "2"


def test_local_overlay_merges_presentation_fields(tmp_path: Path):
    knowledge_path = tmp_path / "knowledge.db"
    local_path = tmp_path / "local.db"
    base = make_snapshot(
        "grep",
        summary="old summary",
        description="old description",
        relations={"similar": ["find"]},
    )
    SQLiteSnapshotRepository.build_knowledge_db(knowledge_path, [base])

    repository = SQLiteSnapshotRepository(str(knowledge_path), str(local_path))
    repository.save_snapshot(
        CommandSnapshot(name="grep", summary="fresh summary", description="fresh description")
    )

    merged = repository.load_snapshot("grep")
    assert merged is not None
    assert merged.summary == "fresh summary"
    assert merged.description == "fresh description"
    assert merged.relations == {"similar": ["find"]}
    assert merged.category == "Text Processing"


def test_local_only_command_is_listed(tmp_path: Path):
    knowledge_path = tmp_path / "knowledge.db"
    local_path = tmp_path / "local.db"
    SQLiteSnapshotRepository.build_knowledge_db(knowledge_path, [make_snapshot("grep")])

    repository = SQLiteSnapshotRepository(str(knowledge_path), str(local_path))
    repository.save_snapshot(make_snapshot("mytool", summary="local tool"))

    assert repository.list_commands() == ["grep", "mytool"]
    assert repository.load_snapshot("mytool").summary == "local tool"

    repository.delete_snapshot("mytool")
    assert repository.list_commands() == ["grep"]


def test_missing_knowledge_db_reads_as_empty(tmp_path: Path):
    repository = SQLiteSnapshotRepository(str(tmp_path / "missing.db"))
    assert repository.load_snapshot("grep") is None
    assert repository.load_all_snapshots() == []
    assert repository.list_commands() == []
    assert repository.load_meta() == {}
