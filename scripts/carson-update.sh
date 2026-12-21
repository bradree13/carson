#!/usr/bin/env bash
set -euo pipefail

trap '' HUP

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

export HOME="${HOME:-/Users/brad}"
LOG_DIR="${CARSON_LOG_DIR:-${HOME}/Library/Logs/carson}"
LOCK_DIR="${LOG_DIR}/update.lock"
SERVICE_LABEL="${CARSON_SERVICE_LABEL:-com.skullcreak.carson}"
SERVICE_PLIST="${HOME}/Library/LaunchAgents/${SERVICE_LABEL}.plist"
UID_NUM="$(id -u)"
PORT="${CARSON_PORT:-8085}"
HEALTH_URL="http://127.0.0.1:${PORT}/api/v1/health"

export PATH="/Users/brad/.gemini/antigravity-cli/bin:/Users/brad/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"
if [[ -d "${HOME}/.nvm/versions/node" ]]; then
  LATEST_NODE_BIN="$(ls -d "${HOME}"/.nvm/versions/node/*/bin 2>/dev/null | sort -V | tail -n 1 || true)"
  if [[ -n "${LATEST_NODE_BIN}" ]]; then
    export PATH="${LATEST_NODE_BIN}:${PATH}"
  fi
fi

export GIT_TERMINAL_PROMPT=0
export GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh -o BatchMode=yes -o ConnectTimeout=15}"

mkdir -p "${LOG_DIR}"

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] [carson-updater] $*"
}

if ! mkdir "${LOCK_DIR}" 2>/dev/null; then
  log "Another update appears to be running (lock: ${LOCK_DIR}); exiting."
  exit 0
fi
trap 'rmdir "${LOCK_DIR}" 2>/dev/null || true' EXIT

cd "${REPO_DIR}"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
LOCAL_SHA="$(git rev-parse HEAD)"

log "Checking origin/${BRANCH} for updates (current: ${LOCAL_SHA:0:7})..."
git fetch origin "${BRANCH}" --quiet
REMOTE_SHA="$(git rev-parse "origin/${BRANCH}")"

if [[ "${LOCAL_SHA}" == "${REMOTE_SHA}" ]]; then
  log "Already up to date at ${LOCAL_SHA:0:7}."
  exit 0
fi

log "Update found: ${LOCAL_SHA:0:7} -> ${REMOTE_SHA:0:7}. Pulling..."

STASHED=0
if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  git stash push -m "carson-auto-update-$(date '+%Y%m%d-%H%M%S')"
  STASHED=1
fi

if ! git pull --ff-only origin "${BRANCH}"; then
  log "ERROR: git pull --ff-only failed."
  if [[ "${STASHED}" -eq 1 ]]; then
    git stash pop || true
  fi
  exit 1
fi

if [[ "${STASHED}" -eq 1 ]]; then
  git stash pop || log "WARNING: git stash pop had conflicts; changes remain in git stash list."
fi

log "Syncing Python dependencies with uv..."
uv sync

log "Building frontend PWA..."
cd "${REPO_DIR}/frontend"
if ! npm ci --no-audit --no-fund; then
  npm install --no-audit --no-fund
fi
npm run build
cd "${REPO_DIR}"

log "Restarting launchd service ${SERVICE_LABEL}..."
if launchctl print "gui/${UID_NUM}/${SERVICE_LABEL}" >/dev/null 2>&1; then
  launchctl kickstart -k "gui/${UID_NUM}/${SERVICE_LABEL}"
elif [[ -f "${SERVICE_PLIST}" ]]; then
  launchctl bootstrap "gui/${UID_NUM}" "${SERVICE_PLIST}"
fi

log "Waiting for health check at ${HEALTH_URL}..."
for _ in $(seq 1 30); do
  if curl -fsS "${HEALTH_URL}" >/dev/null 2>&1; then
    log "Update complete (${LOCAL_SHA:0:7} -> ${REMOTE_SHA:0:7}); Carson is healthy on port ${PORT}."
    exit 0
  fi
  sleep 1
done

log "ERROR: Carson did not become healthy at ${HEALTH_URL} within 30 seconds."
exit 1
