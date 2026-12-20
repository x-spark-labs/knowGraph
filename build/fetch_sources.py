"""Fetch GNU source tarballs and prepare per-command source directories.

Input: build/source_manifest.yaml (package version, tarball URL, per-command
include patterns). Output: build/sources/<command>/ with the matched .c/.h
files plus build/sources/lock.json recording tarball hashes and files.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tarfile
import time
import urllib.request
from pathlib import Path

import yaml

DEFAULT_MANIFEST = Path(__file__).resolve().parent / "source_manifest.yaml"
DEFAULT_SOURCES_DIR = Path(__file__).resolve().parent / "sources"


def load_manifest(path: str | Path = DEFAULT_MANIFEST) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, target: Path, attempts: int = 3) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".part")
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=120) as response, temporary.open("wb") as out:
                shutil.copyfileobj(response, out)
            temporary.replace(target)
            return
        except Exception:
            if attempt == attempts:
                raise
            time.sleep(1)


def extract(tarball: Path, extract_root: Path) -> Path:
    extract_root.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tarball, "r:xz") as archive:
        members = archive.getmembers()
        top_level = sorted({member.name.split("/", 1)[0] for member in members})
        archive.extractall(extract_root, members=members, filter="data")
    if len(top_level) != 1:
        raise ValueError(f"unexpected tarball layout in {tarball}")
    return extract_root / top_level[0]


def fetch(manifest: dict, sources_dir: str | Path = DEFAULT_SOURCES_DIR) -> dict:
    sources = Path(sources_dir)
    cache = sources / ".cache"
    cache.mkdir(parents=True, exist_ok=True)
    lock = {"tarballs": {}, "commands": {}}

    for package_name, package in sorted(manifest["packages"].items()):
        version = package["version"]
        tarball = cache / f"{package_name}-{version}.tar.xz"
        if not tarball.exists():
            download(package["url"], tarball)
        lock["tarballs"][package_name] = {
            "version": version,
            "url": package["url"],
            "sha256": _sha256(tarball),
        }

        root = extract(tarball, cache / f"extract-{package_name}-{version}")
        for command, patterns in sorted(package["commands"].items()):
            target_dir = sources / command
            if target_dir.exists():
                shutil.rmtree(target_dir)
            copied: list[str] = []
            for pattern in patterns:
                for path in sorted(root.glob(pattern)):
                    if not path.is_file():
                        continue
                    relative = path.relative_to(root)
                    destination = target_dir / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, destination)
                    copied.append(relative.as_posix())
            lock["commands"][command] = {
                "package": package_name,
                "files": sorted(set(copied)),
            }

    (sources / "lock.json").write_text(
        json.dumps(lock, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return lock


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Fetch GNU source tarballs into build/sources.")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--sources-dir", default=str(DEFAULT_SOURCES_DIR))
    args = parser.parse_args()

    manifest = load_manifest(args.manifest)
    lock = fetch(manifest, args.sources_dir)
    print(
        json.dumps(
            {
                "packages": len(lock["tarballs"]),
                "commands": len(lock["commands"]),
                "sources_dir": str(args.sources_dir),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
