import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.common import load_env_file

from core.command_engine.services import CommandProcessingService


def main() -> None:
    load_env_file()
    parser = argparse.ArgumentParser(
        description="Analyze a Linux command source file, persist the result, and print the graph document."
    )
    parser.add_argument("source_file", help="Path to a C source file, for example ../python-main/KnowEvent/data/codes/grep.c")
    parser.add_argument("--man-file", help="Optional path to a man-page text file")
    parser.add_argument("--tldr-file", help="Optional path to a TLDR page text file")
    parser.add_argument("--category", help="Optional category override")
    parser.add_argument(
        "--related",
        nargs="*",
        default=None,
        help="Optional related commands, for example --related find sed awk",
    )
    parser.add_argument(
        "--db-path",
        default="data/knowgraph.db",
        help="SQLite database path, default: data/knowgraph.db",
    )
    args = parser.parse_args()

    source_path = Path(args.source_file)
    if not source_path.exists():
        raise SystemExit(f"Source file not found: {source_path}")

    man_content = Path(args.man_file).read_text(encoding="utf-8") if args.man_file else ""
    tldr_content = Path(args.tldr_file).read_text(encoding="utf-8") if args.tldr_file else ""

    service = CommandProcessingService(db_path=args.db_path)
    document = service.ingest_source_file(
        source_file=str(source_path),
        man_content=man_content,
        tldr_content=tldr_content,
        category=args.category,
        related_commands=args.related,
    )

    persisted = service.get_persisted_graph_document(document.command.name)
    if persisted is None:
        raise SystemExit("Failed to reload persisted graph document")

    print(json.dumps(persisted.model_dump(), ensure_ascii=False, indent=2))
    print()
    print(f"Saved to SQLite: {args.db_path}")
    print(f"Known commands: {', '.join(service.list_persisted_commands())}")


if __name__ == "__main__":
    main()
