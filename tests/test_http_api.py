from pathlib import Path

from fastapi.testclient import TestClient

from knowgraph.domain.models import CommandSnapshot
from knowgraph.infrastructure.live_collector import LiveCommandData
from knowgraph.infrastructure.snapshot_repository import SQLiteSnapshotRepository
from knowgraph.infrastructure.sqlite_graph_store import SQLiteGraphStore
from knowgraph.interfaces.http_api import create_app

TOKEN = "test-token"

CHEATSHEET = {
    "slug": "logs",
    "title": {"zh": "日志排查", "en": "Log triage"},
    "hint": {"zh": "找错误", "en": "Find errors"},
    "items": [
        {"command": "grep -n ERROR app.log", "note": {"zh": "定位错误", "en": "Find errors"}}
    ],
}


def build_snapshots() -> list[CommandSnapshot]:
    return [
        CommandSnapshot(
            name="grep",
            summary="search patterns",
            description="search files for patterns",
            description_zh="搜索模式",
            category="Text Processing",
            relations={"similar": ["find"], "complementary": ["sort"], "alternative": ["cmp"]},
        ),
        CommandSnapshot(
            name="find",
            summary="find files",
            description="search files in directories",
            category="File Management",
            relations={"similar": ["grep"], "complementary": ["xargs"]},
        ),
        CommandSnapshot(
            name="sort",
            summary="sort lines",
            description="sort text lines",
            category="Text Processing",
        ),
        CommandSnapshot(
            name="xargs",
            summary="run commands",
            description="execute arguments as a command",
            category="File Management",
        ),
        CommandSnapshot(
            name="cmp",
            summary="compare files",
            description="compare two files byte by byte",
            category="Text Processing",
            relations={"alternative": ["grep"]},
        ),
    ]


class FakeCollector:
    def __init__(self, data: LiveCommandData):
        self.data = data

    def collect(self, name: str) -> LiveCommandData:
        return self.data


def build_app(tmp_path: Path, collector=None, allowed_hosts=("testserver",), web_root=None):
    knowledge = tmp_path / "knowledge.db"
    local = tmp_path / "local.db"
    graph = tmp_path / "graph.db"
    snapshots = build_snapshots()
    SQLiteSnapshotRepository.build_knowledge_db(
        knowledge, snapshots, pack_version="test-pack", cheatsheets=[CHEATSHEET]
    )
    SQLiteGraphStore(str(graph)).rebuild(snapshots)
    app = create_app(
        knowledge_db=str(knowledge),
        local_db=str(local),
        graph_db=str(graph),
        web_root=web_root,
        token=TOKEN,
        allowed_hosts=list(allowed_hosts),
        collector=collector,
    )
    return app, knowledge, local, graph


def client(tmp_path: Path, **kwargs) -> TestClient:
    app, _knowledge, _local, _graph = build_app(tmp_path, **kwargs)
    return TestClient(app)


def auth() -> dict:
    return {"X-KnowGraph-Token": TOKEN}


def test_token_is_required_for_api(tmp_path: Path):
    test_client = client(tmp_path)
    response = test_client.get("/api/commands")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"

    assert test_client.get("/api/commands", headers=auth()).status_code == 200
    bearer = {"Authorization": f"Bearer {TOKEN}"}
    assert test_client.get("/api/commands", headers=bearer).status_code == 200

    wrong = test_client.get("/api/commands", headers={"X-KnowGraph-Token": "nope"})
    assert wrong.status_code == 401


def test_meta_commands_and_search(tmp_path: Path):
    test_client = client(tmp_path)
    meta = test_client.get("/api/meta", headers=auth()).json()
    assert meta["pack"]["pack_version"] == "test-pack"
    assert meta["graph"]["engine"] == "sqlite-cte"

    commands = test_client.get("/api/commands", headers=auth()).json()["commands"]
    assert commands == ["cmp", "find", "grep", "sort", "xargs"]

    hits = test_client.get("/api/search", params={"q": "patterns"}, headers=auth()).json()["hits"]
    assert [hit["name"] for hit in hits] == ["grep"]
    assert hits[0]["summary_zh"] == "搜索模式"
    command_hits = test_client.get(
        "/api/search", params={"q": "gr", "scope": "command"}, headers=auth()
    ).json()["hits"]
    assert [hit["name"] for hit in command_hits] == ["grep"]
    function_hits = test_client.get(
        "/api/search", params={"q": "patterns", "scope": "function"}, headers=auth()
    ).json()["hits"]
    assert [hit["name"] for hit in function_hits] == ["grep"]

    suggestions = test_client.get("/api/suggest", params={"prefix": "gr"}, headers=auth()).json()
    assert suggestions["suggestions"] == ["grep"]


def test_snapshot_detail_and_errors(tmp_path: Path):
    test_client = client(tmp_path)
    detail = test_client.get("/api/commands/grep", headers=auth()).json()
    assert detail["name"] == "grep"
    assert detail["description_zh"] == "搜索模式"

    missing = test_client.get("/api/commands/nope", headers=auth())
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "command_not_found"


def test_cheatsheet_endpoints(tmp_path: Path):
    test_client = client(tmp_path)
    sheets = test_client.get("/api/cheatsheets", headers=auth()).json()["cheatsheets"]
    assert [sheet["slug"] for sheet in sheets] == ["logs"]

    detail = test_client.get("/api/cheatsheets/logs", headers=auth()).json()
    assert detail["title"]["zh"] == "日志排查"

    missing = test_client.get("/api/cheatsheets/nope", headers=auth())
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "cheatsheet_not_found"


def test_graph_endpoints(tmp_path: Path):
    test_client = client(tmp_path)

    neighborhood = test_client.get("/api/graph/neighborhood/grep", headers=auth()).json()
    ids = {node["id"] for node in neighborhood["nodes"]}
    assert {"grep", "find"} <= ids

    graph_view = test_client.get("/api/commands/grep/graph", headers=auth()).json()
    assert graph_view["command"] == "grep"

    path = test_client.get(
        "/api/graph/path", params={"source": "find", "target": "sort"}, headers=auth()
    ).json()
    assert path["found"] is True
    assert path["path"][0] == "find" and path["path"][-1] == "sort"

    pipelines = test_client.get("/api/graph/pipelines/find", headers=auth()).json()["pipelines"]
    assert any("xargs" in pipeline["commands"] for pipeline in pipelines)

    alternatives = test_client.get("/api/graph/alternatives/grep", headers=auth()).json()["alternatives"]
    assert [item["name"] for item in alternatives] == ["cmp"]

    clusters = test_client.get(
        "/api/graph/clusters", params={"by": "category"}, headers=auth()
    ).json()["clusters"]
    assert any(cluster["key"] == "Text Processing" for cluster in clusters)


def test_get_has_no_side_effects(tmp_path: Path):
    test_client = client(tmp_path)
    response = test_client.get("/api/refresh/grep", headers=auth())
    assert response.status_code == 405


def test_refresh_posts_local_overlay(tmp_path: Path):
    data = LiveCommandData(
        name="grep",
        tldr_content="# grep\n\n> Search text patterns.\n\n- Example:\n\n`grep x file`\n",
    )
    app, knowledge, local, _graph = build_app(tmp_path, collector=FakeCollector(data))
    test_client = TestClient(app)
    response = test_client.post("/api/refresh/grep", headers=auth())
    assert response.status_code == 200
    body = response.json()
    assert body["summary"] == "Search text patterns."
    assert body["examples"] == ["grep x file"]

    repository = SQLiteSnapshotRepository(str(knowledge), str(local))
    merged = repository.load_snapshot("grep")
    assert merged is not None
    assert merged.description == "Search text patterns."
    assert merged.relations == {"similar": ["find"], "complementary": ["sort"], "alternative": ["cmp"]}


def test_host_and_origin_validation(tmp_path: Path):
    app, _knowledge, _local, _graph = build_app(tmp_path, allowed_hosts=("allowed.test",))

    good = TestClient(app, base_url="http://allowed.test")
    assert good.get("/api/commands", headers=auth()).status_code == 200

    bad_host = TestClient(app, base_url="http://evil.test")
    response = bad_host.get("/api/commands", headers=auth())
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_host"

    bad_origin = good.get(
        "/api/commands", headers={**auth(), "Origin": "http://evil.test"}
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["error"]["code"] == "invalid_origin"


def test_index_page_injects_session_token(tmp_path: Path):
    web_root = tmp_path / "web"
    web_root.mkdir()
    (web_root / "index.html").write_text("<html><head></head><body></body></html>", encoding="utf-8")
    test_client = client(tmp_path, web_root=web_root)
    response = test_client.get("/")
    assert response.status_code == 200
    assert f'window.__KNOWGRAPH_TOKEN__ = "{TOKEN}"' in response.text
