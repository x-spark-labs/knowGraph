import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from knowgraph.application.service import CommandProcessingService


class knowGraphHandler(BaseHTTPRequestHandler):
    service: CommandProcessingService
    web_root: Path

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/commands":
            self._send_json({"commands": self.service.list_persisted_commands()})
            return

        if path.startswith("/api/commands/"):
            command_name = unquote(path.split("/api/commands/", 1)[1])
            if command_name.endswith("/graph"):
                command_name = command_name[: -len("/graph")]
                graph = self.service.build_graph_view(command_name)
                if graph is None:
                    self._send_json({"error": "Command not found"}, status=404)
                    return
                self._send_json(graph)
                return
            if command_name.endswith("/neo4j-sync"):
                command_name = command_name[: -len("/neo4j-sync")]
                result = self.service.sync_command_to_neo4j(command_name)
                self._send_json(result, status=200 if result.get("ok") else 400)
                return
            if command_name.endswith("/live-ingest"):
                command_name = command_name[: -len("/live-ingest")]
                try:
                    document = self.service.ingest_live_command(command_name)
                except Exception as exc:
                    self._send_json({"error": "Command ingest failed", "detail": str(exc)}, status=400)
                    return
                self._send_json(document.model_dump())
                return
            document = self.service.get_persisted_graph_document(command_name)
            if document is None:
                self._send_json({"error": "Command not found"}, status=404)
                return
            self._send_json(document.model_dump())
            return

        if path == "/api/meta":
            self._send_json({"neo4j": self.service.neo4j_status()})
            return

        if path in {"/", "/index.html"}:
            content = (self.web_root / "index.html").read_text(encoding="utf-8")
            self._send_text(content, "text/html; charset=utf-8")
            return

        self._send_json({"error": "Not found"}, status=404)

    def log_message(self, format, *args):
        try:
            logging.info("%s - %s", self.client_address[0], format % args)
        except Exception:
            pass

    def _send_json(self, payload, status=200):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_text(self, payload: str, content_type: str, status=200):
        data = payload.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def serve(service: CommandProcessingService, web_root: Path, host: str, port: int) -> None:
    handler = knowGraphHandler
    handler.service = service
    handler.web_root = web_root
    server = ThreadingHTTPServer((host, port), handler)
    print(f"knowGraph demo running at http://{host}:{port}")
    server.serve_forever()
