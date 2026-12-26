"""Build a knowledge pack from a local tldr corpus.

Pipeline: parse tldr pages (English + Chinese) -> CommandSnapshot with
category/family metadata -> full-corpus relation inference -> deterministic
JSONL pack (snapshots.jsonl + meta.json).

Usage:
  python -m build.build_pack --corpus-dir build/corpus --out-dir dist/knowledge-pack-2026.12.1
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import yaml

from build.realize_examples import realize_example
from build.relations_rules import (
    ALTERNATIVE_PAIRS,
    COMPLEMENTARY_PAIRS,
    SIMILAR_MAX_PER_COMMAND,
    SIMILARITY_THRESHOLD,
    STOPWORDS,
)
from knowgraph.domain.models import CommandSnapshot, ExampleDetail

DEFAULT_MANIFEST = Path(__file__).resolve().parent / "manifest.yaml"
DEFAULT_CORPUS_DIR = Path(__file__).resolve().parent / "corpus"
DEFAULT_CHEATSHEETS_DIR = Path(__file__).resolve().parent / "cheatsheets"
DEFAULT_ZH_DESCRIPTIONS = Path(__file__).resolve().parent / "zh_descriptions.yaml"
DEFAULT_USAGE = Path(__file__).resolve().parent / "usage.yaml"
DEFAULT_EXAMPLE_ZH = Path(__file__).resolve().parent / "example_descriptions_zh.yaml"
DEFAULT_OUT_ROOT = Path(__file__).resolve().parents[1] / "dist"

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def load_manifest(path: str | Path = DEFAULT_MANIFEST) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _clean_example_description(text: str) -> str:
    return text.strip().rstrip(":：").strip()


def extract_tldr(text: str) -> dict:
    """Extract name, description and example prototypes/descriptions from a tldr page."""
    name = ""
    description_parts: list[str] = []
    example_items: list[dict] = []
    pending = ""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("# ") and not name:
            name = line[2:].strip()
        elif line.startswith(">"):
            description_parts.append(line[1:].strip())
        elif line.startswith("- "):
            pending = _clean_example_description(line[2:])
        elif line.startswith("`") and line.endswith("`") and len(line) > 2:
            example_items.append(
                {"command": line.strip("`").strip(), "description": pending}
            )
            pending = ""
    return {
        "name": name,
        "description": " ".join(part for part in description_parts if part),
        "examples": [item["command"] for item in example_items],
        "example_items": example_items,
    }


def _first_sentence(text: str) -> str:
    parts = re.split(r"(?<=[.!?。！？])\s+", text.strip(), maxsplit=1)
    return parts[0][:200] if parts else ""


def manifest_index(manifest: dict) -> dict:
    index = {}
    for package_name, package in manifest["packages"].items():
        overrides = package.get("overrides") or {}
        for command in package["commands"]:
            command = command if isinstance(command, str) else str(command).lower()
            index[command] = {
                "package": package_name,
                "category": overrides.get(command, package.get("category", "Uncategorized")),
            }
    return index


def load_cheatsheets(cheatsheets_dir: str | Path) -> list[dict]:
    directory = Path(cheatsheets_dir)
    if not directory.is_dir():
        return []
    sheets: list[dict] = []
    seen: set[str] = set()
    for path in sorted(directory.glob("*.yaml")):
        sheet = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(sheet, dict):
            raise ValueError(f"invalid cheatsheet file: {path}")
        slug = str(sheet.get("slug", "")).strip()
        if not slug:
            raise ValueError(f"cheatsheet without slug: {path}")
        if slug in seen:
            raise ValueError(f"duplicate cheatsheet slug: {slug}")
        if "title" not in sheet or "items" not in sheet:
            raise ValueError(f"cheatsheet missing title/items: {path}")
        seen.add(slug)
        sheets.append(sheet)
    return sorted(sheets, key=lambda item: str(item["slug"]))


def load_zh_descriptions(path: str | Path = DEFAULT_ZH_DESCRIPTIONS) -> dict:
    """Load the curated Chinese description fallback table (zh_descriptions.yaml)."""
    source = Path(path)
    if not source.exists():
        return {}
    data = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    return {str(name): str(text) for name, text in data.items()}


def load_usage(path: str | Path = DEFAULT_USAGE) -> dict:
    """Load the curated SYNOPSIS fallback table (usage.yaml)."""
    source = Path(path)
    if not source.exists():
        return {}
    data = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    return {str(name): str(text) for name, text in data.items()}


def load_example_descriptions_zh(path: str | Path = DEFAULT_EXAMPLE_ZH) -> dict:
    """Load Chinese translations for tldr example descriptions."""
    source = Path(path)
    if not source.exists():
        return {}
    data = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    return {str(original): str(text) for original, text in data.items()}


def build_snapshots(
    manifest: dict,
    corpus_dir: str | Path,
    zh_descriptions: dict | None = None,
    usage_overrides: dict | None = None,
    example_descriptions_zh: dict | None = None,
) -> list[CommandSnapshot]:
    corpus_dir = Path(corpus_dir)
    index = manifest_index(manifest)
    repo = manifest["tldr"]["repo"]
    license_name = manifest["tldr"]["license"]
    family = manifest.get("family", "GNU")
    zh_fallback = zh_descriptions or {}
    usage_fallback = usage_overrides or {}
    example_zh_fallback = (
        example_descriptions_zh
        if example_descriptions_zh is not None
        else load_example_descriptions_zh()
    )
    snapshots: list[CommandSnapshot] = []

    for command in sorted(index):
        en_path = corpus_dir / command / "en.md"
        if not en_path.exists():
            continue
        page = extract_tldr(en_path.read_text(encoding="utf-8"))
        description = page["description"]
        description_zh = ""
        zh_path = corpus_dir / command / "zh.md"
        zh_items: list[dict] = []
        if zh_path.exists():
            zh_page = extract_tldr(zh_path.read_text(encoding="utf-8"))
            description_zh = zh_page["description"]
            zh_items = zh_page["example_items"]
        description_zh = description_zh or zh_fallback.get(command, "")

        example_details: list[ExampleDetail] = []
        seen_examples: set[str] = set()
        for position, item in enumerate(page["example_items"]):
            realized = realize_example(item["command"])
            if not realized or realized in seen_examples:
                continue
            seen_examples.add(realized)
            zh_item = zh_items[position] if position < len(zh_items) else {}
            example_details.append(
                ExampleDetail(
                    template=item["command"],
                    template_zh=zh_item.get("command", ""),
                    description=item.get("description", ""),
                    description_zh=zh_item.get("description", "")
                    or example_zh_fallback.get(item.get("description", ""), ""),
                    command=realized,
                )
            )

        snapshots.append(
            CommandSnapshot(
                name=command,
                summary=_first_sentence(description),
                description=description,
                description_zh=description_zh,
                usage=usage_fallback.get(command, ""),
                parameters=[],
                examples=[detail.command for detail in example_details],
                example_details=example_details,
                category=index[command]["category"],
                family=family,
                source_url=f"{repo}/blob/main/pages/common/{command}.md",
                license=license_name,
            )
        )
    return snapshots


def _tokens(snapshot: CommandSnapshot) -> set[str]:
    text = re.sub(r"https?://\S+", " ", snapshot.description.lower())
    words = _TOKEN_RE.findall(text)
    return {word for word in words if word not in STOPWORDS and len(word) > 1}


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def infer_relations(snapshots: list[CommandSnapshot]) -> dict[str, dict[str, list[str]]]:
    names = [snapshot.name for snapshot in snapshots]
    name_set = set(names)
    relations: dict[str, dict[str, list[str]]] = {name: {} for name in names}

    token_sets = {snapshot.name: _tokens(snapshot) for snapshot in snapshots}
    candidates: dict[str, list[tuple[float, str]]] = {name: [] for name in names}
    for index, left in enumerate(names):
        for right in names[index + 1 :]:
            score = _jaccard(token_sets[left], token_sets[right])
            if score >= SIMILARITY_THRESHOLD:
                candidates[left].append((score, right))
                candidates[right].append((score, left))

    similar_edges: set[tuple[str, str]] = set()
    for name in names:
        ranked = sorted(candidates[name], key=lambda item: (-item[0], item[1]))
        for _score, other in ranked[:SIMILAR_MAX_PER_COMMAND]:
            similar_edges.add((name, other))
    for left, right in list(similar_edges):
        similar_edges.add((right, left))

    for left, right in sorted(similar_edges):
        relations[left].setdefault("similar", []).append(right)

    complementary: set[tuple[str, str]] = set()
    for left, right in COMPLEMENTARY_PAIRS:
        if left in name_set and right in name_set and left != right:
            complementary.add((left, right))
    for left, right in sorted(complementary):
        relations[left].setdefault("complementary", []).append(right)

    alternative: set[tuple[str, str]] = set()
    for left, right in ALTERNATIVE_PAIRS:
        if left in name_set and right in name_set and left != right:
            alternative.add((left, right))
            alternative.add((right, left))
    for left, right in sorted(alternative):
        relations[left].setdefault("alternative", []).append(right)

    for name in relations:
        for relation_type in relations[name]:
            relations[name][relation_type] = sorted(set(relations[name][relation_type]))
    return {name: {key: value for key, value in mapping.items() if value} for name, mapping in relations.items()}


def _corpus_hash(corpus_dir: Path) -> str:
    lock_path = corpus_dir / "lock.json"
    if lock_path.exists():
        return hashlib.sha256(lock_path.read_bytes()).hexdigest()
    digest = hashlib.sha256()
    for path in sorted(corpus_dir.rglob("*.md")):
        digest.update(path.relative_to(corpus_dir).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def write_pack(
    out_dir: str | Path,
    snapshots: list[CommandSnapshot],
    meta: dict,
    cheatsheets: list[dict] | None = None,
) -> dict:
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    ordered = sorted(snapshots, key=lambda snapshot: snapshot.name)
    lines = [
        json.dumps(snapshot.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        for snapshot in ordered
    ]
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    (out_path / "snapshots.jsonl").write_bytes(payload)

    cheatsheet_list = sorted(cheatsheets or [], key=lambda item: str(item.get("slug", "")))
    cheatsheet_payload = (
        json.dumps(cheatsheet_list, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")
    (out_path / "cheatsheets.json").write_bytes(cheatsheet_payload)

    digest = hashlib.sha256()
    digest.update(payload)
    digest.update(b"\x00")
    digest.update(cheatsheet_payload)

    final_meta = dict(meta)
    final_meta["command_count"] = len(ordered)
    final_meta["cheatsheet_count"] = len(cheatsheet_list)
    final_meta["content_hash"] = digest.hexdigest()
    (out_path / "meta.json").write_text(
        json.dumps(final_meta, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return final_meta


def build_pack(
    manifest: dict,
    corpus_dir: str | Path,
    out_dir: str | Path | None = None,
    cheatsheets_dir: str | Path | None = None,
    zh_descriptions: dict | None = None,
    usage_overrides: dict | None = None,
    example_descriptions_zh: dict | None = None,
) -> dict:
    if zh_descriptions is None:
        zh_descriptions = load_zh_descriptions()
    if usage_overrides is None:
        usage_overrides = load_usage()
    snapshots = build_snapshots(
        manifest,
        corpus_dir,
        zh_descriptions,
        usage_overrides,
        example_descriptions_zh,
    )
    relations = infer_relations(snapshots)
    for snapshot in snapshots:
        snapshot.relations = relations.get(snapshot.name, {})
        snapshot.pack_version = manifest.get("pack_version", "")

    cheatsheets = load_cheatsheets(cheatsheets_dir or DEFAULT_CHEATSHEETS_DIR)
    pack_version = manifest.get("pack_version", "dev")
    out_path = Path(out_dir) if out_dir else DEFAULT_OUT_ROOT / f"knowledge-pack-{pack_version}"
    meta = {
        "pack_version": pack_version,
        "schema_version": manifest.get("schema_version", 1),
        "family": manifest.get("family", "GNU"),
        "corpus_hash": _corpus_hash(Path(corpus_dir)),
        "tldr_repo": manifest["tldr"]["repo"],
        "tldr_license": manifest["tldr"]["license"],
    }
    final_meta = write_pack(out_path, snapshots, meta, cheatsheets)
    return {"pack_dir": str(out_path), "meta": final_meta}


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Build a knowGraph knowledge pack from a tldr corpus.")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--corpus-dir", default=str(DEFAULT_CORPUS_DIR))
    parser.add_argument("--cheatsheets-dir", default=str(DEFAULT_CHEATSHEETS_DIR))
    parser.add_argument("--out-dir", help="Output pack directory (default: dist/knowledge-pack-<version>)")
    args = parser.parse_args()

    manifest = load_manifest(args.manifest)
    result = build_pack(manifest, args.corpus_dir, args.out_dir, args.cheatsheets_dir)
    print(
        json.dumps(
            {
                "pack_dir": result["pack_dir"],
                "commands": result["meta"]["command_count"],
                "content_hash": result["meta"]["content_hash"],
                "corpus_hash": result["meta"]["corpus_hash"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
