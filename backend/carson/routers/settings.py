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
from carson.schemas import SettingsPayload, WaterEquationsSettings

router = APIRouter(prefix="/api/v1", tags=["settings"])


def load_water_equations_settings(conn: sqlite3.Connection) -> tuple[WaterEquationsSettings, bool]:
    """Return (WaterEquationsSettings, is_customized) from app_settings, falling back to default equipment profile."""
    row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'water_equations'").fetchone()
    if row and row["value_json"]:
        try:
            return WaterEquationsSettings(**json.loads(row["value_json"])), True
        except Exception:
            pass

    eq = conn.execute("SELECT * FROM equipment_profiles ORDER BY is_default DESC LIMIT 1").fetchone()
    if eq:
        return (
            WaterEquationsSettings(
                trub_chiller_loss_ml=float(eq["trub_chiller_loss_ml"]),
                boil_off_rate_ml_hr=float(eq["boil_off_rate_ml_hr"]),
                mash_tun_deadspace_ml=float(eq["mash_tun_deadspace_ml"]),
                grain_absorption_ml_g=float(eq["grain_absorption_ml_g"]),
                water_to_grist_ml_g=float(eq["water_to_grist_ml_g"]),
                grain_temp_c=20.0,
                strike_temp_constant=0.2,
                sparge_temp_c=float(eq["default_sparge_temp_c"]),
                no_sparge=bool(eq["no_sparge"]),
            ),
            False,
        )
    return WaterEquationsSettings(), False


def apply_water_equations_to_equipment(
    eq: dict,
    water_eq: WaterEquationsSettings,
    is_customized: bool,
) -> dict:
    """Apply saved water equation settings onto an equipment profile dict for water/mash calculation."""
    out = dict(eq)
    if is_customized:
        out["trub_chiller_loss_ml"] = water_eq.trub_chiller_loss_ml
        out["boil_off_rate_ml_hr"] = water_eq.boil_off_rate_ml_hr
        out["mash_tun_deadspace_ml"] = water_eq.mash_tun_deadspace_ml
        out["grain_absorption_ml_g"] = water_eq.grain_absorption_ml_g
        out["water_to_grist_ml_g"] = water_eq.water_to_grist_ml_g
        out["default_sparge_temp_c"] = water_eq.sparge_temp_c
        out["no_sparge"] = water_eq.no_sparge
    return out


def load_aha_credentials(conn: sqlite3.Connection) -> tuple[str, str]:
    """Return (username, password) from app_settings['aha'] (server-side only)."""
    row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'aha'").fetchone()
    if not row or not row["value_json"]:
        return "", ""
    try:
        data = json.loads(row["value_json"])
        return str(data.get("username") or "").strip(), str(data.get("password") or "")
    except Exception:
        return "", ""


@router.get("/settings", response_model=SettingsPayload)
def get_settings() -> SettingsPayload:
    with get_db() as conn:
        rows = conn.execute("SELECT key, value_json FROM app_settings").fetchall()
        water_eq, _ = load_water_equations_settings(conn)
    data = {r["key"]: json.loads(r["value_json"]) for r in rows}

    # Never expose raw Brewfather API key or AHA password back to browser JS
    bf = dict(data.get("brewfather") or {})
    api_key = bf.get("api_key") or ""
    bf["has_api_key"] = bool(api_key)
    bf["api_key"] = ""

    aha = dict(data.get("aha") or {})
    aha_pw = aha.get("password") or ""
    aha["username"] = str(aha.get("username") or "")
    aha["has_password"] = bool(aha_pw)
    aha["password"] = ""

    return SettingsPayload(
        units=data.get("units") or {"unit_system": "imperial", "hop_unit": "oz", "color_unit": "lovibond", "gravity_unit": "sg"},
        brewery=data.get("brewery") or {"name": "Big Trees Brewing", "default_author": "Big Trees Brewing"},
        brewfather=bf,
        aha=aha,
        water_equations=water_eq,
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

        if payload.aha:
            existing_row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'aha'").fetchone()
            existing_aha = json.loads(existing_row["value_json"]) if existing_row else {}
            clear_pw = bool(payload.aha.get("clear_password"))
            new_pw = "" if clear_pw else (payload.aha.get("password") or existing_aha.get("password", ""))
            new_aha = {
                "username": str(payload.aha.get("username", existing_aha.get("username", ""))).strip(),
                "password": str(new_pw),
            }
            conn.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at) VALUES ('aha', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (json.dumps(new_aha), now),
            )

        if payload.water_equations is not None:
            conn.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at) VALUES ('water_equations', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (json.dumps(payload.water_equations.model_dump()), now),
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
