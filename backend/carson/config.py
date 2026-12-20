from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT_DIR / "data"
DEFAULT_DB_PATH = DEFAULT_DATA_DIR / "carson.db"
FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"


def get_db_path() -> Path:
    raw = os.environ.get("CARSON_DB_PATH")
    path = Path(raw).expanduser() if raw else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_host() -> str:
    return os.environ.get("CARSON_HOST", "0.0.0.0")


def get_port() -> int:
    return int(os.environ.get("CARSON_PORT", "8080"))
