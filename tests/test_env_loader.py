import os

from scripts.common import load_env_file


def test_load_env_file_sets_missing_values(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("NEO4J_URL=http://127.0.0.1:7474\nNEO4J_USERNAME=neo4j\n", encoding="utf-8")
    monkeypatch.delenv("NEO4J_URL", raising=False)
    monkeypatch.delenv("NEO4J_USERNAME", raising=False)

    loaded = load_env_file(str(env_file))

    assert loaded["NEO4J_URL"] == "http://127.0.0.1:7474"
    assert os.environ["NEO4J_USERNAME"] == "neo4j"
