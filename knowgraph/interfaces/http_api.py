"""FastAPI application for the local knowGraph service.

Security baseline: session token on every /api route, Host and Origin
validation, side effects only on POST, bound to localhost by default.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import asdict
from pathlib import Path
from typing import List, Literal, Optional
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from knowgraph import __version__
from knowgraph.analysis.c_source_analyzer import SOURCE_SUFFIXES, CSourceAnalyzer
from knowgraph.application.ports import CommandDataCollector, GraphStore
from knowgraph.application.refresh import refresh_local_snapshot
from knowgraph.application.source_export import export_source_analysis
from knowgraph.domain.models import SourceCommandAnalysis
from knowgraph.infrastructure.live_collector import LiveCommandCollector
from knowgraph.infrastructure.search_index import SQLiteSearchIndex
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository
from knowgraph.infrastructure.sqlite_graph_store import SQLiteGraphStore

MAX_IMPORT_FILES = 64
MAX_IMPORT_BYTES = 5 * 1024 * 1024


class ImportFile(BaseModel):
    path: str
    content: str


class SourceImportRequest(BaseModel):
    files: List[ImportFile] = Field(min_length=1, max_length=MAX_IMPORT_FILES)
    command_name: str = ""


class SourceExportRequest(BaseModel):
    format: Literal["markdown", "txt", "docx", "json"] = "markdown"
    lang: Literal["zh", "en"] = "zh"
    filename: str = ""
    command: Optional[str] = None
    analysis: Optional[SourceCommandAnalysis] = None


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def create_app(
    knowledge_db: str,
    local_db: Optional[str] = None,
    graph_db: Optional[str] = None,
    web_root: Optional[Path] = None,
    token: Optional[str] = None,
    allowed_hosts: Optional[List[str]] = None,
    collector: Optional[CommandDataCollector] = None,
    graph_store: Optional[GraphStore] = None,
) -> FastAPI:
    session_token = token or secrets.token_urlsafe(24)
    repository = SQLiteSnapshotRepository(knowledge_db, local_db)
    search_index = SQLiteSearchIndex(knowledge_db, local_db)
    graph_store = graph_store or SQLiteGraphStore(
        graph_db or str(Path(knowledge_db).with_name("graph.db"))
    )
    live_collector = collector or LiveCommandCollector()
    allowed = {host.lower() for host in allowed_hosts} if allowed_hosts else None

    app = FastAPI(title="knowGraph", version=__version__)
    app.state.token = session_token

    @app.middleware("http")
    async def validate_host_and_origin(request: Request, call_next):
        if allowed is not None:
            host = request.headers.get("host", "").lower()
            if host and host not in allowed:
                return JSONResponse(
                    status_code=400,
                    content={"error": {"code": "invalid_host", "message": f"host not allowed: {host}"}},
                )
            origin = request.headers.get("origin")
            if origin:
                origin_host = urlsplit(origin).netloc.lower()
                if origin_host not in allowed:
                    return JSONResponse(
                        status_code=403,
                        content={
                            "error": {
                                "code": "invalid_origin",
                                "message": f"origin not allowed: {origin_host}",
                            }
                        },
                    )
        return await call_next(request)

    @app.exception_handler(HTTPException)
    async def _http_error(_request: Request, exc: HTTPException):
        detail = exc.detail
        if isinstance(detail, dict) and "code" in detail:
            payload = {"error": detail}
        else:
            payload = {"error": {"code": "http_error", "message": str(detail)}}
        return JSONResponse(status_code=exc.status_code, content=payload)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "validation_error", "message": str(exc.errors())}},
        )

    def require_token(
        x_knowgraph_token: Optional[str] = Header(default=None),
        authorization: Optional[str] = Header(default=None),
    ) -> None:
        supplied = x_knowgraph_token or ""
        if not supplied and authorization and authorization.lower().startswith("bearer "):
            supplied = authorization[7:].strip()
        if not supplied or not secrets.compare_digest(supplied, session_token):
            raise _error(401, "unauthorized", "missing or invalid session token")

    router = APIRouter(prefix="/api", dependencies=[Depends(require_token)])

    @router.get("/meta")
    def meta() -> dict:
        return {
            "name": "knowGraph",
            "version": __version__,
            "pack": repository.load_meta(),
            "graph": graph_store.engine_info(),
            "token_required": True,
        }

    @router.get("/commands")
    def list_commands() -> dict:
        return {"commands": repository.list_commands()}

    @router.get("/commands/{name}")
    def get_command(name: str) -> dict:
        snapshot = repository.load_snapshot(name)
        if snapshot is None:
            raise _error(404, "command_not_found", name)
        return snapshot.model_dump(mode="json")

    @router.get("/source/commands")
    def source_commands() -> dict:
        return {"commands": repository.list_source_commands()}

    @router.post("/import/analyze")
    def import_analyze(request: SourceImportRequest) -> dict:
        units = []
        total = 0
        for item in request.files:
            name = Path(item.path).name or "source.c"
            if Path(name).suffix.lower() not in SOURCE_SUFFIXES:
                raise _error(400, "unsupported_file", f"unsupported source file: {name}")
            total += len(item.content.encode("utf-8", errors="ignore"))
            if total > MAX_IMPORT_BYTES:
                raise _error(413, "import_too_large", f"source files exceed {MAX_IMPORT_BYTES} bytes")
            units.append((name, item.content))
        requested_name = request.command_name.strip()
        command_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", requested_name) if requested_name else ""
        try:
            analysis = CSourceAnalyzer().analyze_sources(units, command_name=command_name)
        except RuntimeError as exc:
            raise _error(400, "source_analysis_unavailable", str(exc)) from exc
        return analysis.model_dump(mode="json")

    @router.post("/export")
    def export_analysis(request: SourceExportRequest) -> Response:
        analysis = request.analysis
        if analysis is None and request.command:
            snapshot = repository.load_snapshot(request.command)
            if snapshot is None:
                raise _error(404, "command_not_found", request.command)
            analysis = snapshot.source_analysis
            if analysis is None:
                raise _error(404, "source_analysis_missing", request.command)
        if analysis is None:
            raise _error(400, "missing_analysis", "provide analysis or command")
        result = export_source_analysis(
            analysis, request.format, request.lang, filename=request.filename
        )
        suffix = Path(result.filename).suffix
        ascii_stem = (
            Path(result.filename)
            .stem.encode("ascii", "ignore")
            .decode("ascii")
            .strip(" ._-")
            or "export"
        )
        fallback = f"{ascii_stem}{suffix}"
        disposition = (
            f"attachment; filename=\"{fallback}\"; "
            f"filename*=UTF-8''{quote(result.filename, safe='')}"
        )
        return Response(
            content=result.content,
            media_type=result.media_type,
            headers={"Content-Disposition": disposition},
        )

    @router.get("/cheatsheets")
    def list_cheatsheets() -> dict:
        return {"cheatsheets": repository.list_cheatsheets()}

    @router.get("/cheatsheets/{slug}")
    def get_cheatsheet(slug: str) -> dict:
        sheet = repository.load_cheatsheet(slug)
        if sheet is None:
            raise _error(404, "cheatsheet_not_found", slug)
        return sheet

    @router.get("/search")
    def search(
        q: str = Query(min_length=1),
        limit: int = Query(default=10, ge=1, le=50),
        scope: str = Query(default="all", pattern="^(all|function|command)$"),
    ) -> dict:
        hits = search_index.search(q, limit, scope)
        return {
            "query": q,
            "hits": [
                {"name": hit.name, "summary": hit.summary, "summary_zh": hit.summary_zh, "score": hit.score}
                for hit in hits
            ],
        }

    @router.get("/suggest")
    def suggest(prefix: str = Query(min_length=1), limit: int = Query(default=10, ge=1, le=50)) -> dict:
        return {"prefix": prefix, "suggestions": search_index.suggest(prefix, limit)}

    @router.get("/graph/neighborhood/{name}")
    def neighborhood(
        name: str,
        depth: int = Query(default=1, ge=1, le=3),
        edge_types: Optional[str] = Query(default=None, description="Comma-separated edge kinds"),
    ) -> dict:
        kinds = [kind.strip() for kind in edge_types.split(",") if kind.strip()] if edge_types else None
        result = graph_store.neighborhood(name, depth=depth, edge_types=kinds)
        if not result.nodes:
            raise _error(404, "command_not_found", name)
        return {"nodes": [asdict(node) for node in result.nodes], "edges": [asdict(edge) for edge in result.edges]}

    @router.get("/commands/{name}/graph")
    def command_graph(name: str, depth: int = Query(default=1, ge=1, le=3)) -> dict:
        result = graph_store.neighborhood(name, depth=depth)
        if not result.nodes:
            raise _error(404, "command_not_found", name)
        return {
            "command": name,
            "nodes": [asdict(node) for node in result.nodes],
            "edges": [asdict(edge) for edge in result.edges],
        }

    @router.get("/graph/path")
    def graph_path(
        source: str = Query(min_length=1),
        target: str = Query(min_length=1),
        max_depth: int = Query(default=4, ge=1, le=6),
    ) -> dict:
        result = graph_store.shortest_path(source, target, max_depth=max_depth)
        payload = asdict(result)
        if not result.found:
            raise _error(404, "path_not_found", f"{source} -> {target}")
        return payload

    @router.get("/graph/pipelines/{name}")
    def graph_pipelines(name: str, limit: int = Query(default=5, ge=1, le=20)) -> dict:
        return {"pipelines": [asdict(pipeline) for pipeline in graph_store.pipelines(name, limit=limit)]}

    @router.get("/graph/alternatives/{name}")
    def graph_alternatives(name: str) -> dict:
        return {"alternatives": [asdict(alternative) for alternative in graph_store.alternatives(name)]}

    @router.get("/graph/clusters")
    def graph_clusters(by: str = Query(default="category", pattern="^(category|family)$")) -> dict:
        return {"clusters": [asdict(cluster) for cluster in graph_store.clusters(by=by)]}

    @router.post("/refresh/{name}")
    def refresh(name: str) -> dict:
        base = repository.load_snapshot(name)
        try:
            snapshot = refresh_local_snapshot(name, live_collector, repository, base)
        except RuntimeError as exc:
            raise _error(400, "local_db_not_configured", str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - collector failures are user errors here
            raise _error(400, "refresh_failed", str(exc)) from exc
        return snapshot.model_dump(mode="json")

    @router.get("/refresh/{name}", include_in_schema=False)
    def refresh_get_not_allowed(name: str) -> None:
        raise _error(405, "method_not_allowed", f"POST /api/refresh/{name}")

    app.include_router(router)

    if web_root is not None and (Path(web_root) / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=Path(web_root) / "assets"), name="assets")

    def _serve_index() -> PlainTextResponse:
        if web_root is None:
            return PlainTextResponse("knowGraph API. See /docs for OpenAPI.", media_type="text/plain")
        index_path = Path(web_root) / "index.html"
        if not index_path.exists():
            raise _error(404, "not_found", "index.html missing")
        html = index_path.read_text(encoding="utf-8")
        script = f'<script>window.__KNOWGRAPH_TOKEN__ = "{session_token}";</script>'
        if "</head>" in html:
            html = html.replace("</head>", f"  {script}\n</head>", 1)
        else:
            html = script + html
        return PlainTextResponse(html, media_type="text/html")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise _error(404, "not_found", full_path)
        if web_root is not None and full_path:
            root = Path(web_root).resolve()
            candidate = (root / full_path).resolve()
            if root in candidate.parents and candidate.is_file():
                return FileResponse(candidate)
        return _serve_index()

    return app
