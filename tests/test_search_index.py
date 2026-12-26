from pathlib import Path

from knowgraph.infrastructure.search_index import SQLiteSearchIndex
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository
from tests.test_snapshot_repository import make_snapshot


def build_index(tmp_path: Path) -> SQLiteSearchIndex:
    db_path = tmp_path / "knowledge.db"
    SQLiteSnapshotRepository.build_knowledge_db(
        db_path,
        [
            make_snapshot(
                "grep",
                summary="search text patterns",
                description="search files for matching lines",
            ),
            make_snapshot(
                "ls",
                category="File Management",
                summary="list directory contents",
                description="list files and directories",
            ),
        ],
    )
    return SQLiteSearchIndex(str(db_path))


def test_full_text_search_ranks_matching_command(tmp_path: Path):
    index = build_index(tmp_path)
    hits = index.search("search")
    assert hits
    assert hits[0].name == "grep"
    assert hits[0].score != 0.0


def test_search_returns_chinese_summary(tmp_path: Path):
    index = build_index(tmp_path)
    grep = next(hit for hit in index.search("search") if hit.name == "grep")
    assert grep.summary_zh == "grep 描述"
    ls = next(hit for hit in index.search("direc") if hit.name == "ls")
    assert ls.summary_zh == "ls 描述"


def test_search_supports_prefix_matching(tmp_path: Path):
    index = build_index(tmp_path)
    assert [hit.name for hit in index.search("direc")] == ["ls"]


def test_search_empty_query_returns_nothing(tmp_path: Path):
    index = build_index(tmp_path)
    assert index.search("   ") == []


def test_suggest_uses_prefix_and_typo_tolerance(tmp_path: Path):
    index = build_index(tmp_path)
    assert index.suggest("gr") == ["grep"]
    assert "grep" in index.suggest("gerp")
    assert index.suggest("") == []


def test_search_includes_local_overlay(tmp_path: Path):
    knowledge_path = tmp_path / "knowledge.db"
    local_path = tmp_path / "local.db"
    SQLiteSnapshotRepository.build_knowledge_db(knowledge_path, [make_snapshot("grep")])
    repository = SQLiteSnapshotRepository(str(knowledge_path), str(local_path))
    repository.save_snapshot(
        make_snapshot("mytool", summary="brand new local tool", description="does brand new things")
    )

    index = SQLiteSearchIndex(str(knowledge_path), str(local_path))
    hits = index.search("brand new")
    assert [hit.name for hit in hits] == ["mytool"]


def test_search_scopes_filter_by_command_or_function(tmp_path: Path):
    index = build_index(tmp_path)
    assert [hit.name for hit in index.search("rep", 20, "command")] == ["grep"]
    assert index.search("search", 20, "command") == []
    assert [hit.name for hit in index.search("matching lines", 20, "function")] == ["grep"]
    function_hits = index.search("描述", 20, "function")
    assert {hit.name for hit in function_hits} == {"grep", "ls"}
    fallback_hits = index.search("描述", 20, "all")
    assert {"grep", "ls"} <= {hit.name for hit in fallback_hits}
