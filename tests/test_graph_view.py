from core.command_engine.models import Command
from core.command_engine.services import CommandProcessingService


def test_graph_view_contains_category_functions_and_relations(tmp_path):
    service = CommandProcessingService(db_path=str(tmp_path / "knowgraph.db"))
    command = Command(
        name="grep",
        description="Search text patterns from input lines",
        usage="grep PATTERN FILE",
        category="Text Processing",
        related_commands=["find"],
    )
    service.register_command(command)
    document = service.graph_loader.build_document(
        service.enrich_command(command),
        None,
        {"pipeline_candidate": ["sort"], "predefined": ["find"]},
    )
    service.persist_graph_document(document)

    graph = service.build_graph_view("grep")

    assert graph is not None
    labels = {node["label"] for node in graph["nodes"]}
    assert "Text Processing" in labels
    assert "grep" in labels
    assert "sort" in labels
    edge_labels = {edge["label"] for edge in graph["edges"]}
    assert "belongs_to" in edge_labels
    assert "pipeline_candidate" in edge_labels
