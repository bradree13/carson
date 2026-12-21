#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Ensure common user tool locations (uv, agy, node/nvm) are on PATH
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ -d "$HOME/.nvm/versions/node" ]]; then
  LATEST_NODE_BIN="$(ls -d "$HOME"/.nvm/versions/node/*/bin 2>/dev/null | sort -V | tail -n 1 || true)"
  if [[ -n "$LATEST_NODE_BIN" ]]; then
    export PATH="$LATEST_NODE_BIN:$PATH"
  fi
fi

# Load optional .env overrides
if [[ -f "$SCRIPT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/.env"
  set +a
fi

HOST="${CARSON_HOST:-0.0.0.0}"
PORT="${CARSON_PORT:-8085}"
FORCE_BUILD=0
DEV_MODE=0

for arg in "$@"; do
  case "$arg" in
    --build) FORCE_BUILD=1 ;;
    --dev) DEV_MODE=1 ;;
    -h|--help)
      echo "Usage: ./run.sh [--build] [--dev]"
      echo "  --build   Rebuild the React PWA frontend before starting"
      echo "  --dev     Start FastAPI with --reload and Vite dev server"
      echo "Env vars: CARSON_HOST (default 0.0.0.0), CARSON_PORT (default 8085), CARSON_DB_PATH"
      exit 0
      ;;
  esac
done

if ! command -v uv >/dev/null 2>&1; then
  echo "Error: 'uv' is not installed or not on PATH. Install from https://docs.astral.sh/uv/" >&2
  exit 1
fi

# Ensure Python virtualenv is synced
if [[ ! -d "$SCRIPT_DIR/.venv" ]]; then
  echo "[Carson] Syncing Python dependencies with uv..."
  uv sync
fi

# Build frontend PWA if missing or --build requested (in non-dev mode)
if [[ "$DEV_MODE" -eq 0 && ( "$FORCE_BUILD" -eq 1 || ! -f "$SCRIPT_DIR/frontend/dist/index.html" ) ]]; then
  echo "[Carson] Building frontend PWA..."
  if [[ ! -d "$SCRIPT_DIR/frontend/node_modules" ]]; then
    (cd "$SCRIPT_DIR/frontend" && npm install)
  fi
  (cd "$SCRIPT_DIR/frontend" && npm run build)
fi

LAN_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}' || true)"

echo "=========================================="
echo "  Carson — Big Trees Brewing"
echo "  Local:  http://localhost:${PORT}"
if [[ -n "$LAN_IP" ]]; then
  echo "  Phone:  http://${LAN_IP}:${PORT}"
fi
echo "=========================================="

if [[ "$DEV_MODE" -eq 1 ]]; then
  echo "[Carson] Starting in DEV mode (FastAPI --reload on :${PORT}, Vite on :5173)..."
  uv run uvicorn carson.main:app --host "$HOST" --port "$PORT" --reload &
  API_PID=$!
  trap 'kill "$API_PID" 2>/dev/null || true' EXIT INT TERM
  cd "$SCRIPT_DIR/frontend"
  npm run dev -- --host
else
  exec uv run uvicorn carson.main:app --host "$HOST" --port "$PORT"
fi
