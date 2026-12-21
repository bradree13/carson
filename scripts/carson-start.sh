#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

export HOME="${HOME:-/Users/brad}"
export CARSON_HOST="${CARSON_HOST:-0.0.0.0}"
export CARSON_PORT="${CARSON_PORT:-8085}"

exec "${REPO_DIR}/run.sh"
