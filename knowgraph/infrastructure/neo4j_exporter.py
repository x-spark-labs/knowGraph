"""Neo4j exporter for installed snapshots.

Values are always passed as parameters; labels and relationship types come
from constant whitelists, never from data. This replaces the legacy
per-triple Cypher-string exporter for the knowledge-pack world.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from typing import Dict, List, Optional

from knowgraph.domain.models import CommandSnapshot

REL_TYPE_MAP = {
    "similar": "SIMILAR_TO",
    "complementary": "CAN_PIPE_TO",
    "alternative": "ALTERNATIVE_TO",
    "predefined": "PREDEFINED",
}

BATCH_SIZE = 500


def _batches(rows: List[dict], size: int = BATCH_SIZE) -> List[List[dict]]:
    return [rows[index : index + size] for index in range(0, len(rows), size)]


class Neo4jExporter:
    def __init__(
        self,
        url: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        database: str = "neo4j",
        timeout: int = 10,
    ):
        self.url = (url or "").rstrip("/")
        self.username = username
        self.password = password
        self.database = database
        self.timeout = timeout

    def is_configured(self) -> bool:
        return bool(self.url and self.username and self.password)

    def build_statements(self, snapshots: List[CommandSnapshot]) -> List[dict]:
        statements: List[dict] = []

        command_rows = [
            {
                "name": snapshot.name,
                "summary": snapshot.summary,
                "category": snapshot.category,
                "family": snapshot.family,
                "pack_version": snapshot.pack_version,
            }
            for snapshot in sorted(snapshots, key=lambda item: item.name)
        ]
        for batch in _batches(command_rows):
            statements.append(
                {
                    "statement": (
                        "UNWIND $rows AS row "
                        "MERGE (c:Command {name: row.name}) "
                        "SET c.summary = row.summary, c.category = row.category, "
                        "c.family = row.family, c.pack_version = row.pack_version"
                    ),
                    "parameters": {"rows": batch},
                }
            )

        category_rows = sorted(
            {(snapshot.name, snapshot.category) for snapshot in snapshots if snapshot.category}
        )
        category_rows = [{"src": name, "category": category} for name, category in category_rows]
        for batch in _batches(category_rows):
            statements.append(
                {
                    "statement": (
                        "UNWIND $rows AS row "
                        "MATCH (c:Command {name: row.src}) "
                        "MERGE (cat:Category {name: row.category}) "
                        "MERGE (c)-[:BELONGS_TO]->(cat)"
                    ),
                    "parameters": {"rows": batch},
                }
            )

        family_rows = sorted(
            {(snapshot.name, snapshot.family) for snapshot in snapshots if snapshot.family}
        )
        family_rows = [{"src": name, "family": family} for name, family in family_rows]
        for batch in _batches(family_rows):
            statements.append(
                {
                    "statement": (
                        "UNWIND $rows AS row "
                        "MATCH (c:Command {name: row.src}) "
                        "MERGE (f:Family {name: row.family}) "
                        "MERGE (c)-[:IMPLEMENTED_IN]->(f)"
                    ),
                    "parameters": {"rows": batch},
                }
            )

        for relation_type, rel_type in REL_TYPE_MAP.items():
            relation_rows = [
                {"src": snapshot.name, "dst": target}
                for snapshot in sorted(snapshots, key=lambda item: item.name)
                for target in snapshot.relations.get(relation_type, [])
                if target and target != snapshot.name
            ]
            for batch in _batches(relation_rows):
                statements.append(
                    {
                        "statement": (
                            "UNWIND $rows AS row "
                            "MERGE (a:Command {name: row.src}) "
                            "MERGE (b:Command {name: row.dst}) "
                            f"MERGE (a)-[:{rel_type}]->(b)"
                        ),
                        "parameters": {"rows": batch},
                    }
                )

        return statements

    def export(self, snapshots: List[CommandSnapshot]) -> Dict:
        if not self.is_configured():
            return {"ok": False, "reason": "neo4j_not_configured"}
        statements = self.build_statements(snapshots)
        result = self._request("/tx/commit", {"statements": statements})
        result["statements"] = len(statements)
        result["commands"] = len(snapshots)
        return result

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
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            try:
                detail = json.loads(detail)
            except json.JSONDecodeError:
                pass
            return {"ok": False, "reason": "neo4j_http_error", "status": exc.code, "detail": detail}
        except urllib.error.URLError as exc:
            return {"ok": False, "reason": "neo4j_request_failed", "detail": str(exc)}

        errors = body.get("errors", [])
        if errors:
            return {"ok": False, "reason": "neo4j_error", "detail": errors}
        return {"ok": True, "rows": self._collect_rows(body)}

    @staticmethod
    def _collect_rows(body: dict) -> List[dict]:
        rows: List[dict] = []
        for result in body.get("results", []):
            columns = result.get("columns", [])
            for item in result.get("data", []):
                rows.append(dict(zip(columns, item.get("row", []))))
        return rows

    def _authorization_header(self) -> str:
        token = f"{self.username}:{self.password}".encode("utf-8")
        return "Basic " + base64.b64encode(token).decode("ascii")
