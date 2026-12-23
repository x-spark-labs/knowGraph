"""SQLite snapshot repository: versioned knowledge.db + writable local.db."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from knowgraph.domain.models import CommandSnapshot

KNOWLEDGE_SCHEMA_VERSION = 2
LOCAL_SCHEMA_VERSION = 1

_KNOWLEDGE_TABLES = """
CREATE TABLE IF NOT EXISTS snapshots (
    name TEXT PRIMARY KEY,
    json TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    family TEXT NOT NULL DEFAULT '',
    pack_version TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    description_zh TEXT NOT NULL DEFAULT '',
    examples TEXT NOT NULL DEFAULT ''
);
CREATE VIRTUAL TABLE IF NOT EXISTS snapshots_fts USING fts5(
    name, summary, description, description_zh, examples,
    content='snapshots', content_rowid='rowid'
);
CREATE TRIGGER IF NOT EXISTS snapshots_ai AFTER INSERT ON snapshots BEGIN
    INSERT INTO snapshots_fts(rowid, name, summary, description, description_zh, examples)
    VALUES (new.rowid, new.name, new.summary, new.description, new.description_zh, new.examples);
END;
CREATE TRIGGER IF NOT EXISTS snapshots_ad AFTER DELETE ON snapshots BEGIN
    INSERT INTO snapshots_fts(snapshots_fts, rowid, name, summary, description, description_zh, examples)
    VALUES ('delete', old.rowid, old.name, old.summary, old.description, old.description_zh, old.examples);
END;
CREATE TRIGGER IF NOT EXISTS snapshots_au AFTER UPDATE ON snapshots BEGIN
    INSERT INTO snapshots_fts(snapshots_fts, rowid, name, summary, description, description_zh, examples)
    VALUES ('delete', old.rowid, old.name, old.summary, old.description, old.description_zh, old.examples);
    INSERT INTO snapshots_fts(rowid, name, summary, description, description_zh, examples)
    VALUES (new.rowid, new.name, new.summary, new.description, new.description_zh, new.examples);
END;
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cheatsheets (
    slug TEXT PRIMARY KEY,
    json TEXT NOT NULL
);
"""

_LOCAL_TABLES = """
CREATE TABLE IF NOT EXISTS local_snapshots (
    name TEXT PRIMARY KEY,
    json TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    family TEXT NOT NULL DEFAULT '',
    pack_version TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    description_zh TEXT NOT NULL DEFAULT '',
    examples TEXT NOT NULL DEFAULT ''
);
CREATE VIRTUAL TABLE IF NOT EXISTS local_snapshots_fts USING fts5(
    name, summary, description, description_zh, examples,
    content='local_snapshots', content_rowid='rowid'
);
CREATE TRIGGER IF NOT EXISTS local_snapshots_ai AFTER INSERT ON local_snapshots BEGIN
    INSERT INTO local_snapshots_fts(rowid, name, summary, description, description_zh, examples)
    VALUES (new.rowid, new.name, new.summary, new.description, new.description_zh, new.examples);
END;
CREATE TRIGGER IF NOT EXISTS local_snapshots_ad AFTER DELETE ON local_snapshots BEGIN
    INSERT INTO local_snapshots_fts(local_snapshots_fts, rowid, name, summary, description, description_zh, examples)
    VALUES ('delete', old.rowid, old.name, old.summary, old.description, old.description_zh, old.examples);
END;
CREATE TRIGGER IF NOT EXISTS local_snapshots_au AFTER UPDATE ON local_snapshots BEGIN
    INSERT INTO local_snapshots_fts(local_snapshots_fts, rowid, name, summary, description, description_zh, examples)
    VALUES ('delete', old.rowid, old.name, old.summary, old.description, old.description_zh, old.examples);
    INSERT INTO local_snapshots_fts(rowid, name, summary, description, description_zh, examples)
    VALUES (new.rowid, new.name, new.summary, new.description, new.description_zh, new.examples);
END;
"""

_INSERT_SQL = """
INSERT INTO snapshots(name, json, category, family, pack_version, summary, description, description_zh, examples)
VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

_LOCAL_UPSERT_SQL = """
INSERT INTO local_snapshots(
    name, json, category, family, pack_version, summary, description, description_zh, examples
) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(name) DO UPDATE SET
    json = excluded.json,
    category = excluded.category,
    family = excluded.family,
    pack_version = excluded.pack_version,
    summary = excluded.summary,
    description = excluded.description,
    description_zh = excluded.description_zh,
    examples = excluded.examples
"""

_OVERLAY_FIELDS = ("summary", "description", "description_zh", "usage", "parameters", "examples")


def _snapshot_row(snapshot: CommandSnapshot) -> tuple:
    return (
        snapshot.name,
        snapshot.model_dump_json(),
        snapshot.category,
        snapshot.family,
        snapshot.pack_version,
        snapshot.summary,
        snapshot.description,
        snapshot.description_zh,
        "\n".join(snapshot.examples),
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def _connect(path: Path, readonly: bool = False) -> Iterator[sqlite3.Connection]:
    if readonly:
        uri = f"file:{path.resolve().as_posix()}?mode=ro"
        connection = sqlite3.connect(uri, uri=True)
        connection.execute("PRAGMA query_only = ON")
    else:
        connection = sqlite3.connect(path)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    finally:
        connection.close()


class SQLiteSnapshotRepository:
    """Reads merged snapshots from knowledge.db and local.db.

    knowledge.db is a read-only, versioned artifact rebuilt from a knowledge
    pack. local.db is writable and holds live-collection overlays.
    """

    def __init__(self, knowledge_db_path: str, local_db_path: Optional[str] = None):
        self.knowledge_db_path = Path(knowledge_db_path)
        self.local_db_path = Path(local_db_path) if local_db_path else None
        if self.local_db_path is not None:
            self.local_db_path.parent.mkdir(parents=True, exist_ok=True)
            with _connect(self.local_db_path) as connection:
                self._initialize_local(connection)

    @staticmethod
    def _initialize_local(connection: sqlite3.Connection) -> None:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version < LOCAL_SCHEMA_VERSION:
            connection.executescript(_LOCAL_TABLES)
            connection.execute(f"PRAGMA user_version = {LOCAL_SCHEMA_VERSION}")
            connection.commit()

    @classmethod
    def build_knowledge_db(
        cls,
        db_path: str,
        snapshots: List[CommandSnapshot],
        pack_version: str = "",
        corpus_hash: str = "",
        extra_meta: Optional[Dict[str, str]] = None,
        cheatsheets: Optional[List[Dict]] = None,
    ) -> None:
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        for candidate in (temporary, Path(str(temporary) + "-wal"), Path(str(temporary) + "-shm")):
            if candidate.exists():
                candidate.unlink()

        cheatsheet_rows = [
            (str(sheet.get("slug", "")), json.dumps(sheet, ensure_ascii=False, sort_keys=True))
            for sheet in sorted(cheatsheets or [], key=lambda item: str(item.get("slug", "")))
        ]
        connection = sqlite3.connect(temporary)
        try:
            connection.executescript(_KNOWLEDGE_TABLES)
            connection.executemany(_INSERT_SQL, [_snapshot_row(snapshot) for snapshot in snapshots])
            connection.executemany(
                "INSERT OR REPLACE INTO cheatsheets(slug, json) VALUES(?, ?)", cheatsheet_rows
            )
            meta = {
                "schema_version": str(KNOWLEDGE_SCHEMA_VERSION),
                "pack_version": pack_version,
                "corpus_hash": corpus_hash,
                "created_at": _utc_now(),
                "command_count": str(len(snapshots)),
                "cheatsheet_count": str(len(cheatsheet_rows)),
            }
            meta.update(extra_meta or {})
            connection.executemany(
                "INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)", sorted(meta.items())
            )
            connection.execute(f"PRAGMA user_version = {KNOWLEDGE_SCHEMA_VERSION}")
            connection.commit()
        finally:
            connection.close()
        os.replace(temporary, path)

    def load_meta(self) -> Dict[str, str]:
        if not self.knowledge_db_path.exists():
            return {}
        with _connect(self.knowledge_db_path, readonly=True) as connection:
            rows = connection.execute("SELECT key, value FROM meta").fetchall()
        return {row["key"]: row["value"] for row in rows}

    def save_snapshot(self, snapshot: CommandSnapshot) -> None:
        if self.local_db_path is None:
            raise RuntimeError("local database is not configured")
        with _connect(self.local_db_path) as connection:
            connection.execute(_LOCAL_UPSERT_SQL, _snapshot_row(snapshot))
            connection.commit()

    def rebuild_knowledge(
        self,
        snapshots: List[CommandSnapshot],
        meta: Dict,
        cheatsheets: Optional[List[Dict]] = None,
    ) -> None:
        extra_meta = {str(key): str(value) for key, value in (meta or {}).items()}
        self.build_knowledge_db(
            self.knowledge_db_path,
            snapshots,
            pack_version=str((meta or {}).get("pack_version", "")),
            corpus_hash=str((meta or {}).get("corpus_hash", "")),
            extra_meta=extra_meta,
            cheatsheets=cheatsheets,
        )

    def list_cheatsheets(self) -> List[Dict]:
        if not self.knowledge_db_path.exists():
            return []
        try:
            with _connect(self.knowledge_db_path, readonly=True) as connection:
                rows = connection.execute(
                    "SELECT json FROM cheatsheets ORDER BY slug"
                ).fetchall()
        except sqlite3.OperationalError:
            return []
        return [json.loads(row["json"]) for row in rows]

    def load_cheatsheet(self, slug: str) -> Optional[Dict]:
        if not self.knowledge_db_path.exists():
            return None
        try:
            with _connect(self.knowledge_db_path, readonly=True) as connection:
                row = connection.execute(
                    "SELECT json FROM cheatsheets WHERE slug = ?", (slug,)
                ).fetchone()
        except sqlite3.OperationalError:
            return None
        return json.loads(row["json"]) if row is not None else None

    def load_snapshot(self, name: str) -> Optional[CommandSnapshot]:
        knowledge = self._load_one(self.knowledge_db_path, "snapshots", name)
        local = self._load_one(self.local_db_path, "local_snapshots", name) if self.local_db_path else None
        if knowledge is None:
            return local
        if local is None:
            return knowledge
        return self._overlay(knowledge, local)

    def load_all_snapshots(self) -> List[CommandSnapshot]:
        knowledge_rows = self._load_all_rows(self.knowledge_db_path, "snapshots")
        local_rows = self._load_all_rows(self.local_db_path, "local_snapshots")
        local_map = {row["name"]: CommandSnapshot.model_validate_json(row["json"]) for row in local_rows}
        merged: Dict[str, CommandSnapshot] = {}
        for row in knowledge_rows:
            snapshot = CommandSnapshot.model_validate_json(row["json"])
            if snapshot.name in local_map:
                snapshot = self._overlay(snapshot, local_map[snapshot.name])
            merged[snapshot.name] = snapshot
        for name, snapshot in local_map.items():
            merged.setdefault(name, snapshot)
        return [merged[name] for name in sorted(merged)]

    def list_commands(self) -> List[str]:
        names = {row["name"] for row in self._load_all_rows(self.knowledge_db_path, "snapshots")}
        names.update(row["name"] for row in self._load_all_rows(self.local_db_path, "local_snapshots"))
        return sorted(names)

    def list_source_commands(self) -> List[str]:
        """Installed commands that carry a source analysis (deep pack or local)."""
        return [
            snapshot.name
            for snapshot in self.load_all_snapshots()
            if snapshot.source_analysis is not None
        ]

    def delete_snapshot(self, name: str) -> None:
        if self.local_db_path is None:
            raise RuntimeError("local database is not configured")
        with _connect(self.local_db_path) as connection:
            connection.execute("DELETE FROM local_snapshots WHERE name = ?", (name,))
            connection.commit()

    @staticmethod
    def _load_one(path: Optional[Path], table: str, name: str) -> Optional[CommandSnapshot]:
        if path is None or not path.exists():
            return None
        with _connect(path, readonly=True) as connection:
            row = connection.execute(f"SELECT json FROM {table} WHERE name = ?", (name,)).fetchone()
        if row is None:
            return None
        return CommandSnapshot.model_validate_json(row["json"])

    @staticmethod
    def _load_all_rows(path: Optional[Path], table: str) -> List[sqlite3.Row]:
        if path is None or not path.exists():
            return []
        with _connect(path, readonly=True) as connection:
            return connection.execute(f"SELECT name, json FROM {table} ORDER BY name").fetchall()

    @staticmethod
    def _overlay(knowledge: CommandSnapshot, local: CommandSnapshot) -> CommandSnapshot:
        data = knowledge.model_dump()
        overlay = local.model_dump()
        for field in _OVERLAY_FIELDS:
            if overlay.get(field):
                data[field] = overlay[field]
        return CommandSnapshot.model_validate(data)
