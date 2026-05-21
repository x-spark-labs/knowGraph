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

load_env_file() {
  local env_file="${1:-.env}"
  if [[ ! -f "$env_file" ]]; then
    return 0
  fi

  while IFS= read -r raw_line || [[ -n "$raw_line" ]]; do
    local line key value
    line="${raw_line#"${raw_line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"
    if [[ -z "$line" || "$line" == \#* || "$line" != *=* ]]; then
      continue
    fi
    key="${line%%=*}"
    value="${line#*=}"
    key="${key%"${key##*[![:space:]]}"}"
    value="${value#"${value%%[![:space:]]*}"}"
    value="${value%\"}"
    value="${value#\"}"
    value="${value%\'}"
    value="${value#\'}"
    if [[ -n "$key" && -z "${!key:-}" ]]; then
      export "$key=$value"
    fi
  done < "$env_file"
}

neo4j_http_available() {
  local url="${NEO4J_URL:-http://127.0.0.1:7474}"
  if command -v curl >/dev/null 2>&1; then
    curl --silent --fail --max-time 3 "$url" >/dev/null 2>&1
    return $?
  fi

  "$PYTHON_BIN" - "$url" <<'PY' >/dev/null 2>&1
import sys
import urllib.request

try:
    urllib.request.urlopen(sys.argv[1], timeout=3).read(1)
except Exception:
    raise SystemExit(1)
PY
}

detect_platform() {
  local kernel
  kernel="$(uname -s 2>/dev/null || echo unknown)"
  case "$kernel" in
    Darwin)
      echo "macos"
      ;;
    Linux)
      if grep -qi microsoft /proc/version 2>/dev/null; then
        echo "wsl"
      else
        echo "linux"
      fi
      ;;
    MINGW*|MSYS*|CYGWIN*)
      echo "windows"
      ;;
    *)
      echo "unknown"
      ;;
  esac
}

windows_command_exists() {
  command -v "$1" >/dev/null 2>&1 || command -v "$1.exe" >/dev/null 2>&1
}

start_local_neo4j() {
  local platform
  platform="$(detect_platform)"

  case "$platform" in
    macos)
      if command -v brew >/dev/null 2>&1 && brew list neo4j >/dev/null 2>&1; then
        brew services start neo4j >/dev/null 2>&1 || true
      fi
      ;;
    linux|wsl)
      if command -v systemctl >/dev/null 2>&1; then
        sudo systemctl start neo4j >/dev/null 2>&1 || true
      fi
      if command -v service >/dev/null 2>&1; then
        sudo service neo4j start >/dev/null 2>&1 || true
      fi
      ;;
    windows)
      if windows_command_exists powershell; then
        powershell.exe -NoProfile -Command "Start-Service neo4j -ErrorAction SilentlyContinue" >/dev/null 2>&1 || true
      fi
      ;;
  esac

  if command -v neo4j >/dev/null 2>&1; then
    neo4j start >/dev/null 2>&1 || true
  fi
}

wait_for_neo4j() {
  local attempts="${1:-20}"
  local index
  for ((index = 1; index <= attempts; index++)); do
    if neo4j_http_available; then
      return 0
    fi
    sleep 1
  done
  return 1
}

find_available_port() {
  local host="$1"
  local start_port="$2"
  "$PYTHON_BIN" - "$host" "$start_port" <<'PY'
import socket
import sys

host = sys.argv[1]
port = int(sys.argv[2])
for candidate in range(port, port + 100):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.2)
        if sock.connect_ex((host, candidate)) != 0:
            print(candidate)
            raise SystemExit(0)
raise SystemExit(1)
PY
}

install_local_neo4j() {
  local platform
  platform="$(detect_platform)"

  case "$platform" in
    macos)
      install_neo4j_macos
      ;;
    linux|wsl)
      install_neo4j_linux
      ;;
    windows)
      install_neo4j_windows
      ;;
    *)
      echo "Unsupported platform for automatic Neo4j installation: $(uname -s 2>/dev/null || echo unknown)"
      return 1
      ;;
  esac

  if command -v neo4j-admin >/dev/null 2>&1; then
    neo4j-admin dbms set-initial-password "${NEO4J_PASSWORD:-knowgraph2026}" >/dev/null 2>&1 || true
  fi

  start_local_neo4j
}

install_neo4j_macos() {
  if ! command -v brew >/dev/null 2>&1; then
    echo "Homebrew not found; skip automatic Neo4j installation on macOS."
    echo "Install Neo4j Desktop or Neo4j Server manually, then keep NEO4J_URL=${NEO4J_URL:-http://127.0.0.1:7474}."
    return 1
  fi

  if ! brew list neo4j >/dev/null 2>&1; then
    echo "==> Install Neo4j with Homebrew"
    brew install neo4j
  fi
}

install_neo4j_linux() {
  if command -v apt-get >/dev/null 2>&1; then
    echo "==> Install Neo4j with apt"
    sudo apt-get update
    sudo apt-get install -y wget gnupg ca-certificates
    sudo mkdir -p /etc/apt/keyrings
    wget -O - https://debian.neo4j.com/neotechnology.gpg.key | sudo gpg --dearmor --yes -o /etc/apt/keyrings/neotechnology.gpg
    echo "deb [signed-by=/etc/apt/keyrings/neotechnology.gpg] https://debian.neo4j.com stable latest" | sudo tee /etc/apt/sources.list.d/neo4j.list >/dev/null
    sudo apt-get update
    sudo apt-get install -y neo4j
    return 0
  fi

  if command -v dnf >/dev/null 2>&1; then
    echo "==> Try installing Neo4j with dnf"
    sudo dnf install -y neo4j && return 0
  fi

  if command -v yum >/dev/null 2>&1; then
    echo "==> Try installing Neo4j with yum"
    sudo yum install -y neo4j && return 0
  fi

  if command -v pacman >/dev/null 2>&1; then
    echo "==> Try installing Neo4j with pacman"
    sudo pacman -S --noconfirm neo4j && return 0
  fi

  echo "No supported Linux package manager found for automatic Neo4j installation."
  echo "Install Neo4j Server manually, then keep NEO4J_URL=${NEO4J_URL:-http://127.0.0.1:7474}."
  return 1
}

install_neo4j_windows() {
  if windows_command_exists winget; then
    echo "==> Install Neo4j Desktop with winget"
    winget.exe install --id Neo4j.Neo4jDesktop -e --source winget
    echo "Neo4j Desktop is installed. Create and start a local DBMS in Neo4j Desktop if ${NEO4J_URL:-http://127.0.0.1:7474} is still unreachable."
    return 0
  fi

  if windows_command_exists choco; then
    echo "==> Try installing Neo4j with Chocolatey"
    choco.exe install neo4j-community -y || choco install neo4j-community -y
    return 0
  fi

  echo "Neither winget nor Chocolatey was found; skip automatic Neo4j installation on Windows."
  echo "Install Neo4j Desktop manually, create a local DBMS, and keep NEO4J_URL=${NEO4J_URL:-http://127.0.0.1:7474}."
  return 1
}

neo4j_installed() {
  case "$(detect_platform)" in
    macos)
      command -v neo4j >/dev/null 2>&1 || { command -v brew >/dev/null 2>&1 && brew list neo4j >/dev/null 2>&1; }
      ;;
    linux|wsl)
      command -v neo4j >/dev/null 2>&1 || dpkg -s neo4j >/dev/null 2>&1 || rpm -q neo4j >/dev/null 2>&1 || pacman -Q neo4j >/dev/null 2>&1
      ;;
    windows)
      command -v neo4j >/dev/null 2>&1 || windows_command_exists neo4j || { windows_command_exists winget && winget.exe list --id Neo4j.Neo4jDesktop -e >/dev/null 2>&1; }
      ;;
    *)
      command -v neo4j >/dev/null 2>&1
      ;;
  esac
}

ensure_local_neo4j() {
  if neo4j_http_available; then
    echo "==> Neo4j is running at ${NEO4J_URL:-http://127.0.0.1:7474}"
    return 0
  fi

  if neo4j_installed; then
    echo "==> Start existing local Neo4j"
    start_local_neo4j
  else
    install_local_neo4j || return 1
  fi

  if wait_for_neo4j; then
    echo "==> Neo4j is ready at ${NEO4J_URL:-http://127.0.0.1:7474}"
    return 0
  fi

  echo "Neo4j was installed or started, but ${NEO4J_URL:-http://127.0.0.1:7474} is not reachable yet."
  return 1
}

PYTHON_BIN="$(find_python_bin || true)"
SOURCE_FILE="${1:-samples/grep.c}"
MAN_FILE="${MAN_FILE:-scripts/demo_man_grep.txt}"
DB_PATH="${DB_PATH:-data/knowgraph.db}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
COMMAND_NAME="${COMMAND_NAME:-$(basename "$SOURCE_FILE" .c)}"
USE_LIVE_COMMAND_DATA="${USE_LIVE_COMMAND_DATA:-1}"
AUTO_CONFIGURE_NEO4J="${AUTO_CONFIGURE_NEO4J:-1}"
AUTO_INSTALL_NEO4J="${AUTO_INSTALL_NEO4J:-1}"
AUTO_SYNC_NEO4J="${AUTO_SYNC_NEO4J:-1}"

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
if [[ "$AUTO_CONFIGURE_NEO4J" == "1" ]]; then
  echo "==> Ensure Neo4j local configuration"
  "$PYTHON_BIN" scripts/knowgraph.py configure-neo4j >/dev/null
  load_env_file ".env"

  if [[ "$AUTO_INSTALL_NEO4J" == "1" ]]; then
    ensure_local_neo4j || true
  fi
fi

echo "==> Analyze source file"
ANALYZE_ARGS=("$SOURCE_FILE" --db-path "$DB_PATH")
if [[ -f "$MAN_FILE" && "$USE_LIVE_COMMAND_DATA" != "1" ]]; then
  ANALYZE_ARGS+=(--man-file "$MAN_FILE")
fi
if [[ "$USE_LIVE_COMMAND_DATA" == "1" ]]; then
  ANALYZE_ARGS+=(--live-command-data --command-name "$COMMAND_NAME")
else
  ANALYZE_ARGS+=(--related find sed awk)
fi
"$PYTHON_BIN" scripts/knowgraph.py analyze "${ANALYZE_ARGS[@]}" >/dev/null
echo "Saved graph data to SQLite: $DB_PATH"

if [[ "$AUTO_SYNC_NEO4J" == "1" ]] && neo4j_http_available; then
  echo "==> Sync graph data to Neo4j"
  if "$PYTHON_BIN" scripts/knowgraph.py sync-neo4j --all --db-path "$DB_PATH" >/dev/null; then
    echo "Synced graph data to Neo4j."
  else
    echo "Neo4j is reachable, but sync failed. Check NEO4J_USERNAME/NEO4J_PASSWORD in .env."
  fi
fi

echo
echo "==> Start web UI"
AVAILABLE_PORT="$(find_available_port "$HOST" "$PORT")"
if [[ "$AVAILABLE_PORT" != "$PORT" ]]; then
  echo "Port $PORT is in use; using $AVAILABLE_PORT instead."
  PORT="$AVAILABLE_PORT"
fi
echo "Open: http://$HOST:$PORT"
"$PYTHON_BIN" scripts/knowgraph.py web \
  --db-path "$DB_PATH" \
  --host "$HOST" \
  --port "$PORT"
