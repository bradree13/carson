from __future__ import annotations

import sqlite3
from fastapi import APIRouter, HTTPException

from carson.db import get_db, new_id, utc_now
from carson.schemas import (
    EquipmentProfileIn,
    EquipmentProfileOut,
    StorageLocationIn,
    StorageLocationOut,
    VendorIn,
    VendorOut,
    VesselIn,
    VesselOut,
)

router = APIRouter(prefix="/api/v1", tags=["equipment"])


# ---------------------------------------------------------------------------
# Equipment Profiles
# ---------------------------------------------------------------------------

def _row_to_equipment(row: sqlite3.Row) -> EquipmentProfileOut:
    d = dict(row)
    d["no_sparge"] = bool(d["no_sparge"])
    d["is_default"] = bool(d["is_default"])
    return EquipmentProfileOut(**d)


@router.get("/equipment-profiles", response_model=list[EquipmentProfileOut])
def list_equipment_profiles() -> list[EquipmentProfileOut]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM equipment_profiles ORDER BY is_default DESC, name ASC"
        ).fetchall()
    return [_row_to_equipment(r) for r in rows]


@router.post("/equipment-profiles", response_model=EquipmentProfileOut, status_code=201)
def create_equipment_profile(payload: EquipmentProfileIn) -> EquipmentProfileOut:
    eid = new_id()
    now = utc_now()
    try:
        with get_db() as conn:
            if payload.is_default:
                conn.execute("UPDATE equipment_profiles SET is_default = 0")
            conn.execute(
                """
                INSERT INTO equipment_profiles (
                    id, name, batch_size_ml, boil_time_min, boil_off_rate_ml_hr,
                    trub_chiller_loss_ml, mash_tun_deadspace_ml, grain_absorption_ml_g,
                    water_to_grist_ml_g, no_sparge, mash_efficiency_pct,
                    brewhouse_efficiency_pct, default_mash_out_temp_c, default_sparge_temp_c,
                    is_default, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    eid, payload.name, payload.batch_size_ml, payload.boil_time_min,
                    payload.boil_off_rate_ml_hr, payload.trub_chiller_loss_ml,
                    payload.mash_tun_deadspace_ml, payload.grain_absorption_ml_g,
                    payload.water_to_grist_ml_g, int(payload.no_sparge),
                    payload.mash_efficiency_pct, payload.brewhouse_efficiency_pct,
                    payload.default_mash_out_temp_c, payload.default_sparge_temp_c,
                    int(payload.is_default), payload.notes, now, now,
                ),
            )
            row = conn.execute("SELECT * FROM equipment_profiles WHERE id = ?", (eid,)).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail=f"Equipment profile already exists: {exc}") from exc
    return _row_to_equipment(row)


@router.put("/equipment-profiles/{profile_id}", response_model=EquipmentProfileOut)
def update_equipment_profile(profile_id: str, payload: EquipmentProfileIn) -> EquipmentProfileOut:
    now = utc_now()
    with get_db() as conn:
        existing = conn.execute("SELECT id FROM equipment_profiles WHERE id = ?", (profile_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Equipment profile not found")
        if payload.is_default:
            conn.execute("UPDATE equipment_profiles SET is_default = 0")
        conn.execute(
            """
            UPDATE equipment_profiles SET
                name=?, batch_size_ml=?, boil_time_min=?, boil_off_rate_ml_hr=?,
                trub_chiller_loss_ml=?, mash_tun_deadspace_ml=?, grain_absorption_ml_g=?,
                water_to_grist_ml_g=?, no_sparge=?, mash_efficiency_pct=?,
                brewhouse_efficiency_pct=?, default_mash_out_temp_c=?, default_sparge_temp_c=?,
                is_default=?, notes=?, updated_at=?
            WHERE id=?
            """,
            (
                payload.name, payload.batch_size_ml, payload.boil_time_min,
                payload.boil_off_rate_ml_hr, payload.trub_chiller_loss_ml,
                payload.mash_tun_deadspace_ml, payload.grain_absorption_ml_g,
                payload.water_to_grist_ml_g, int(payload.no_sparge),
                payload.mash_efficiency_pct, payload.brewhouse_efficiency_pct,
                payload.default_mash_out_temp_c, payload.default_sparge_temp_c,
                int(payload.is_default), payload.notes, now, profile_id,
            ),
        )
        row = conn.execute("SELECT * FROM equipment_profiles WHERE id = ?", (profile_id,)).fetchone()
    return _row_to_equipment(row)


@router.delete("/equipment-profiles/{profile_id}", status_code=204)
def delete_equipment_profile(profile_id: str) -> None:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM equipment_profiles WHERE id = ?", (profile_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Equipment profile not found")


# ---------------------------------------------------------------------------
# Vessels (Fermenters & Kegs)
# ---------------------------------------------------------------------------

@router.get("/vessels", response_model=list[VesselOut])
def list_vessels(vessel_type: str | None = None) -> list[VesselOut]:
    with get_db() as conn:
        if vessel_type:
            rows = conn.execute(
                "SELECT * FROM vessels WHERE vessel_type = ? ORDER BY vessel_code ASC",
                (vessel_type,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM vessels ORDER BY vessel_type ASC, vessel_code ASC").fetchall()
    return [VesselOut(**dict(r)) for r in rows]


@router.post("/vessels", response_model=VesselOut, status_code=201)
def create_vessel(payload: VesselIn) -> VesselOut:
    cleaned_code = payload.vessel_code.strip()
    if not cleaned_code:
        raise HTTPException(status_code=422, detail="Vessel ID cannot be blank")
    vid = new_id()
    now = utc_now()
    try:
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO vessels (id, vessel_code, name, vessel_type, capacity_ml, status, tap_slot, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (vid, cleaned_code, payload.name.strip(), payload.vessel_type, payload.capacity_ml, payload.status, payload.tap_slot, payload.notes, now, now),
            )
            row = conn.execute("SELECT * FROM vessels WHERE id = ?", (vid,)).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Vessel code already exists") from exc
    return VesselOut(**dict(row))


@router.put("/vessels/{vessel_id}", response_model=VesselOut)
def update_vessel(vessel_id: str, payload: VesselIn) -> VesselOut:
    cleaned_code = payload.vessel_code.strip()
    if not cleaned_code:
        raise HTTPException(status_code=422, detail="Vessel ID cannot be blank")
    now = utc_now()
    try:
        with get_db() as conn:
            cur = conn.execute(
                """
                UPDATE vessels SET vessel_code=?, name=?, vessel_type=?, capacity_ml=?, status=?, tap_slot=?, notes=?, updated_at=?
                WHERE id=?
                """,
                (cleaned_code, payload.name.strip(), payload.vessel_type, payload.capacity_ml, payload.status, payload.tap_slot, payload.notes, now, vessel_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Vessel not found")
            row = conn.execute("SELECT * FROM vessels WHERE id = ?", (vessel_id,)).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Vessel code already exists") from exc
    return VesselOut(**dict(row))


@router.delete("/vessels/{vessel_id}", status_code=204)
def delete_vessel(vessel_id: str) -> None:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM vessels WHERE id = ?", (vessel_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Vessel not found")


# ---------------------------------------------------------------------------
# Storage Locations
# ---------------------------------------------------------------------------

@router.get("/locations", response_model=list[StorageLocationOut])
def list_locations() -> list[StorageLocationOut]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM storage_locations ORDER BY sort_order ASC, name ASC").fetchall()
    return [StorageLocationOut(**dict(r)) for r in rows]


@router.post("/locations", response_model=StorageLocationOut, status_code=201)
def create_location(payload: StorageLocationIn) -> StorageLocationOut:
    lid = new_id()
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO storage_locations (id, name, sort_order, zone, notes) VALUES (?, ?, ?, ?, ?)",
                (lid, payload.name.strip(), payload.sort_order, payload.zone, payload.notes),
            )
            row = conn.execute("SELECT * FROM storage_locations WHERE id = ?", (lid,)).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Storage location already exists") from exc
    return StorageLocationOut(**dict(row))


@router.put("/locations/{location_id}", response_model=StorageLocationOut)
def update_location(location_id: str, payload: StorageLocationIn) -> StorageLocationOut:
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE storage_locations SET name=?, sort_order=?, zone=?, notes=? WHERE id=?",
            (payload.name.strip(), payload.sort_order, payload.zone, payload.notes, location_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Storage location not found")
        row = conn.execute("SELECT * FROM storage_locations WHERE id = ?", (location_id,)).fetchone()
    return StorageLocationOut(**dict(row))


@router.delete("/locations/{location_id}", status_code=204)
def delete_location(location_id: str) -> None:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM storage_locations WHERE id = ?", (location_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Storage location not found")


# ---------------------------------------------------------------------------
# Preferred Vendors
# ---------------------------------------------------------------------------

@router.get("/vendors", response_model=list[VendorOut])
def list_vendors() -> list[VendorOut]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM vendors ORDER BY priority_rank ASC, name ASC").fetchall()
    return [VendorOut(**dict(r)) for r in rows]


@router.post("/vendors", response_model=VendorOut, status_code=201)
def create_vendor(payload: VendorIn) -> VendorOut:
    vid = new_id()
    website = payload.website_url.strip().rstrip("/")
    if website and not website.startswith(("http://", "https://")):
        website = f"https://{website}"
    search_tmpl = payload.search_url_template.strip()
    if not search_tmpl and website:
        if payload.platform_type == "shopify":
            search_tmpl = f"{website}/search?q={{query}}"
        elif payload.platform_type == "odoo":
            search_tmpl = f"{website}/shop?search={{query}}"

    try:
        with get_db() as conn:
            rank = payload.priority_rank
            if rank >= 99:
                max_r = conn.execute("SELECT COALESCE(MAX(priority_rank), 0) FROM vendors").fetchone()[0]
                rank = int(max_r) + 1
            conn.execute(
                """
                INSERT INTO vendors (id, name, priority_rank, website_url, search_url_template, platform_type, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (vid, payload.name.strip(), rank, website, search_tmpl, payload.platform_type, payload.notes),
            )
            row = conn.execute("SELECT * FROM vendors WHERE id = ?", (vid,)).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Vendor already exists") from exc
    return VendorOut(**dict(row))


@router.post("/vendors/reorder", response_model=list[VendorOut])
def reorder_vendors(vendor_ids: list[str]) -> list[VendorOut]:
    """Set approved vendor priority_rank (1..N) based on the supplied ordered list of vendor IDs."""
    with get_db() as conn:
        for idx, vid in enumerate(vendor_ids, start=1):
            conn.execute("UPDATE vendors SET priority_rank = ? WHERE id = ?", (idx, vid))
        rows = conn.execute("SELECT * FROM vendors ORDER BY priority_rank ASC, name ASC").fetchall()
    return [VendorOut(**dict(r)) for r in rows]


@router.put("/vendors/{vendor_id}", response_model=VendorOut)
def update_vendor(vendor_id: str, payload: VendorIn) -> VendorOut:
    with get_db() as conn:
        cur = conn.execute(
            """
            UPDATE vendors SET name=?, priority_rank=?, website_url=?, search_url_template=?, platform_type=?, notes=?
            WHERE id=?
            """,
            (payload.name.strip(), payload.priority_rank, payload.website_url.strip(), payload.search_url_template.strip(), payload.platform_type, payload.notes, vendor_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Vendor not found")
        row = conn.execute("SELECT * FROM vendors WHERE id = ?", (vendor_id,)).fetchone()
    return VendorOut(**dict(row))


@router.delete("/vendors/{vendor_id}", status_code=204)
def delete_vendor(vendor_id: str) -> None:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM vendors WHERE id = ?", (vendor_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Vendor not found")
