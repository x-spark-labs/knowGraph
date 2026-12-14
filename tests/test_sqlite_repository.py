from pathlib import Path

from knowgraph.domain.models import (
    Command,
    FunctionCall,
    GraphDocument,
    Parameter,
    SourceCommandAnalysis,
    SourceFunction,
    Triple,
)
from knowgraph.infrastructure.sqlite_repository import SQLiteRepository


def test_sqlite_repository_round_trip(tmp_path: Path):
    repository = SQLiteRepository(str(tmp_path / "knowgraph.db"))
    document = GraphDocument(
        command=Command(
            name="grep",
            description="Search text",
            usage="grep PATTERN FILE",
            category="Text Processing",
            examples=["grep foo file.txt"],
            parameters=[Parameter(name="--ignore-case", description="Ignore case")],
            related_commands=["find"],
            functions=[FunctionCall(name="regexec", description="Execute regex", source="libc")],
            source="man",
            metadata={"origin": "unit-test"},
        ),
        relations={"complementary": ["find"]},
        triples=[Triple(subject="grep", predicate="complementary", object="find")],
        source_analysis=SourceCommandAnalysis(
            command_name="grep",
            file_path="/tmp/grep.c",
            description="Search text in files",
            call_chain={"main": ["parse_args", "search_file"]},
            primary_functions=[
                SourceFunction(
                    name="main",
                    line_number=10,
                    file_path="/tmp/grep.c",
                    body="parse_args(); search_file();",
                    purpose="Primary entry point",
                    callees=["parse_args", "search_file"],
                )
            ],
            secondary_functions=[
                SourceFunction(
                    name="parse_args",
                    line_number=30,
                    file_path="/tmp/grep.c",
                    body="return 0;",
                    purpose="Parse command flags",
                    callees=[],
                )
            ],
        ),
    )

    repository.save_graph_document(document)
    loaded = repository.load_graph_document("grep")

    assert loaded is not None
    assert loaded.command.name == "grep"
    assert loaded.command.examples == ["grep foo file.txt"]
    assert loaded.command.functions[0].name == "regexec"
    assert loaded.relations["complementary"] == ["find"]
    assert loaded.source_analysis is not None
    assert loaded.source_analysis.call_chain["main"] == ["parse_args", "search_file"]
    assert repository.list_commands() == ["grep"]
