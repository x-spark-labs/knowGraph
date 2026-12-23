"""Build an optional source deep pack from local C sources.

Corpus layout: build/sources/<command>/ containing the command's .c/.h files
recursively. Output: deep-pack-<version>/source_analysis.jsonl + meta.json,
deterministic for identical sources.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from knowgraph.analysis import CSourceAnalyzer
from knowgraph.domain.models import SourceCommandAnalysis

DEFAULT_SOURCES_DIR = Path(__file__).resolve().parent / "sources"
DEFAULT_OUT_ROOT = Path(__file__).resolve().parents[1] / "dist"
SCHEMA_VERSION = 1
DEFAULT_VERSION = "2026.12.2"


def collect_units(command_dir: Path) -> List[Tuple[str, str]]:
    units: List[Tuple[str, str]] = []
    for path in sorted(command_dir.rglob("*")):
        if path.is_file() and path.suffix in {".c", ".h"}:
            units.append((str(path), path.read_text(encoding="utf-8", errors="replace")))
    return units


def _source_hash(sources_dir: Path) -> str:
    digest = hashlib.sha256()
    for command_dir in sorted(
        path for path in sources_dir.iterdir() if path.is_dir() and not path.name.startswith(".")
    ):
        for path in sorted(command_dir.rglob("*")):
            if path.is_file() and path.suffix in {".c", ".h"}:
                digest.update(path.relative_to(sources_dir).as_posix().encode("utf-8"))
                digest.update(path.read_bytes())
    return digest.hexdigest()


def build_deep_pack(
    sources_dir: str | Path,
    out_dir: str | Path | None = None,
    version: str = DEFAULT_VERSION,
    commands: Optional[Sequence[str]] = None,
) -> dict:
    sources_path = Path(sources_dir)
    project_root = Path(__file__).resolve().parents[1]
    analyzer = CSourceAnalyzer()
    wanted = set(commands) if commands else None

    entries: List[SourceCommandAnalysis] = []
    for command_dir in sorted(
        path for path in sources_path.iterdir() if path.is_dir() and not path.name.startswith(".")
    ):
        name = command_dir.name
        if wanted is not None and name not in wanted:
            continue
        units = collect_units(command_dir)
        if not units:
            continue
        display_units: List[Tuple[str, str]] = []
        for path, text in units:
            try:
                display_units.append((Path(path).resolve().relative_to(project_root).as_posix(), text))
            except ValueError:
                display_units.append((path, text))
        analysis = analyzer.analyze_sources(display_units, command_name=name)
        for function in analysis.primary_functions + analysis.secondary_functions:
            function.body = ""
        entries.append(analysis)
    entries.sort(key=lambda entry: entry.command_name)

    lines = [
        json.dumps(entry.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        for entry in entries
    ]
    payload = ("\n".join(lines) + "\n").encode("utf-8")

    out_path = Path(out_dir) if out_dir else DEFAULT_OUT_ROOT / f"deep-pack-{version}"
    out_path.mkdir(parents=True, exist_ok=True)
    (out_path / "source_analysis.jsonl").write_bytes(payload)

    meta = {
        "pack_version": version,
        "schema_version": SCHEMA_VERSION,
        "format": "deep-source-analysis",
        "command_count": len(entries),
        "content_hash": hashlib.sha256(payload).hexdigest(),
        "source_hash": _source_hash(sources_path),
    }
    (out_path / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    return {"pack_dir": str(out_path), "meta": meta}


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Build a source deep pack from local C sources.")
    parser.add_argument("--sources-dir", default=str(DEFAULT_SOURCES_DIR))
    parser.add_argument("--out-dir", help="Output directory (default: dist/deep-pack-<version>)")
    parser.add_argument("--version", default=DEFAULT_VERSION)
    parser.add_argument("--commands", nargs="*", help="Only build these commands")
    args = parser.parse_args()

    result = build_deep_pack(args.sources_dir, args.out_dir, args.version, args.commands)
    print(
        json.dumps(
            {
                "pack_dir": result["pack_dir"],
                "commands": result["meta"]["command_count"],
                "content_hash": result["meta"]["content_hash"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
