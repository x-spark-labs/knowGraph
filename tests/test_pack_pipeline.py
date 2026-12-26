import json
from pathlib import Path

import pytest
import yaml

from build.build_pack import build_pack, load_manifest, manifest_index
from build.fetch_corpus import fetch
from knowgraph.application.pack_install import install_knowledge_pack
from knowgraph.infrastructure.pack_reader import read_pack
from knowgraph.infrastructure.search_index import SQLiteSearchIndex
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository
from knowgraph.infrastructure.sqlite_graph_store import SQLiteGraphStore

CHEATSHEET = {
    "slug": "logs",
    "title": {"zh": "日志排查", "en": "Log triage"},
    "hint": {"zh": "找错误", "en": "Find errors"},
    "items": [
        {"command": "grep -n ERROR app.log", "note": {"zh": "定位错误", "en": "Find errors"}}
    ],
}


def make_manifest() -> dict:
    return {
        "pack_version": "test.1",
        "schema_version": 1,
        "family": "GNU",
        "tldr": {
            "repo": "https://github.com/tldr-pages/tldr",
            "license": "CC-BY-4.0",
            "pages_en": "pages/common",
            "pages_zh": "pages.zh/common",
        },
        "packages": {
            "coreutils": {"category": "File Management", "commands": ["ls", "cat", "sort"]},
            "grep": {"category": "Text Processing", "commands": ["grep"]},
            "findutils": {"category": "File Management", "commands": ["find", "xargs"]},
            "diffutils": {"category": "Text Processing", "commands": ["diff", "cmp"]},
            "extras": {"category": "Text Processing", "commands": ["toola", "toolb", "gone"]},
        },
    }


PAGES = {
    "ls": ("List directory contents.", ["ls -1"]),
    "cat": ("Print and concatenate files.", ["cat file"]),
    "sort": ("Sort lines of text files.", ["sort file"]),
    "grep": ("Search for patterns in files.", ["grep pattern file"]),
    "find": ("Search for files in a directory hierarchy.", ["find . -name '*.txt'"]),
    "xargs": ("Execute arguments as a command.", ["xargs rm"]),
    "diff": ("Compare files line by line.", ["diff a b"]),
    "cmp": ("Compare two files byte by byte.", ["cmp {{path/to/file1}} {{path/to/file2}}"]),
    "toola": ("Manage widgets in a deterministic way.", ["toola run"]),
    "toolb": ("Manage widgets in a deterministic way.", ["toolb run"]),
}

ZH_PAGES = {"grep": "在文件中搜索匹配的模式。"}


def write_page(directory: Path, name: str, description: str, examples: list[str]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    lines = [f"# {name}", "", f"> {description}", ""]
    for example in examples:
        lines.extend(["- Example:", "", f"`{example}`", ""])
    (directory / f"{name}.md").write_text("\n".join(lines), encoding="utf-8")


def prepare_corpus(tmp_path: Path) -> tuple[dict, Path]:
    manifest = make_manifest()
    tldr_dir = tmp_path / "tldr"
    for name, (description, examples) in PAGES.items():
        write_page(tldr_dir / "pages/common", name, description, examples)
    for name, description in ZH_PAGES.items():
        write_page(tldr_dir / "pages.zh/common", name, description, [])
    corpus_dir = tmp_path / "corpus"
    fetch(manifest, tldr_dir, corpus_dir)
    return manifest, corpus_dir


def write_cheatsheets(tmp_path: Path) -> Path:
    directory = tmp_path / "cheatsheets"
    directory.mkdir()
    (directory / "logs.yaml").write_text(
        yaml.safe_dump(CHEATSHEET, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    return directory


def test_fetch_is_deterministic_and_skips_missing(tmp_path: Path):
    manifest, corpus_dir = prepare_corpus(tmp_path)
    lock_a = json.loads((corpus_dir / "lock.json").read_text(encoding="utf-8"))

    corpus_b = tmp_path / "corpus-b"
    fetch(manifest, tmp_path / "tldr", corpus_b)
    lock_b = json.loads((corpus_b / "lock.json").read_text(encoding="utf-8"))

    assert lock_a == lock_b
    assert (corpus_dir / "lock.json").read_bytes() == (corpus_b / "lock.json").read_bytes()
    assert lock_a["commands"] == sorted(PAGES)
    assert lock_a["missing"] == ["gone"]
    assert "grep/zh.md" in lock_a["files"]
    assert "ls/zh.md" not in lock_a["files"]


def test_build_pack_is_deterministic_and_infers_relations(tmp_path: Path):
    manifest, corpus_dir = prepare_corpus(tmp_path)
    cheatsheets_dir = write_cheatsheets(tmp_path)
    first = build_pack(manifest, corpus_dir, tmp_path / "pack-a", cheatsheets_dir=cheatsheets_dir)
    second = build_pack(manifest, corpus_dir, tmp_path / "pack-b", cheatsheets_dir=cheatsheets_dir)

    assert first["meta"]["content_hash"] == second["meta"]["content_hash"]
    assert first["meta"]["command_count"] == len(PAGES)
    assert first["meta"]["cheatsheet_count"] == 1
    assert (Path(first["pack_dir"]) / "snapshots.jsonl").read_bytes() == (
        Path(second["pack_dir"]) / "snapshots.jsonl"
    ).read_bytes()
    assert (Path(first["pack_dir"]) / "cheatsheets.json").read_bytes() == (
        Path(second["pack_dir"]) / "cheatsheets.json"
    ).read_bytes()

    pack = read_pack(first["pack_dir"])
    by_name = {snapshot.name: snapshot for snapshot in pack.snapshots}

    assert by_name["grep"].description_zh == "在文件中搜索匹配的模式。"
    assert by_name["grep"].family == "GNU"
    assert by_name["grep"].category == "Text Processing"
    assert by_name["grep"].examples == ["grep pattern file"]
    assert by_name["cmp"].examples == ["cmp file1.txt file2.txt"]
    cmp_detail = by_name["cmp"].example_details[0]
    assert cmp_detail.template == "cmp {{path/to/file1}} {{path/to/file2}}"
    assert cmp_detail.command == "cmp file1.txt file2.txt"
    assert cmp_detail.description == "Example"
    assert by_name["ls"].license == "CC-BY-4.0"
    assert pack.meta["pack_version"] == "test.1"
    assert [sheet["slug"] for sheet in pack.cheatsheets] == ["logs"]

    assert "toolb" in by_name["toola"].relations.get("similar", [])
    assert "toola" in by_name["toolb"].relations.get("similar", [])
    assert "sort" in by_name["grep"].relations.get("complementary", [])
    assert "xargs" in by_name["find"].relations.get("complementary", [])
    assert "cmp" in by_name["diff"].relations.get("alternative", [])
    assert "diff" in by_name["cmp"].relations.get("alternative", [])


def test_zh_fallback_fills_pages_without_tldr_chinese(tmp_path: Path):
    manifest, corpus_dir = prepare_corpus(tmp_path)
    built = build_pack(manifest, corpus_dir, tmp_path / "pack-zh")
    by_name = {snapshot.name: snapshot for snapshot in read_pack(built["pack_dir"]).snapshots}

    # cmp has no zh.md in the fixture corpus; the curated table must fill it in.
    assert by_name["cmp"].description_zh.startswith("逐字节比较两个文件")
    assert "更多信息：<https://www.gnu.org/software/diffutils/" in by_name["cmp"].description_zh
    # Commands with a tldr zh page keep that translation.
    assert by_name["grep"].description_zh == "在文件中搜索匹配的模式。"
    # Commands with neither source stay empty instead of inventing text.
    assert by_name["ls"].description_zh == ""


def test_zh_fallback_is_disabled_when_explicitly_empty(tmp_path: Path):
    manifest, corpus_dir = prepare_corpus(tmp_path)
    built = build_pack(
        manifest, corpus_dir, tmp_path / "pack-nozh", zh_descriptions={}
    )
    by_name = {snapshot.name: snapshot for snapshot in read_pack(built["pack_dir"]).snapshots}
    assert by_name["cmp"].description_zh == ""


def test_pack_install_loads_knowledge_and_graph(tmp_path: Path):
    manifest, corpus_dir = prepare_corpus(tmp_path)
    cheatsheets_dir = write_cheatsheets(tmp_path)
    built = build_pack(manifest, corpus_dir, tmp_path / "pack", cheatsheets_dir=cheatsheets_dir)
    pack = read_pack(built["pack_dir"])

    knowledge_db = tmp_path / "knowledge.db"
    graph_db = tmp_path / "graph.db"
    repository = SQLiteSnapshotRepository(str(knowledge_db))
    graph_store = SQLiteGraphStore(str(graph_db))
    result = install_knowledge_pack(
        pack.meta, pack.snapshots, repository, graph_store, pack.cheatsheets
    )

    assert result["command_count"] == len(PAGES)
    assert result["pack_version"] == "test.1"
    assert result["cheatsheet_count"] == 1
    assert result["engine"] == "sqlite-cte"

    snapshot = repository.load_snapshot("grep")
    assert snapshot is not None
    assert snapshot.description_zh == "在文件中搜索匹配的模式。"
    assert repository.load_meta()["pack_version"] == "test.1"
    assert repository.list_cheatsheets() == [CHEATSHEET]
    assert repository.load_cheatsheet("logs") == CHEATSHEET
    assert repository.load_cheatsheet("missing") is None

    pipelines = graph_store.pipelines("find")
    assert any("xargs" in pipeline.commands for pipeline in pipelines)
    clusters = {cluster.key for cluster in graph_store.clusters("category")}
    assert "Text Processing" in clusters

    hits = SQLiteSearchIndex(str(knowledge_db)).search("patterns")
    assert [hit.name for hit in hits] == ["grep"]


def test_install_rejects_unknown_schema(tmp_path: Path):
    manifest, corpus_dir = prepare_corpus(tmp_path)
    built = build_pack(manifest, corpus_dir, tmp_path / "pack")
    pack = read_pack(built["pack_dir"])
    pack.meta["schema_version"] = 99
    with pytest.raises(ValueError):
        install_knowledge_pack(
            pack.meta,
            pack.snapshots,
            SQLiteSnapshotRepository(str(tmp_path / "knowledge.db")),
            SQLiteGraphStore(str(tmp_path / "graph.db")),
            pack.cheatsheets,
        )


def test_manifest_category_overrides_are_applied():
    manifest = load_manifest(Path(__file__).resolve().parents[1] / "build" / "manifest.yaml")
    index = manifest_index(manifest)
    assert index["ls"]["category"] == "File Management"
    assert index["cat"]["category"] == "Viewing & Encoding"
    assert index["sort"]["category"] == "Text Processing"
    assert index["xargs"]["category"] == "Processes & Jobs"
    assert index["kill"]["category"] == "Processes & Jobs"
    assert index["cal"]["category"] == "Date & Time"
    assert index["tar"]["category"] == "Archiving & Compression"
    assert len({entry["category"] for entry in index.values()}) >= 8


def test_repository_manifest_is_large_and_complete():
    manifest = load_manifest(Path(__file__).resolve().parents[1] / "build" / "manifest.yaml")
    commands = [
        command
        for package in manifest["packages"].values()
        for command in package["commands"]
    ]
    assert len(commands) >= 110
    assert len(commands) == len(set(commands))
    for expected in ("coreutils", "util-linux", "grep", "sed", "gawk", "findutils", "diffutils"):
        assert expected in manifest["packages"]


def test_curated_usage_fills_synopsis(tmp_path: Path):
    manifest, corpus_dir = prepare_corpus(tmp_path)
    built = build_pack(manifest, corpus_dir, tmp_path / "pack-usage")
    by_name = {snapshot.name: snapshot for snapshot in read_pack(built["pack_dir"]).snapshots}

    assert by_name["grep"].usage == "grep [OPTIONS] PATTERN [FILE...]"
    assert by_name["cmp"].usage == "cmp [OPTION]... FILE1 [FILE2 [SKIP1 [SKIP2]]]"
    assert by_name["ls"].usage == "ls [OPTION]... [FILE]..."
    assert by_name["toola"].usage == ""


def test_extract_tldr_keeps_example_purpose():
    from build.build_pack import extract_tldr

    page = extract_tldr(
        "# cmp\n\n> Compare two files.\n\n"
        "- Output char and line number of the first difference:\n\n"
        "`cmp {{path/to/file1}} {{path/to/file2}}`\n"
    )
    assert page["example_items"] == [
        {
            "command": "cmp {{path/to/file1}} {{path/to/file2}}",
            "description": "Output char and line number of the first difference",
        }
    ]


def test_example_description_translation_fallback():
    from build.build_pack import load_example_descriptions_zh

    mapping = load_example_descriptions_zh()
    assert (
        mapping["Output the byte numbers and values of every difference"]
        == "输出每个差异的字节位置和值"
    )
    assert len(mapping) >= 250
