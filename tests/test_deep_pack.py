from pathlib import Path

import pytest

from build.build_deep_pack import build_deep_pack
from knowgraph.application.deep_pack_install import install_deep_pack
from knowgraph.application.pack_install import install_knowledge_pack
from knowgraph.domain.models import CommandSnapshot
from knowgraph.infrastructure.deep_pack_reader import read_deep_pack
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository
from knowgraph.infrastructure.sqlite_graph_store import SQLiteGraphStore

GREP_SOURCE = """
#include "util.h"
#include <stdio.h>

int line_matches(const char *line, const char *pattern) {
    return line != 0 && pattern != 0;
}

static void print_match(const char *line) {
    printf("%s\\n", line);
}

int main(int argc, char **argv) {
    if (line_matches(argv[0], "x")) {
        print_match(argv[0]);
    }
    return 0;
}
"""

SED_SOURCE = """
#include <stdio.h>

int main(void) {
    return 0;
}
"""


def write_sources(tmp_path: Path) -> Path:
    sources = tmp_path / "sources"
    grep_dir = sources / "grep"
    grep_dir.mkdir(parents=True)
    (grep_dir / "util.h").write_text("int line_matches(const char *, const char *);\n", encoding="utf-8")
    (grep_dir / "grep.c").write_text(GREP_SOURCE, encoding="utf-8")
    sed_dir = sources / "sed"
    sed_dir.mkdir()
    (sed_dir / "sed.c").write_text(SED_SOURCE, encoding="utf-8")
    return sources


def test_deep_pack_build_is_deterministic(tmp_path: Path):
    sources = write_sources(tmp_path)
    first = build_deep_pack(sources, tmp_path / "deep-a", version="test.1")
    second = build_deep_pack(sources, tmp_path / "deep-b", version="test.1")

    assert first["meta"]["content_hash"] == second["meta"]["content_hash"]
    assert first["meta"]["source_hash"] == second["meta"]["source_hash"]
    assert first["meta"]["command_count"] == 2
    assert (Path(first["pack_dir"]) / "source_analysis.jsonl").read_bytes() == (
        Path(second["pack_dir"]) / "source_analysis.jsonl"
    ).read_bytes()

    meta, entries = read_deep_pack(first["pack_dir"])
    assert meta["format"] == "deep-source-analysis"
    grep = entries["grep"]
    assert [function.name for function in grep.primary_functions] == ["main"]
    assert set(grep.call_chain["main"]) == {"line_matches", "print_match"}
    assert {"line_matches", "print_match"} <= {
        function.name for function in grep.secondary_functions
    }
    assert grep.file_path.endswith("grep.c, " + grep.file_path.split(", ")[-1])


def test_deep_pack_install_merges_into_snapshots(tmp_path: Path):
    sources = write_sources(tmp_path)
    built = build_deep_pack(sources, tmp_path / "deep", version="test.1")
    _meta, entries = read_deep_pack(built["pack_dir"])

    knowledge = tmp_path / "knowledge.db"
    snapshots = [
        CommandSnapshot(
            name="grep",
            summary="search",
            category="Text Processing",
            relations={"similar": ["find"]},
        ),
        CommandSnapshot(name="ls", summary="list", category="File Management"),
    ]
    SQLiteSnapshotRepository.build_knowledge_db(
        knowledge,
        snapshots,
        pack_version="2026.12.1",
        cheatsheets=[
            {"slug": "logs", "title": {"zh": "日志", "en": "Logs"}, "items": []}
        ],
    )

    repository = SQLiteSnapshotRepository(str(knowledge))
    result = install_deep_pack(entries, repository)

    assert result["commands_merged"] == 1
    assert result["skipped"] == ["sed"]

    merged = repository.load_snapshot("grep")
    assert merged is not None
    assert merged.source_analysis is not None
    assert merged.source_analysis.primary_functions[0].name == "main"
    assert merged.relations == {"similar": ["find"]}
    assert repository.load_meta()["pack_version"] == "2026.12.1"

    ls_snapshot = repository.load_snapshot("ls")
    assert ls_snapshot is not None
    assert ls_snapshot.source_analysis is None
    assert [sheet["slug"] for sheet in repository.list_cheatsheets()] == ["logs"]


def test_deep_pack_install_reports_skipped_commands(tmp_path: Path):
    sources = write_sources(tmp_path)
    built = build_deep_pack(sources, tmp_path / "deep", version="test.1")
    _meta, entries = read_deep_pack(built["pack_dir"])

    knowledge = tmp_path / "knowledge.db"
    SQLiteSnapshotRepository.build_knowledge_db(
        knowledge, [CommandSnapshot(name="grep", summary="search")]
    )
    result = install_deep_pack(entries, SQLiteSnapshotRepository(str(knowledge)))
    assert result["commands_merged"] == 1
    assert result["skipped"] == ["sed"]


def test_pack_reinstall_preserves_deep_analysis(tmp_path: Path):
    sources = write_sources(tmp_path)
    built = build_deep_pack(sources, tmp_path / "deep", version="test.1")
    _meta, entries = read_deep_pack(built["pack_dir"])

    knowledge = tmp_path / "knowledge.db"
    SQLiteSnapshotRepository.build_knowledge_db(
        knowledge, [CommandSnapshot(name="grep", summary="search")]
    )
    repository = SQLiteSnapshotRepository(str(knowledge))
    install_deep_pack(entries, repository)
    assert repository.load_snapshot("grep").source_analysis is not None

    fresh = [CommandSnapshot(name="grep", summary="search, updated")]
    install_knowledge_pack(
        {"schema_version": 1, "pack_version": "2026.12.2"},
        fresh,
        repository,
        SQLiteGraphStore(str(tmp_path / "graph.db")),
    )
    merged = repository.load_snapshot("grep")
    assert merged is not None
    assert merged.summary == "search, updated"
    assert merged.source_analysis is not None
    assert merged.source_analysis.primary_functions[0].name == "main"


def test_deep_pack_reader_rejects_foreign_pack(tmp_path: Path):
    pack_dir = tmp_path / "fake"
    pack_dir.mkdir()
    (pack_dir / "meta.json").write_text('{"format": "knowledge-pack"}', encoding="utf-8")
    (pack_dir / "source_analysis.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        read_deep_pack(str(pack_dir))
