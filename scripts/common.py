"""兼容垫片：保留旧的 scripts.common 导入路径。新代码请使用 knowgraph.config。"""

from knowgraph.config import (
    DEFAULT_NEO4J_ENV,
    PROJECT_ROOT,
    ensure_neo4j_env,
    load_env_file,
)

__all__ = ["DEFAULT_NEO4J_ENV", "PROJECT_ROOT", "ensure_neo4j_env", "load_env_file"]
