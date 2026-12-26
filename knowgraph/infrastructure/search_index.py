"""FTS5-backed search over knowledge.db and local.db snapshots."""

from __future__ import annotations

import difflib
import re
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

from knowgraph.application.ports import SearchHit


def _connect_readonly(path: Path) -> sqlite3.Connection:
    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.execute("PRAGMA query_only = ON")
    connection.row_factory = sqlite3.Row
    return connection


def _match_expression(query: str) -> str:
    tokens = [token for token in re.split(r"\s+", query.strip()) if token]
    return " AND ".join('"{}"*'.format(token.replace('"', '""')) for token in tokens)


def _zh_summary(description_zh: str) -> str:
    """First sentence of the Chinese description, used as the zh search summary."""
    if not description_zh:
        return ""
    return re.split(r"[。！？]", description_zh, maxsplit=1)[0].strip()[:200]


class SQLiteSearchIndex:
    """SearchIndex implementation: FTS5 when available, LIKE fallback otherwise."""

    def __init__(self, knowledge_db_path: str, local_db_path: Optional[str] = None):
        self.knowledge_db_path = Path(knowledge_db_path)
        self.local_db_path = Path(local_db_path) if local_db_path else None

    def search(self, query: str, limit: int = 20, scope: str = "all") -> List[SearchHit]:
        if not query.strip():
            return []
        if scope == "command":
            return self._search_commands(query, limit)
        if scope == "function":
            return self._search_functions(query, limit)
        hits: Dict[str, SearchHit] = {}
        for path, table, fts in self._sources():
            found = self._search_source(path, table, fts, query, limit)
            if not found:
                found = self._search_like_source(path, table, query, limit)
            for hit in found:
                existing = hits.get(hit.name)
                if existing is None or hit.score > existing.score:
                    hits[hit.name] = hit
        if not hits:
            return self._search_functions(query, limit)
        return sorted(hits.values(), key=lambda hit: (-hit.score, hit.name))[:limit]

    def _search_commands(self, query: str, limit: int) -> List[SearchHit]:
        lowered = query.strip().lower()
        hits: Dict[str, SearchHit] = {}
        for path, table, _fts in self._sources():
            connection = _connect_readonly(path)
            try:
                rows = connection.execute(
                    f"SELECT name, summary, description_zh FROM {table}"
                ).fetchall()
            finally:
                connection.close()
            for row in rows:
                name = row["name"]
                target = name.lower()
                if target == lowered:
                    score = 100.0
                elif target.startswith(lowered):
                    score = 80.0
                elif lowered in target:
                    score = 60.0
                else:
                    continue
                existing = hits.get(name)
                if existing is None or score > existing.score:
                    hits[name] = SearchHit(
                        name=name,
                        summary=row["summary"],
                        summary_zh=_zh_summary(row["description_zh"] or ""),
                        score=score,
                    )
        return sorted(hits.values(), key=lambda hit: (-hit.score, hit.name))[:limit]

    def _search_functions(self, query: str, limit: int) -> List[SearchHit]:
        lowered = query.strip().lower()
        terms = re.findall(r"[a-z0-9]+", lowered)
        terms.extend(char for char in query if "\u4e00" <= char <= "\u9fff")
        terms = list(dict.fromkeys(terms))
        if not terms:
            return []
        hits: Dict[str, SearchHit] = {}
        for path, table, _fts in self._sources():
            connection = _connect_readonly(path)
            try:
                rows = connection.execute(
                    f"SELECT name, summary, description, description_zh, examples FROM {table}"
                ).fetchall()
            finally:
                connection.close()
            for row in rows:
                haystack = " ".join(
                    str(row[column] or "")
                    for column in ("summary", "description", "description_zh", "examples")
                ).lower()
                matched = sum(1 for term in terms if term in haystack)
                if matched == 0:
                    continue
                score = matched / len(terms)
                if lowered in haystack:
                    score += 0.5
                if score < 0.6:
                    continue
                name = row["name"]
                existing = hits.get(name)
                if existing is None or score > existing.score:
                    hits[name] = SearchHit(
                        name=name,
                        summary=row["summary"],
                        summary_zh=_zh_summary(row["description_zh"] or ""),
                        score=score,
                    )
        return sorted(hits.values(), key=lambda hit: (-hit.score, hit.name))[:limit]

    def suggest(self, prefix: str, limit: int = 10) -> List[str]:
        prefix = prefix.strip()
        if not prefix:
            return []
        names = self._all_names()
        lowered = prefix.lower()
        starts = [name for name in names if name.lower().startswith(lowered)]
        results = starts[:limit]
        if len(results) < limit:
            remaining = [name for name in names if name not in results]
            results.extend(difflib.get_close_matches(prefix, remaining, n=limit - len(results), cutoff=0.6))
        return results[:limit]

    @staticmethod
    def _search_like_source(path: Path, table: str, query: str, limit: int) -> List[SearchHit]:
        connection = _connect_readonly(path)
        try:
            pattern = f"%{query.strip()}%"
            rows = connection.execute(
                f"""
                SELECT name, summary, description_zh FROM {table}
                WHERE name LIKE ? OR summary LIKE ? OR description LIKE ?
                   OR description_zh LIKE ? OR examples LIKE ?
                ORDER BY name LIMIT ?
                """,
                (pattern, pattern, pattern, pattern, pattern, limit),
            ).fetchall()
        finally:
            connection.close()
        return [
            SearchHit(
                name=row["name"],
                summary=row["summary"],
                summary_zh=_zh_summary(row["description_zh"] or ""),
                score=0.0,
            )
            for row in rows
        ]

    def _sources(self):
        sources = [(self.knowledge_db_path, "snapshots", "snapshots_fts")]
        if self.local_db_path is not None:
            sources.append((self.local_db_path, "local_snapshots", "local_snapshots_fts"))
        return [(path, table, fts) for path, table, fts in sources if path.exists()]

    @staticmethod
    def _search_source(path: Path, table: str, fts: str, query: str, limit: int) -> List[SearchHit]:
        connection = _connect_readonly(path)
        try:
            try:
                expression = _match_expression(query)
                rows = connection.execute(
                    f"""
                    SELECT s.name AS name, s.summary AS summary,
                           s.description_zh AS description_zh, bm25({fts}) AS rank
                    FROM {fts}
                    JOIN {table} s ON s.rowid = {fts}.rowid
                    WHERE {fts} MATCH ?
                    ORDER BY rank
                    LIMIT ?
                    """,
                    (expression, limit),
                ).fetchall()
                return [
                    SearchHit(
                        name=row["name"],
                        summary=row["summary"],
                        summary_zh=_zh_summary(row["description_zh"] or ""),
                        score=-float(row["rank"] or 0.0),
                    )
                    for row in rows
                ]
            except sqlite3.OperationalError:
                pattern = f"%{query.strip()}%"
                rows = connection.execute(
                    f"""
                    SELECT name, summary, description_zh FROM {table}
                    WHERE name LIKE ? OR summary LIKE ? OR description LIKE ?
                    ORDER BY name LIMIT ?
                    """,
                    (pattern, pattern, pattern, limit),
                ).fetchall()
                return [
                    SearchHit(
                        name=row["name"],
                        summary=row["summary"],
                        summary_zh=_zh_summary(row["description_zh"] or ""),
                        score=0.0,
                    )
                    for row in rows
                ]
        finally:
            connection.close()

    def _all_names(self) -> List[str]:
        names = set()
        for path, table, _fts in self._sources():
            connection = _connect_readonly(path)
            try:
                names.update(row["name"] for row in connection.execute(f"SELECT name FROM {table}"))
            finally:
                connection.close()
        return sorted(names)
