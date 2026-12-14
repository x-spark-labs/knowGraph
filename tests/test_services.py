from pathlib import Path

from knowgraph.application.service import CommandProcessingService
from knowgraph.domain.models import Command


def test_command_processing_workflow(tmp_path: Path):
    service = CommandProcessingService(db_path=str(tmp_path / "knowgraph.db"))

    man_content = """
    NAME
       cp - copy files and directories
    """
    cp_command = service.parse_command("man", man_content)
    service.register_command(cp_command)
    service.register_command(Command(name="mv", description="Move files", category="File Management"))

    analysis = service.analyze_registered_command("cp")

    assert analysis.command.name == "cp"
    assert len(analysis.function_calls) > 0
    assert "similar" in analysis.relations
    assert "mv" in analysis.relations["similar"]
    assert service.get_command("cp") is not None
    assert service.get_command("non-existent") is None


def test_source_ingestion_builds_graph_document(tmp_path: Path):
    service = CommandProcessingService(db_path=str(tmp_path / "knowgraph.db"))
    source = """
    #include <stdio.h>

    static void helper(void) {
        puts("hello");
    }

    int main(void) {
        helper();
        return 0;
    }
    """
    source_path = tmp_path / "echo.c"
    source_path.write_text(source, encoding="utf-8")

    graph_document = service.ingest_source_file(
        str(source_path),
        man_content="NAME\necho - display a line of text",
        related_commands=["printf"],
    )

    assert graph_document.command.name == "echo"
    assert graph_document.command.category
    assert any(triple.predicate == "has_primary_function" for triple in graph_document.triples)
    assert any(triple.object == "printf" for triple in graph_document.triples if triple.predicate == "predefined")
    persisted = service.get_persisted_graph_document("echo")
    assert persisted is not None
    assert persisted.command.name == "echo"
    assert "echo" in service.list_persisted_commands()
