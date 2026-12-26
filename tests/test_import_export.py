import io
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from knowgraph.analysis.c_source_analyzer import CSourceAnalyzer
from knowgraph.analysis.call_graph import build_call_graph
from knowgraph.application.source_export import export_source_analysis
from knowgraph.domain.models import CommandSnapshot
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository
from knowgraph.infrastructure.sqlite_graph_store import SQLiteGraphStore
from knowgraph.interfaces.http_api import create_app

TOKEN = "test-token"

C_SOURCE = """
static int a(void);
static int b(void) { return a(); }
static int a(void) { return b(); }
int main(void) { return b(); }
"""

CPP_SOURCE = """
class Widget {
public:
    int run();
    int check();
};
int Widget::check() { return 1; }
int Widget::run() { return check(); }
int main() { Widget w; return w.run(); }
"""


def analyze(text: str = C_SOURCE, name: str = "sample"):
    return CSourceAnalyzer().analyze_sources([(f"src/{name}.c", text)], command_name=name)


def auth() -> dict:
    return {"X-KnowGraph-Token": TOKEN}


def build_client(tmp_path: Path) -> TestClient:
    knowledge = tmp_path / "knowledge.db"
    local = tmp_path / "local.db"
    graph = tmp_path / "graph.db"
    snapshots = [
        CommandSnapshot(
            name="sample",
            summary="sample command",
            description="analyzed sample sources",
            source_analysis=analyze(),
        )
    ]
    SQLiteSnapshotRepository.build_knowledge_db(knowledge, snapshots, pack_version="test-pack")
    SQLiteGraphStore(str(graph)).rebuild(snapshots)
    app = create_app(
        knowledge_db=str(knowledge),
        local_db=str(local),
        graph_db=str(graph),
        token=TOKEN,
        allowed_hosts=["testserver"],
    )
    return TestClient(app)


def test_call_graph_marks_recursion_as_cross_edge():
    graph = build_call_graph(analyze())
    tree = {(graph.nodes[parent].label, graph.nodes[child].label) for parent, child in graph.tree_edges}
    assert tree == {("main", "b"), ("b", "a")}
    cross = [(graph.nodes[source].label, graph.nodes[target].label) for source, target in graph.cross_edges]
    assert cross == [("a", "b")]
    assert [function.name for function in graph.functions] == ["a", "b", "main"]


def test_markdown_export_contains_mermaid_and_notes():
    result = export_source_analysis(analyze(), "markdown", "zh")
    text = result.content.decode("utf-8")
    assert "```mermaid" in text
    assert "flowchart LR" in text
    assert "`a()`" in text
    assert "跨模块调用" in text
    assert result.filename == "sample-call-graph.md"


def test_export_filename_can_be_customized():
    result = export_source_analysis(analyze(), "markdown", "zh", filename="my report.v2.txt")
    assert result.filename == "my report.v2.md"
    nested = export_source_analysis(analyze(), "json", "en", filename="../../运行报告")
    assert nested.filename == "运行报告.json"


def test_text_export_has_tree_and_function_notes():
    result = export_source_analysis(analyze(), "txt", "en")
    text = result.content.decode("utf-8")
    assert "Call tree" in text
    assert "main" in text
    assert "a()" in text
    assert "-.->" not in text
    assert result.filename == "sample-call-graph.txt"


def test_json_export_round_trips_analysis():
    result = export_source_analysis(analyze(), "json", "en")
    payload = json.loads(result.content)
    assert payload["command_name"] == "sample"
    assert payload["call_chain"]["main"] == ["b"]


def test_docx_export_is_a_word_package():
    result = export_source_analysis(analyze(), "docx", "zh")
    assert result.content[:2] == b"PK"
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        names = set(archive.namelist())
        assert "word/document.xml" in names
        document = archive.read("word/document.xml").decode("utf-8")
        assert "main()" in document
        assert "调用明细" in document
        try:
            import PIL  # noqa: F401
        except ImportError:
            assert "word/media/call-graph.png" not in names
        else:
            assert "word/media/call-graph.png" in names


def test_cpp_sources_analyze_methods_and_calls():
    pytest.importorskip("tree_sitter_cpp")
    analysis = CSourceAnalyzer().analyze_sources(
        [("src/widget.cpp", CPP_SOURCE)], command_name="widget"
    )
    names = {item.name for item in [*analysis.primary_functions, *analysis.secondary_functions]}
    assert "main" in names
    assert "run" in names
    assert "check" in names
    assert analysis.call_chain["main"] == ["run"]
    assert analysis.call_chain["run"] == ["check"]


def test_http_import_analyze(tmp_path: Path):
    client = build_client(tmp_path)
    response = client.post(
        "/api/import/analyze",
        headers=auth(),
        json={"files": [{"path": "src/sample.c", "content": C_SOURCE}], "command_name": "sample"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["command_name"] == "sample"
    assert payload["call_chain"]["main"] == ["b"]


def test_http_import_infers_command_name_from_main_file(tmp_path: Path):
    client = build_client(tmp_path)
    response = client.post(
        "/api/import/analyze",
        headers=auth(),
        json={
            "files": [
                {"path": "src/helpers.c", "content": "static int helper(void) { return 1; }\n"},
                {"path": "src/alpha.c", "content": C_SOURCE},
            ]
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["command_name"] == "alpha"
    assert payload["call_chain"]["main"] == ["b"]


def test_http_import_rejects_unsupported_file(tmp_path: Path):
    client = build_client(tmp_path)
    response = client.post(
        "/api/import/analyze",
        headers=auth(),
        json={"files": [{"path": "README.md", "content": "# hello"}]},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unsupported_file"


def test_http_source_commands_lists_deep_pack_entries(tmp_path: Path):
    client = build_client(tmp_path)
    response = client.get("/api/source/commands", headers=auth())
    assert response.status_code == 200
    assert response.json()["commands"] == ["sample"]


def test_http_export_by_command(tmp_path: Path):
    client = build_client(tmp_path)
    response = client.post(
        "/api/export",
        headers=auth(),
        json={"format": "markdown", "lang": "zh", "command": "sample"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "sample-call-graph.md" in response.headers["content-disposition"]
    assert "```mermaid" in response.text


def test_http_export_accepts_a_custom_unicode_filename(tmp_path: Path):
    client = build_client(tmp_path)
    response = client.post(
        "/api/export",
        headers=auth(),
        json={"format": "txt", "lang": "zh", "filename": "运行报告", "command": "sample"},
    )
    assert response.status_code == 200
    disposition = response.headers["content-disposition"]
    assert "filename*=UTF-8''%E8%BF%90%E8%A1%8C%E6%8A%A5%E5%91%8A.txt" in disposition
    assert response.headers["content-type"].startswith("text/plain")


def test_http_export_inline_docx(tmp_path: Path):
    client = build_client(tmp_path)
    snapshot = client.get("/api/commands/sample", headers=auth()).json()
    response = client.post(
        "/api/export",
        headers=auth(),
        json={"format": "docx", "lang": "en", "analysis": snapshot["source_analysis"]},
    )
    assert response.status_code == 200
    assert response.content[:2] == b"PK"
    assert "attachment" in response.headers["content-disposition"]


def test_http_export_requires_analysis(tmp_path: Path):
    client = build_client(tmp_path)
    response = client.post("/api/export", headers=auth(), json={"format": "txt"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "missing_analysis"


def test_helper_name_is_not_mistaken_for_help():
    analysis = CSourceAnalyzer().analyze_sources(
        [("src/helper.c", "static int helper(void) { return 1; }\nint main(void) { return helper(); }\n")],
        command_name="helper",
    )
    helper = next(item for item in analysis.secondary_functions if item.name == "helper")
    assert "handles help" not in helper.purpose.lower()
    assert "帮助" not in helper.purpose_zh
