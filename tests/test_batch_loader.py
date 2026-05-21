from core.command_engine.models import Command
from core.knowledge_graph.builder.batch_loader import GraphBatchLoader


def test_graph_batch_loader_deduplicates_triples():
    command = Command(
        name="cat",
        description="print files",
        category="File Management",
        examples=["cat file", "cat file"],
        related_commands=["grep"],
    )

    document = GraphBatchLoader().build_document(
        command,
        None,
        {"predefined": ["grep", "grep"]},
    )

    triple_keys = [(triple.subject, triple.predicate, triple.object) for triple in document.triples]

    assert len(triple_keys) == len(set(triple_keys))
