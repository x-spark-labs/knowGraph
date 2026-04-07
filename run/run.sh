#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

find_python_bin() {
  if [[ -n "${PYTHON_BIN:-}" ]]; then
    echo "$PYTHON_BIN"
    return 0
  fi

  if [[ -x ".venv/bin/python" ]]; then
    echo ".venv/bin/python"
    return 0
  fi

  if command -v python3 >/dev/null 2>&1; then
    command -v python3
    return 0
  fi

  if command -v python >/dev/null 2>&1; then
    command -v python
    return 0
  fi

  return 1
}

PYTHON_BIN="$(find_python_bin || true)"
SOURCE_FILE="${1:-samples/grep.c}"
MAN_FILE="${MAN_FILE:-scripts/demo_man_grep.txt}"
DB_PATH="${DB_PATH:-data/knowgraph.db}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"

if [[ -z "$PYTHON_BIN" ]]; then
  echo "Python executable not found."
  echo "Tried: PYTHON_BIN, .venv/bin/python, python3, python"
  echo "You can override it like this if needed:"
  echo "  PYTHON_BIN=/path/to/python bash run/run.sh"
  exit 1
fi

if [[ ! -f "$SOURCE_FILE" ]]; then
  echo "Source file not found: $SOURCE_FILE"
  echo "Pass a local C source file explicitly, for example:"
  echo "  bash run/run.sh /path/to/your-command.c"
  exit 1
fi

echo "==> Using Python: $PYTHON_BIN"
echo "==> Analyze source file"
"$PYTHON_BIN" scripts/knowgraph.py analyze \
  "$SOURCE_FILE" \
  --man-file "$MAN_FILE" \
  --related find sed awk \
  --db-path "$DB_PATH"

echo
echo "==> Start web UI"
echo "Open: http://$HOST:$PORT"
"$PYTHON_BIN" scripts/knowgraph.py web \
  --db-path "$DB_PATH" \
  --host "$HOST" \
  --port "$PORT"
