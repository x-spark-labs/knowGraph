import argparse
import json
import logging
import os
import sys
from pathlib import Path

from knowgraph import __version__
from knowgraph.application.deep_pack_install import install_deep_pack
from knowgraph.application.pack_install import install_knowledge_pack
from knowgraph.application.service import CommandProcessingService
from knowgraph.config import PROJECT_ROOT, ensure_neo4j_env, load_env_file
from knowgraph.infrastructure.deep_pack_reader import read_deep_pack
from knowgraph.infrastructure.graph_store_factory import create_graph_store
from knowgraph.infrastructure.legacy_migration import rebuild_from_legacy
from knowgraph.infrastructure.neo4j_exporter import Neo4jExporter
from knowgraph.infrastructure.pack_reader import read_pack
from knowgraph.infrastructure.search_index import SQLiteSearchIndex
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository
from knowgraph.interfaces.http_api import create_app

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

DEFAULT_KNOWLEDGE_DB = "data/knowledge.db"
DEFAULT_LOCAL_DB = "data/local.db"
DEFAULT_GRAPH_DB = "data/graph.db"


def build_service(db_path: str) -> CommandProcessingService:
    load_env_file()

    return CommandProcessingService(
        db_path=db_path,
        neo4j_url=os.getenv("NEO4J_URL"),
        neo4j_username=os.getenv("NEO4J_USERNAME"),
        neo4j_password=os.getenv("NEO4J_PASSWORD"),
        neo4j_database=os.getenv("NEO4J_DATABASE", "neo4j"),
    )


def _default_web_root() -> Path:
    if getattr(sys, "frozen", False):
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return bundle_root / "web"
    frontend_dist = PROJECT_ROOT / "frontend" / "dist"
    if (frontend_dist / "index.html").exists():
        return frontend_dist
    return PROJECT_ROOT / "web"


def run_serve(args) -> None:
    import uvicorn

    web_root = Path(args.web_root) if args.web_root else _default_web_root()

    app = create_app(
        knowledge_db=args.knowledge_db,
        local_db=args.local_db,
        graph_db=args.graph_db,
        web_root=web_root,
        token=args.token,
        allowed_hosts=[f"{args.host}:{args.port}", f"localhost:{args.port}"],
        graph_store=create_graph_store(args.graph_db, args.graph_engine),
    )
    print(f"knowGraph API running at http://{args.host}:{args.port}", flush=True)
    print(f"Session token: {app.state.token}", flush=True)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


def run_search(args) -> None:
    index = SQLiteSearchIndex(args.knowledge_db, args.local_db)
    hits = index.search(args.query, args.limit)
    print(
        json.dumps(
            [{"name": hit.name, "summary": hit.summary, "score": hit.score} for hit in hits],
            ensure_ascii=False,
            indent=2,
        )
    )


def run_show(args) -> None:
    repository = SQLiteSnapshotRepository(args.knowledge_db, args.local_db)
    snapshot = repository.load_snapshot(args.name)
    if snapshot is None:
        raise SystemExit(f"Command not found: {args.name}")
    print(json.dumps(snapshot.model_dump(mode="json"), ensure_ascii=False, indent=2))


def run_graph_rebuild(args) -> None:
    repository = SQLiteSnapshotRepository(args.knowledge_db)
    snapshots = repository.load_all_snapshots()
    store = create_graph_store(args.graph_db, args.graph_engine)
    store.rebuild(snapshots)
    info = store.engine_info()
    info.update({"commands": str(len(snapshots)), "graph_db": args.graph_db})
    print(json.dumps(info, ensure_ascii=False, indent=2))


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


def run_status(args) -> None:
    service = build_service(args.db_path)
    payload = {
        "db_path": args.db_path,
        "commands": service.list_persisted_commands(),
        "neo4j": service.neo4j_status(),
        "knowledge": SQLiteSnapshotRepository(args.knowledge_db).load_meta(),
        "graph": create_graph_store(args.graph_db, args.graph_engine).engine_info(),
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
    graph_store = create_graph_store(args.graph_db, args.graph_engine)
    result = rebuild_from_legacy(
        legacy_db_path=args.legacy_db,
        knowledge_db_path=args.knowledge_db,
        graph_store=graph_store,
    )
    result["graph_db"] = args.graph_db
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_pack_install(args) -> None:
    pack = read_pack(args.pack_dir)
    result = install_knowledge_pack(
        pack.meta,
        pack.snapshots,
        SQLiteSnapshotRepository(args.knowledge_db),
        create_graph_store(args.graph_db, args.graph_engine),
        pack.cheatsheets,
    )
    result.update({"knowledge_db": args.knowledge_db, "graph_db": args.graph_db})
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_pack_update(args) -> None:
    repository = SQLiteSnapshotRepository(args.knowledge_db)
    previous_version = repository.load_meta().get("pack_version", "")
    pack = read_pack(args.pack_dir)
    result = install_knowledge_pack(
        pack.meta,
        pack.snapshots,
        repository,
        create_graph_store(args.graph_db, args.graph_engine),
        pack.cheatsheets,
    )
    result.update(
        {
            "previous_pack_version": previous_version,
            "knowledge_db": args.knowledge_db,
            "graph_db": args.graph_db,
        }
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_deep_install(args) -> None:
    meta, entries = read_deep_pack(args.pack_dir)
    repository = SQLiteSnapshotRepository(args.knowledge_db)
    result = install_deep_pack(entries, repository)
    result.update(
        {
            "pack_version": meta.get("pack_version", ""),
            "knowledge_db": args.knowledge_db,
        }
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_export_neo4j(args) -> None:
    load_env_file()
    repository = SQLiteSnapshotRepository(args.knowledge_db)
    snapshots = repository.load_all_snapshots()
    exporter = Neo4jExporter(
        url=args.url or os.getenv("NEO4J_URL"),
        username=args.username or os.getenv("NEO4J_USERNAME"),
        password=args.password or os.getenv("NEO4J_PASSWORD"),
        database=args.database or os.getenv("NEO4J_DATABASE", "neo4j"),
    )
    result = exporter.export(snapshots)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("ok"):
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Unified knowGraph runner.")
    parser.add_argument("--version", action="version", version=f"knowGraph {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name, help_text in (
        ("serve", "Run the local FastAPI service"),
        ("web", "Alias for serve (legacy entry)"),
    ):
        serve_command = subparsers.add_parser(name, help=help_text)
        serve_command.add_argument("--host", default="127.0.0.1", help="Bind host")
        serve_command.add_argument("--port", type=int, default=8000, help="Bind port")
        serve_command.add_argument("--knowledge-db", default=DEFAULT_KNOWLEDGE_DB, help="Knowledge database path")
        serve_command.add_argument("--local-db", default=DEFAULT_LOCAL_DB, help="Writable local database path")
        serve_command.add_argument("--graph-db", default=DEFAULT_GRAPH_DB, help="Graph database path")
        serve_command.add_argument(
            "--graph-engine",
            choices=["auto", "sqlite", "kuzu"],
            default=None,
            help="Graph engine (default: KNOWGRAPH_GRAPH_ENGINE or auto)",
        )
        serve_command.add_argument(
            "--token", default=None, help="Fixed session token (default: random per start)"
        )
        serve_command.add_argument(
            "--web-root", default=None, help="Directory containing the built frontend (index.html)"
        )
        serve_command.add_argument("--db-path", help=argparse.SUPPRESS)
        serve_command.set_defaults(func=run_serve)

    search = subparsers.add_parser("search", help="Full-text search over installed snapshots")
    search.add_argument("query", help="Search query")
    search.add_argument("--limit", type=int, default=10, help="Maximum number of hits")
    search.add_argument("--knowledge-db", default=DEFAULT_KNOWLEDGE_DB, help="Knowledge database path")
    search.add_argument("--local-db", default=DEFAULT_LOCAL_DB, help="Writable local database path")
    search.set_defaults(func=run_search)

    show = subparsers.add_parser("show", help="Print a command snapshot as JSON")
    show.add_argument("name", help="Command name")
    show.add_argument("--knowledge-db", default=DEFAULT_KNOWLEDGE_DB, help="Knowledge database path")
    show.add_argument("--local-db", default=DEFAULT_LOCAL_DB, help="Writable local database path")
    show.set_defaults(func=run_show)

    analyze = subparsers.add_parser("analyze", help="Analyze a source file and persist it (legacy)")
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
        help="Collect live data for an installed command and persist it (legacy)",
    )
    ingest_command.add_argument("command_name", help="Installed command name, for example grep")
    ingest_command.add_argument("--category", help="Optional category override")
    ingest_command.add_argument("--related", nargs="*", default=None, help="Optional related commands")
    ingest_command.add_argument("--db-path", default="data/knowgraph.db", help="SQLite database path")
    ingest_command.set_defaults(func=run_ingest_command)

    status = subparsers.add_parser("status", help="Show databases, commands and Neo4j config status")
    status.add_argument("--db-path", default="data/knowgraph.db", help="Legacy SQLite database path")
    status.add_argument("--knowledge-db", default=DEFAULT_KNOWLEDGE_DB, help="Knowledge database path")
    status.add_argument("--graph-db", default=DEFAULT_GRAPH_DB, help="Graph database path")
    status.add_argument(
        "--graph-engine",
        choices=["auto", "sqlite", "kuzu"],
        default=None,
        help="Graph engine (default: KNOWGRAPH_GRAPH_ENGINE or auto)",
    )
    status.set_defaults(func=run_status)

    configure_neo4j = subparsers.add_parser(
        "configure-neo4j",
        help="Create local Neo4j .env connection configuration",
    )
    configure_neo4j.add_argument("--env-path", default=".env", help="Environment file path")
    configure_neo4j.set_defaults(func=run_configure_neo4j)

    sync_neo4j = subparsers.add_parser("sync-neo4j", help="Sync persisted commands to Neo4j (legacy)")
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
    db_rebuild.add_argument("--legacy-db", default="data/knowgraph.db", help="Legacy SQLite database path")
    db_rebuild.add_argument("--knowledge-db", default=DEFAULT_KNOWLEDGE_DB, help="Output knowledge database path")
    db_rebuild.add_argument("--graph-db", default=DEFAULT_GRAPH_DB, help="Output graph database path")
    db_rebuild.add_argument(
        "--graph-engine",
        choices=["auto", "sqlite", "kuzu"],
        default=None,
        help="Graph engine (default: KNOWGRAPH_GRAPH_ENGINE or auto)",
    )
    db_rebuild.set_defaults(func=run_db_rebuild)

    graph = subparsers.add_parser("graph", help="Graph maintenance commands")
    graph_subparsers = graph.add_subparsers(dest="graph_command", required=True)
    graph_rebuild = graph_subparsers.add_parser("rebuild", help="Rebuild graph.db from installed snapshots")
    graph_rebuild.add_argument("--knowledge-db", default=DEFAULT_KNOWLEDGE_DB, help="Knowledge database path")
    graph_rebuild.add_argument("--graph-db", default=DEFAULT_GRAPH_DB, help="Output graph database path")
    graph_rebuild.add_argument(
        "--graph-engine",
        choices=["auto", "sqlite", "kuzu"],
        default=None,
        help="Graph engine (default: KNOWGRAPH_GRAPH_ENGINE or auto)",
    )
    graph_rebuild.set_defaults(func=run_graph_rebuild)

    pack = subparsers.add_parser("pack", help="Knowledge pack commands")
    pack_subparsers = pack.add_subparsers(dest="pack_command", required=True)
    for name, handler, help_text in (
        ("install", run_pack_install, "Install a knowledge pack (meta.json + snapshots.jsonl)"),
        ("update", run_pack_update, "Update an installed knowledge pack"),
    ):
        pack_command = pack_subparsers.add_parser(name, help=help_text)
        pack_command.add_argument("pack_dir", help="Pack directory to install")
        pack_command.add_argument(
            "--knowledge-db", default=DEFAULT_KNOWLEDGE_DB, help="Output knowledge database path"
        )
        pack_command.add_argument(
            "--graph-db", default=DEFAULT_GRAPH_DB, help="Output graph database path"
        )
        pack_command.add_argument(
            "--graph-engine",
            choices=["auto", "sqlite", "kuzu"],
            default=None,
            help="Graph engine (default: KNOWGRAPH_GRAPH_ENGINE or auto)",
        )
        pack_command.set_defaults(func=handler)

    deep = subparsers.add_parser("deep", help="Source deep pack commands")
    deep_subparsers = deep.add_subparsers(dest="deep_command", required=True)
    deep_install = deep_subparsers.add_parser(
        "install", help="Merge a source deep pack into installed snapshots"
    )
    deep_install.add_argument("pack_dir", help="Deep pack directory to install")
    deep_install.add_argument(
        "--knowledge-db", default=DEFAULT_KNOWLEDGE_DB, help="Knowledge database path"
    )
    deep_install.set_defaults(func=run_deep_install)

    export = subparsers.add_parser(
        "export", help="Export installed snapshots to external graph databases"
    )
    export_subparsers = export.add_subparsers(dest="export_target", required=True)
    export_neo4j = export_subparsers.add_parser(
        "neo4j", help="Export snapshots to Neo4j over its HTTP API"
    )
    export_neo4j.add_argument(
        "--knowledge-db", default=DEFAULT_KNOWLEDGE_DB, help="Knowledge database path"
    )
    export_neo4j.add_argument("--url", help="Neo4j HTTP URL (default: NEO4J_URL)")
    export_neo4j.add_argument("--username", help="Neo4j username (default: NEO4J_USERNAME)")
    export_neo4j.add_argument("--password", help="Neo4j password (default: NEO4J_PASSWORD)")
    export_neo4j.add_argument("--database", help="Neo4j database (default: NEO4J_DATABASE or neo4j)")
    export_neo4j.set_defaults(func=run_export_neo4j)

    args = parser.parse_args()
    if args.command == "sync-neo4j" and not args.all and not args.command_names:
        parser.error("sync-neo4j requires command names or --all")
    args.func(args)


if __name__ == "__main__":
    main()
