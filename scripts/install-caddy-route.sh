#!/usr/bin/env bash
set -euo pipefail

# Installs the carson.treehouse.gotabot.ai reverse-proxy route into Caddy
# and validates + reloads Caddy cleanly. Must be run with sudo.

CADDY_DIR="/usr/local/etc/caddy"
CADDYFILE="${CADDYFILE:-${CADDY_DIR}/Caddyfile}"
ENV_FILE="${CADDY_ENV_FILE:-${CADDY_DIR}/caddy.env}"
PORT="${CARSON_PORT:-8085}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run with sudo: sudo $0" >&2
  exit 1
fi

if [[ ! -f "${CADDYFILE}" ]]; then
  echo "ERROR: Caddyfile not found at ${CADDYFILE}" >&2
  exit 1
fi

# Load Cloudflare API token & Caddy XDG paths (same as /usr/local/etc/caddy/run-caddy.sh)
if [[ -f "${ENV_FILE}" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
  set +a
fi
export XDG_DATA_HOME="${XDG_DATA_HOME:-/usr/local/var/lib/caddy/data}"
export XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-/usr/local/var/lib/caddy/config}"

if grep -q "carson.treehouse.gotabot.ai" "${CADDYFILE}"; then
  echo "carson.treehouse.gotabot.ai is already configured in ${CADDYFILE}."
else
  BACKUP="${CADDYFILE}.bak.$(date '+%Y%m%d-%H%M%S')"
  cp -p "${CADDYFILE}" "${BACKUP}"
  echo "Backed up ${CADDYFILE} to ${BACKUP}"

  python3 - "${CADDYFILE}" "${PORT}" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
port = sys.argv[2]
txt = path.read_text()

block = f"""\t# Carson (Big Trees Brewing) running locally on hal (http://127.0.0.1:{port})
\t@carson host carson.treehouse.gotabot.ai
\thandle @carson {{
\t\treverse_proxy http://127.0.0.1:{port}
\t}}

"""

marker = "\thandle {\n\t\trespond \"Unknown treehouse host\" 404"
if marker not in txt:
    raise SystemExit("Could not locate fallback handle block in Caddyfile; please add @carson manually.")

path.write_text(txt.replace(marker, block + marker, 1))
PY
  echo "Added carson.treehouse.gotabot.ai -> http://127.0.0.1:${PORT} to ${CADDYFILE}"
fi

echo "Validating Caddyfile..."
/usr/local/bin/caddy validate --config "${CADDYFILE}" --adapter caddyfile

echo "Reloading Caddy..."
/usr/local/bin/caddy reload --config "${CADDYFILE}" --adapter caddyfile
echo "Done! https://carson.treehouse.gotabot.ai is now routed to http://127.0.0.1:${PORT}."
