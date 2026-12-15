import argparse
import json
import logging
import os
from pathlib import Path

from knowgraph.application.pack_install import install_knowledge_pack
from knowgraph.application.service import CommandProcessingService
from knowgraph.config import PROJECT_ROOT, ensure_neo4j_env, load_env_file
from knowgraph.infrastructure.legacy_migration import rebuild_from_legacy
from knowgraph.infrastructure.pack_reader import read_pack
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository
from knowgraph.infrastructure.sqlite_graph_store import SQLiteGraphStore
from knowgraph.interfaces.http_api import serve

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")


def build_service(db_path: str) -> CommandProcessingService:
    load_env_file()

    return CommandProcessingService(
        db_path=db_path,
        neo4j_url=os.getenv("NEO4J_URL"),
        neo4j_username=os.getenv("NEO4J_USERNAME"),
        neo4j_password=os.getenv("NEO4J_PASSWORD"),
        neo4j_database=os.getenv("NEO4J_DATABASE", "neo4j"),
    )


def run_analyze(args) -> None:
    service = build_service(args.db_path)
    source_path = Path(args.source_file)
    if not source_path.exists():
        raise SystemExit(f"Source file not found: {source_path}")

    man_content = Path(args.man_file).read_text(encoding="utf-8") if args.man_file else ""
    tldr_content = Path(args.tldr_file).read_text(encoding="utf-8") if args.tldr_file else ""
    related = args.related

    if args.live_command_data:
        live_data = service.live_collector.collect(args.command_name or source_path.stem)
        man_content = man_content or live_data.man_content
        tldr_content = tldr_content or live_data.tldr_content
        related = related or live_data.related_commands

    document = service.ingest_source_file(
        source_file=str(source_path),
        man_content=man_content,
        tldr_content=tldr_content,
        category=args.category,
        related_commands=related,
    )
    persisted = service.get_persisted_graph_document(document.command.name)
    print(json.dumps(persisted.model_dump() if persisted else document.model_dump(), ensure_ascii=False, indent=2))
    print()
    print(f"Saved to SQLite: {args.db_path}")
    print(f"Known commands: {', '.join(service.list_persisted_commands())}")


def run_ingest_command(args) -> None:
    service = build_service(args.db_path)
    document = service.ingest_live_command(
        args.command_name,
        category=args.category,
        related_commands=args.related,
    )
    persisted = service.get_persisted_graph_document(document.command.name)
    print(json.dumps(persisted.model_dump() if persisted else document.model_dump(), ensure_ascii=False, indent=2))
    print()
    print(f"Saved live command data to SQLite: {args.db_path}")
    print(f"Known commands: {', '.join(service.list_persisted_commands())}")


def run_web(args) -> None:
    serve(build_service(args.db_path), PROJECT_ROOT / "web", args.host, args.port)


def run_status(args) -> None:
    service = build_service(args.db_path)
    payload = {
        "db_path": args.db_path,
        "commands": service.list_persisted_commands(),
        "neo4j": service.neo4j_status(),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def run_configure_neo4j(args) -> None:
    env = ensure_neo4j_env(args.env_path)
    payload = {
        "env_path": args.env_path,
        "neo4j": {
            "url": env["NEO4J_URL"],
            "username": env["NEO4J_USERNAME"],
            "database": env["NEO4J_DATABASE"],
        },
        "note": "Install and start Neo4j locally, then open NEO4J_URL from the web UI.",
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def run_sync_neo4j(args) -> None:
    service = build_service(args.db_path)
    commands = service.list_persisted_commands() if args.all else args.command_names
    results = {command: service.sync_command_to_neo4j(command) for command in commands}
    ok = all(result.get("ok") for result in results.values())
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if not ok:
        raise SystemExit(1)


def run_db_rebuild(args) -> None:
    result = rebuild_from_legacy(
        legacy_db_path=args.legacy_db,
        knowledge_db_path=args.knowledge_db,
        graph_db_path=args.graph_db,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_pack_install(args) -> None:
    meta, snapshots = read_pack(args.pack_dir)
    result = install_knowledge_pack(
        meta,
        snapshots,
        SQLiteSnapshotRepository(args.knowledge_db),
        SQLiteGraphStore(args.graph_db),
    )
    result.update({"knowledge_db": args.knowledge_db, "graph_db": args.graph_db})
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_pack_update(args) -> None:
    repository = SQLiteSnapshotRepository(args.knowledge_db)
    previous_version = repository.load_meta().get("pack_version", "")
    meta, snapshots = read_pack(args.pack_dir)
    result = install_knowledge_pack(meta, snapshots, repository, SQLiteGraphStore(args.graph_db))
    result.update(
        {
            "previous_pack_version": previous_version,
            "knowledge_db": args.knowledge_db,
            "graph_db": args.graph_db,
        }
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Unified knowGraph runner.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="Analyze a source file and persist it")
    analyze.add_argument("source_file", help="Path to a C source file")
    analyze.add_argument("--man-file", help="Optional path to a man-page text file")
    analyze.add_argument("--tldr-file", help="Optional path to a TLDR page text file")
    analyze.add_argument(
        "--live-command-data",
        action="store_true",
        help="Collect man/tldr/related metadata from the current system when files are not provided",
    )
    analyze.add_argument("--command-name", help="Installed command name for --live-command-data")
    analyze.add_argument("--category", help="Optional category override")
    analyze.add_argument("--related", nargs="*", default=None, help="Optional related commands")
    analyze.add_argument("--db-path", default="data/knowgraph.db", help="SQLite database path")
    analyze.set_defaults(func=run_analyze)

    ingest_command = subparsers.add_parser(
        "ingest-command",
        help="Collect live data for an installed command and persist it",
    )
    ingest_command.add_argument("command_name", help="Installed command name, for example grep")
    ingest_command.add_argument("--category", help="Optional category override")
    ingest_command.add_argument("--related", nargs="*", default=None, help="Optional related commands")
    ingest_command.add_argument("--db-path", default="data/knowgraph.db", help="SQLite database path")
    ingest_command.set_defaults(func=run_ingest_command)

    web = subparsers.add_parser("web", help="Run the local web demo")
    web.add_argument("--db-path", default="data/knowgraph.db", help="SQLite database path")
    web.add_argument("--host", default="127.0.0.1", help="Bind host")
    web.add_argument("--port", type=int, default=8000, help="Bind port")
    web.set_defaults(func=run_web)

    status = subparsers.add_parser("status", help="Show persisted commands and Neo4j config status")
    status.add_argument("--db-path", default="data/knowgraph.db", help="SQLite database path")
    status.set_defaults(func=run_status)

    configure_neo4j = subparsers.add_parser(
        "configure-neo4j",
        help="Create local Neo4j .env connection configuration",
    )
    configure_neo4j.add_argument("--env-path", default=".env", help="Environment file path")
    configure_neo4j.set_defaults(func=run_configure_neo4j)

    sync_neo4j = subparsers.add_parser("sync-neo4j", help="Sync persisted commands to Neo4j")
    sync_neo4j.add_argument("command_names", nargs="*", help="Command names to sync")
    sync_neo4j.add_argument("--all", action="store_true", help="Sync every persisted command")
    sync_neo4j.add_argument("--db-path", default="data/knowgraph.db", help="SQLite database path")
    sync_neo4j.set_defaults(func=run_sync_neo4j)

    db = subparsers.add_parser("db", help="Database maintenance commands")
    db_subparsers = db.add_subparsers(dest="db_command", required=True)
    db_rebuild = db_subparsers.add_parser(
        "rebuild",
        help="Rebuild knowledge.db and graph.db from the legacy database",
    )
    db_rebuild.add_argument(
        "--legacy-db", default="data/knowgraph.db", help="Legacy SQLite database path"
    )
    db_rebuild.add_argument(
        "--knowledge-db", default="data/knowledge.db", help="Output knowledge database path"
    )
    db_rebuild.add_argument(
        "--graph-db", default="data/graph.db", help="Output graph database path"
    )
    db_rebuild.set_defaults(func=run_db_rebuild)

    pack = subparsers.add_parser("pack", help="Knowledge pack commands")
    pack_subparsers = pack.add_subparsers(dest="pack_command", required=True)
    for name, handler, help_text in (
        ("install", run_pack_install, "Install a knowledge pack (meta.json + snapshots.jsonl)"),
        ("update", run_pack_update, "Update an installed knowledge pack"),
    ):
        pack_command = pack_subparsers.add_parser(name, help=help_text)
        pack_command.add_argument("pack_dir", help="Pack directory to install")
        pack_command.add_argument(
            "--knowledge-db", default="data/knowledge.db", help="Output knowledge database path"
        )
        pack_command.add_argument(
            "--graph-db", default="data/graph.db", help="Output graph database path"
        )
        pack_command.set_defaults(func=handler)

    args = parser.parse_args()
    if args.command == "sync-neo4j" and not args.all and not args.command_names:
        parser.error("sync-neo4j requires command names or --all")
    args.func(args)


if __name__ == "__main__":
    main()
