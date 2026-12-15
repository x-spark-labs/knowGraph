"""Fetch tldr pages for the manifest commands into a local corpus directory.

Usage:
  python -m build.fetch_corpus --tldr-dir /path/to/tldr-clone
  python -m build.fetch_corpus --clone /tmp/tldr --corpus-dir build/corpus

The corpus layout is deterministic:

  build/corpus/<command>/en.md   (English tldr page, when available)
  build/corpus/<command>/zh.md   (Chinese tldr page, when available)
  build/corpus/lock.json         (per-file sha256, command list, totals)
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import yaml

DEFAULT_MANIFEST = Path(__file__).resolve().parent / "manifest.yaml"
DEFAULT_CORPUS_DIR = Path(__file__).resolve().parent / "corpus"


def load_manifest(path: str | Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def manifest_commands(manifest: dict) -> list[str]:
    commands: list[str] = []
    for package in manifest["packages"].values():
        for name in package["commands"]:
            name = name if isinstance(name, str) else str(name).lower()
            if name not in commands:
                commands.append(name)
    return commands


def clone_tldr(target: Path) -> None:
    repo = manifest_repo()
    subprocess.run(
        ["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", repo, str(target)],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(target), "sparse-checkout", "set", "pages/common", "pages.zh/common"],
        check=True,
    )


def manifest_repo(manifest_path: str | Path = DEFAULT_MANIFEST) -> str:
    return load_manifest(manifest_path)["tldr"]["repo"]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(manifest: dict, tldr_dir: str | Path, corpus_dir: str | Path) -> dict:
    tldr_dir = Path(tldr_dir)
    corpus_dir = Path(corpus_dir)
    corpus_dir.mkdir(parents=True, exist_ok=True)
    pages_en = tldr_dir / manifest["tldr"]["pages_en"]
    pages_zh = tldr_dir / manifest["tldr"]["pages_zh"]

    files: dict[str, str] = {}
    fetched: list[str] = []
    missing: list[str] = []

    for command in manifest_commands(manifest):
        source_en = pages_en / f"{command}.md"
        if not source_en.exists():
            missing.append(command)
            continue
        target_dir = corpus_dir / command
        target_dir.mkdir(parents=True, exist_ok=True)
        en_target = target_dir / "en.md"
        en_target.write_bytes(source_en.read_bytes())
        files[f"{command}/en.md"] = _sha256(en_target)
        source_zh = pages_zh / f"{command}.md"
        if source_zh.exists():
            zh_target = target_dir / "zh.md"
            zh_target.write_bytes(source_zh.read_bytes())
            files[f"{command}/zh.md"] = _sha256(zh_target)
        fetched.append(command)

    lock = {
        "commands": sorted(fetched),
        "files": dict(sorted(files.items())),
        "missing": sorted(missing),
        "source": manifest["tldr"]["repo"],
    }
    (corpus_dir / "lock.json").write_text(
        json.dumps(lock, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return lock


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Fetch tldr pages into the build corpus.")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--corpus-dir", default=str(DEFAULT_CORPUS_DIR))
    parser.add_argument("--tldr-dir", help="Path to an existing tldr-pages clone")
    parser.add_argument("--clone", help="Clone tldr-pages into this directory first")
    args = parser.parse_args()

    manifest = load_manifest(args.manifest)
    tldr_dir = Path(args.tldr_dir) if args.tldr_dir else None
    if args.clone:
        tldr_dir = Path(args.clone)
        if not tldr_dir.exists():
            clone_tldr(tldr_dir)
    if tldr_dir is None or not tldr_dir.exists():
        raise SystemExit("Provide --tldr-dir or --clone")

    lock = fetch(manifest, tldr_dir, args.corpus_dir)
    print(
        json.dumps(
            {
                "fetched": len(lock["commands"]),
                "missing": len(lock["missing"]),
                "corpus_dir": str(args.corpus_dir),
            },
            ensure_ascii=False,
        )
    )
    if not lock["commands"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
