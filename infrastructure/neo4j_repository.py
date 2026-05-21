import base64
import json
import urllib.error
import urllib.request
from typing import Dict, List, Optional

from core.command_engine.models import GraphDocument


class Neo4jRepository:
    def __init__(
        self,
        url: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        database: str = "neo4j",
    ):
        self.url = (url or "").rstrip("/")
        self.username = username
        self.password = password
        self.database = database

    def is_configured(self) -> bool:
        return bool(self.url and self.username and self.password)

    def build_cypher_statements(self, document: GraphDocument) -> List[dict]:
        statements = [
            {
                "statement": (
                    "MERGE (c:Command {name: $name}) "
                    "SET c.description = $description, c.category = $category, c.source = $source"
                ),
                "parameters": {
                    "name": document.command.name,
                    "description": document.command.description,
                    "category": document.command.category,
                    "source": document.command.source,
                },
            }
        ]

        label_map = {
            "belongs_to": ("Command", "Category"),
            "has_primary_function": ("Command", "Function"),
            "has_secondary_function": ("Command", "Function"),
            "calls_system_function": ("Command", "Function"),
            "calls": ("Function", "Function"),
            "has_usage": ("Command", "Usage"),
            "described_as": ("Command", "Description"),
        }

        for triple in document.triples:
            source_label, target_label = label_map.get(triple.predicate, ("Entity", "Entity"))
            statements.append(
                {
                    "statement": (
                        f"MERGE (s:{source_label} {{name: $subject}}) "
                        f"MERGE (o:{target_label} {{name: $object}}) "
                        f"MERGE (s)-[r:{triple.predicate.upper()}]->(o) "
                        "SET r.command = $command_name"
                    ),
                    "parameters": {
                        "subject": triple.subject,
                        "object": triple.object,
                        "command_name": document.command.name,
                    },
                }
            )
        return statements

    def sync_document(self, document: GraphDocument) -> Dict:
        if not self.is_configured():
            return {"ok": False, "reason": "neo4j_not_configured"}
        payload = {"statements": self.build_cypher_statements(document)}
        return self._request("/tx/commit", payload)

    def fetch_command_subgraph(self, command_name: str) -> Dict:
        if not self.is_configured():
            return {"ok": False, "reason": "neo4j_not_configured", "nodes": [], "edges": []}

        payload = {
            "statements": [
                {
                    "statement": (
                        "MATCH (c:Command {name: $name})-[r*1..2]-(n) "
                        "UNWIND r AS rel "
                        "WITH c, n, rel "
                        "RETURN c.name AS command, startNode(rel).name AS source, "
                        "type(rel) AS type, endNode(rel).name AS target"
                    ),
                    "parameters": {"name": command_name},
                }
            ]
        }
        result = self._request("/tx/commit", payload)
        if not result.get("ok"):
            return result

        nodes = {command_name: {"id": command_name, "label": command_name, "group": "command"}}
        edges = []
        for row in result.get("rows", []):
            nodes.setdefault(row["source"], {"id": row["source"], "label": row["source"], "group": "entity"})
            nodes.setdefault(row["target"], {"id": row["target"], "label": row["target"], "group": "entity"})
            edges.append({"source": row["source"], "target": row["target"], "label": row["type"].lower()})
        return {"ok": True, "nodes": list(nodes.values()), "edges": edges}

    def _request(self, suffix: str, payload: dict) -> Dict:
        endpoint = f"{self.url}/db/{self.database}{suffix}"
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": self._authorization_header(),
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            try:
                detail = json.loads(detail)
            except json.JSONDecodeError:
                pass
            return {
                "ok": False,
                "reason": "neo4j_http_error",
                "status": exc.code,
                "detail": detail,
            }
        except urllib.error.URLError as exc:
            return {"ok": False, "reason": "neo4j_request_failed", "detail": str(exc)}

        errors = body.get("errors", [])
        if errors:
            return {"ok": False, "reason": "neo4j_error", "detail": errors}

        rows = []
        for result in body.get("results", []):
            columns = result.get("columns", [])
            for item in result.get("data", []):
                rows.append(dict(zip(columns, item.get("row", []))))
        return {"ok": True, "rows": rows}

    def _authorization_header(self) -> str:
        token = f"{self.username}:{self.password}".encode("utf-8")
        return "Basic " + base64.b64encode(token).decode("ascii")
