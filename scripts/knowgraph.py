"""兼容垫片：保留旧的 scripts.knowgraph 入口。新入口请使用 `knowgraph` 命令。"""

import importlib
import sys
from pathlib import Path

# 脚本所在目录位于 sys.path[0]，本文件与包同名会遮蔽包导入；
# 先把项目根目录放到最前，保证解析到 knowgraph 包。
_PROJECT_ROOT = str(Path(__file__).resolve().parents[1])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

main = importlib.import_module("knowgraph.interfaces.cli").main

if __name__ == "__main__":
    main()
