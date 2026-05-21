from pathlib import Path

from core.command_engine.collector.live_command_collector import LiveCommandData
from core.command_engine.services import CommandProcessingService


def test_ingest_live_command_uses_collected_metadata(tmp_path: Path):
    service = CommandProcessingService(db_path=str(tmp_path / "knowgraph.db"))
    service.live_collector.collect = lambda command_name: LiveCommandData(
        name=command_name,
        help_content="""Usage: demo [OPTIONS] FILE

Options:
  -a, --all        Show all entries
  --color WHEN     Colorize output
""",
        summary="display demo entries",
        executable_path="/usr/bin/demo",
        version="demo 1.0",
        related_commands=["grep"],
        metadata={"collector": "live", "executable_path": "/usr/bin/demo"},
    )

    document = service.ingest_live_command("demo")

    assert document.command.name == "demo"
    assert document.command.source == "live"
    assert document.command.description == "display demo entries"
    assert document.command.usage.startswith("Usage: demo")
    assert {parameter.name for parameter in document.command.parameters} == {"-a, --all", "--color WHEN"}
    assert document.command.metadata["executable_path"] == "/usr/bin/demo"
    assert service.get_persisted_graph_document("demo") is not None
