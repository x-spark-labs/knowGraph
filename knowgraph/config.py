import os
from pathlib import Path
from typing import Dict

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_env_file(env_path: str = ".env") -> Dict[str, str]:
    path = PROJECT_ROOT / env_path
    loaded: Dict[str, str] = {}
    if not path.exists():
        return loaded

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
        loaded[key] = os.environ.get(key, value)
    return loaded


# Default Neo4j credentials for local development only.
# Change NEO4J_PASSWORD in .env before exposing the service on a network.
DEFAULT_NEO4J_ENV = {
    "NEO4J_URL": "http://127.0.0.1:7474",
    "NEO4J_USERNAME": "neo4j",
    "NEO4J_PASSWORD": "knowgraph2026",
    "NEO4J_DATABASE": "neo4j",
}


def ensure_neo4j_env(env_path: str = ".env") -> Dict[str, str]:
    path = PROJECT_ROOT / env_path
    file_values = load_env_file(env_path)
    existing = {
        key: os.environ.get(key, file_values.get(key, ""))
        for key in DEFAULT_NEO4J_ENV
        if os.environ.get(key) or file_values.get(key)
    }
    merged = {**DEFAULT_NEO4J_ENV, **existing}
    missing = [key for key in DEFAULT_NEO4J_ENV if key not in existing]

    if missing:
        prefix = "\n" if path.exists() and path.read_text(encoding="utf-8").strip() else ""
        lines = [f"{key}={DEFAULT_NEO4J_ENV[key]}" for key in missing]
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as file:
            file.write(prefix + "\n".join(lines) + "\n")
        for key in missing:
            os.environ.setdefault(key, DEFAULT_NEO4J_ENV[key])

    return merged
