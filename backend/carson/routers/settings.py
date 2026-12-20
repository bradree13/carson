from __future__ import annotations

import json
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks
from fastapi.responses import FileResponse

from carson.config import get_db_path
from carson.db import get_db, utc_now
from carson.schemas import SettingsPayload

router = APIRouter(prefix="/api/v1", tags=["settings"])


@router.get("/settings", response_model=SettingsPayload)
def get_settings() -> SettingsPayload:
    with get_db() as conn:
        rows = conn.execute("SELECT key, value_json FROM app_settings").fetchall()
    data = {r["key"]: json.loads(r["value_json"]) for r in rows}

    # Never expose raw Brewfather API key back to browser JS
    bf = dict(data.get("brewfather") or {})
    api_key = bf.get("api_key") or ""
    bf["has_api_key"] = bool(api_key)
    bf["api_key"] = ""

    return SettingsPayload(
        units=data.get("units") or {"unit_system": "imperial", "hop_unit": "oz", "color_unit": "lovibond", "gravity_unit": "sg"},
        brewery=data.get("brewery") or {"name": "Big Trees Brewing", "default_author": "Big Trees Brewing"},
        brewfather=bf,
    )


@router.put("/settings", response_model=SettingsPayload)
def update_settings(payload: SettingsPayload) -> SettingsPayload:
    now = utc_now()
    with get_db() as conn:
        for key, value in [("units", payload.units), ("brewery", payload.brewery)]:
            if value:
                conn.execute(
                    """
                    INSERT INTO app_settings (key, value_json, updated_at) VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                    """,
                    (key, json.dumps(value), now),
                )

        if payload.brewfather:
            existing_row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'brewfather'").fetchone()
            existing_bf = json.loads(existing_row["value_json"]) if existing_row else {}
            new_bf = {
                "user_id": payload.brewfather.get("user_id", existing_bf.get("user_id", "")),
                "api_key": payload.brewfather.get("api_key") or existing_bf.get("api_key", ""),
            }
            conn.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at) VALUES ('brewfather', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (json.dumps(new_bf), now),
            )
    return get_settings()


@router.get("/backup/download")
def download_sqlite_backup(background_tasks: BackgroundTasks) -> FileResponse:
    """Create a consistent online SQLite backup snapshot and stream it to the client."""
    src_path = get_db_path()
    tmp = tempfile.NamedTemporaryFile(prefix="carson-backup-", suffix=".db", delete=False)
    tmp_path = Path(tmp.name)
    tmp.close()

    src_conn = sqlite3.connect(str(src_path))
    dst_conn = sqlite3.connect(str(tmp_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    background_tasks.add_task(lambda p: p.unlink(missing_ok=True), tmp_path)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return FileResponse(
        path=str(tmp_path),
        media_type="application/octet-stream",
        filename=f"carson-backup-{stamp}.db",
    )
