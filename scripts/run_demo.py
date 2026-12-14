"""兼容垫片：analyze 快捷入口。保留旧路径 scripts/run_demo.py。"""

import importlib
import sys
from pathlib import Path

_PROJECT_ROOT = str(Path(__file__).resolve().parents[1])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

main = importlib.import_module("knowgraph.interfaces.cli").main

if __name__ == "__main__":
    sys.argv = [sys.argv[0], "analyze"] + sys.argv[1:]
    main()
