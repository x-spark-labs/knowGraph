"""Build a standalone desktop binary with PyInstaller (run from the repo root).

Usage:
  cd frontend && npm run build && cd ..
  python packaging/build_binary.py

Output: dist/installer/knowgraph/ (onedir bundle with the built frontend
embedded as the `web` data directory).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    frontend_dist = ROOT / "frontend" / "dist"
    if not (frontend_dist / "index.html").exists():
        raise SystemExit("frontend/dist missing: run `npm run build` in frontend/ first")

    separator = ";" if os.name == "nt" else ":"
    installer_root = ROOT / "dist" / "installer"
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        "knowgraph",
        "--paths",
        str(ROOT),
        "--add-data",
        f"{frontend_dist}{separator}web",
        "--collect-all",
        "kuzu",
        "--collect-all",
        "tree_sitter",
        "--collect-all",
        "tree_sitter_c",
        "--hidden-import",
        "uvicorn.logging",
        "--hidden-import",
        "uvicorn.loops.auto",
        "--hidden-import",
        "uvicorn.protocols.http.auto",
        "--hidden-import",
        "uvicorn.lifespan.on",
        "--distpath",
        str(installer_root),
        "--workpath",
        str(ROOT / "dist" / "installer-build"),
        "--specpath",
        str(ROOT / "dist" / "installer-build"),
        str(ROOT / "packaging" / "entry.py"),
    ]
    subprocess.run(args, check=True)
    binary = installer_root / "knowgraph" / ("knowgraph.exe" if os.name == "nt" else "knowgraph")
    print(f"Built: {binary}")


if __name__ == "__main__":
    main()
