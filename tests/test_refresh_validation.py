from pathlib import Path

import pytest

from knowgraph.application.refresh import refresh_local_snapshot
from knowgraph.domain.models import CommandSnapshot
from knowgraph.infrastructure.live_collector import LiveCommandCollector, LiveCommandData
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository

OPENSSL_MAN = """
OPENSSL-CMDS(1ssl)                  OpenSSL                 OPENSSL-CMDS(1ssl)

NAME
       asn1parse, ca, ciphers, cmp - OpenSSL application commands

DESCRIPTION
       Every cmd listed above is a (sub-)command of the openssl(1) application.
"""

GREP_MAN = """
GREP(1)                     User Commands                    GREP(1)

NAME
       grep, egrep, fgrep - print lines that match patterns

SYNOPSIS
       grep [OPTION...] PATTERNS [FILE...]
"""


def test_man_page_validation_rejects_foreign_page():
    collector = LiveCommandCollector()
    assert collector._man_page_matches("grep", GREP_MAN) is True
    assert collector._man_page_matches("cmp", OPENSSL_MAN) is False


class FakeCollector:
    def __init__(self, data: LiveCommandData):
        self.data = data

    def collect(self, name: str) -> LiveCommandData:
        return self.data


def make_repository(tmp_path: Path) -> SQLiteSnapshotRepository:
    knowledge = tmp_path / "knowledge.db"
    SQLiteSnapshotRepository.build_knowledge_db(
        knowledge,
        [
            CommandSnapshot(
                name="cmp",
                summary="Compare two files byte by byte.",
                description="Compare two files byte by byte.",
            )
        ],
    )
    return SQLiteSnapshotRepository(str(knowledge), str(tmp_path / "local.db"))


def test_refresh_uses_help_when_man_is_foreign(tmp_path: Path):
    repository = make_repository(tmp_path)
    data = LiveCommandData(
        name="cmp",
        help_content=(
            "Usage: cmp [-l | -s] file1 file2\n\n"
            "  -l  print byte numbers for each difference\n"
        ),
    )
    snapshot = refresh_local_snapshot("cmp", FakeCollector(data), repository)

    assert snapshot.usage.startswith("Usage: cmp")
    assert snapshot.parameters[0].name == "-l"

    merged = repository.load_snapshot("cmp")
    assert merged.summary == "Compare two files byte by byte."
    assert merged.usage.startswith("Usage: cmp")


def test_refresh_rejects_foreign_man_snapshot(tmp_path: Path):
    repository = make_repository(tmp_path)
    data = LiveCommandData(
        name="cmp",
        man_content=OPENSSL_MAN,
        summary="functions for managing the CMP client context data structure",
    )
    with pytest.raises(ValueError):
        refresh_local_snapshot("cmp", FakeCollector(data), repository)

    merged = repository.load_snapshot("cmp")
    assert merged.description == "Compare two files byte by byte."
    assert repository.list_cheatsheets() == []
