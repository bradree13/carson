from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from carson.config import get_db_path

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS equipment_profiles (
    id                       TEXT PRIMARY KEY,
    name                     TEXT NOT NULL UNIQUE,
    batch_size_ml            REAL NOT NULL,
    boil_time_min            INTEGER NOT NULL DEFAULT 60,
    boil_off_rate_ml_hr      REAL NOT NULL DEFAULT 3785.41,
    trub_chiller_loss_ml     REAL NOT NULL DEFAULT 1892.71,
    mash_tun_deadspace_ml    REAL NOT NULL DEFAULT 3500.0,
    grain_absorption_ml_g    REAL NOT NULL DEFAULT 1.0,
    water_to_grist_ml_g      REAL NOT NULL DEFAULT 3.13,
    no_sparge                INTEGER NOT NULL DEFAULT 0,
    mash_efficiency_pct      REAL NOT NULL DEFAULT 85.0,
    brewhouse_efficiency_pct REAL NOT NULL DEFAULT 77.0,
    default_mash_out_temp_c  REAL NOT NULL DEFAULT 75.56,
    default_sparge_temp_c    REAL NOT NULL DEFAULT 76.67,
    is_default               INTEGER NOT NULL DEFAULT 0,
    notes                    TEXT DEFAULT '',
    created_at               TEXT NOT NULL,
    updated_at               TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vessels (
    id          TEXT PRIMARY KEY,
    vessel_code TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    vessel_type TEXT NOT NULL CHECK (vessel_type IN ('fermenter', 'keg')),
    capacity_ml REAL NOT NULL,
    status      TEXT NOT NULL DEFAULT 'available'
                CHECK (status IN ('available', 'in_use', 'cleaning', 'retired')),
    tap_slot    TEXT,
    notes       TEXT DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS storage_locations (
    id         TEXT PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,
    sort_order INTEGER NOT NULL DEFAULT 0,
    zone       TEXT DEFAULT '',
    notes      TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS vendors (
    id                  TEXT PRIMARY KEY,
    name                TEXT NOT NULL UNIQUE,
    priority_rank       INTEGER NOT NULL DEFAULT 99,
    website_url         TEXT NOT NULL DEFAULT '',
    search_url_template TEXT NOT NULL DEFAULT '',
    platform_type       TEXT NOT NULL DEFAULT 'custom'
                        CHECK (platform_type IN ('shopify', 'odoo', 'custom')),
    notes               TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS inventory_items (
    id                        TEXT PRIMARY KEY,
    name                      TEXT NOT NULL,
    normalized_name           TEXT NOT NULL,
    category                  TEXT NOT NULL CHECK (category IN ('fermentable', 'hop', 'yeast', 'misc')),
    quantity                  REAL NOT NULL DEFAULT 0.0,
    unit_kind                 TEXT NOT NULL CHECK (unit_kind IN ('mass_g', 'volume_ml', 'count')),
    preferred_display_unit    TEXT,
    reorder_threshold         REAL,

    manufacturer_brand        TEXT DEFAULT '',
    color_lovibond            REAL,
    location_id               TEXT REFERENCES storage_locations(id) ON DELETE SET NULL,
    location_text             TEXT NOT NULL DEFAULT '',
    vendor_id                 TEXT REFERENCES vendors(id) ON DELETE SET NULL,
    supplier_name             TEXT NOT NULL DEFAULT '',
    supplier_url              TEXT NOT NULL DEFAULT '',
    supplier_sku              TEXT DEFAULT '',
    unit_price_usd            REAL,
    pack_variants_json        TEXT NOT NULL DEFAULT '[]',
    datasheet_url             TEXT DEFAULT '',
    flavor_notes              TEXT DEFAULT '',

    fermentable_type          TEXT,
    milled_state              TEXT DEFAULT 'unmilled'
                              CHECK (milled_state IN ('unmilled', 'milled', 'na')),
    potential_sg              REAL,
    yield_pct                 REAL,
    diastatic_power_lintner   REAL,
    max_usage_pct             REAL,
    maltster                  TEXT,

    alpha_acid_pct            REAL,
    alpha_acid_min_pct        REAL,
    alpha_acid_max_pct        REAL,
    beta_acid_min_pct         REAL,
    beta_acid_max_pct         REAL,
    alpha_beta_ratio          TEXT DEFAULT '',
    cohumulone_pct_range      TEXT DEFAULT '',
    total_oils_ml_100g        TEXT DEFAULT '',
    similar_varieties_json    TEXT NOT NULL DEFAULT '[]',
    hop_form                  TEXT,
    crop_year                 INTEGER,

    yeast_form                TEXT,
    yeast_lab                 TEXT,
    yeast_code                TEXT,
    pack_weight_g             REAL,
    attenuation_pct           REAL,
    attenuation_min_pct       REAL,
    attenuation_max_pct       REAL,
    sedimentation             TEXT,
    alcohol_tolerance_min_abv REAL,
    alcohol_tolerance_max_abv REAL,
    ferm_temp_min_c           REAL,
    ferm_temp_max_c           REAL,
    rehydration_notes         TEXT DEFAULT '',

    misc_type                 TEXT,
    misc_use                  TEXT,

    best_before_date          TEXT,
    brewfather_id             TEXT UNIQUE,
    notes                     TEXT DEFAULT '',
    created_at                TEXT NOT NULL,
    updated_at                TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_inventory_category ON inventory_items(category);
CREATE INDEX IF NOT EXISTS idx_inventory_norm_name ON inventory_items(normalized_name);
CREATE INDEX IF NOT EXISTS idx_inventory_location ON inventory_items(location_text);

CREATE TABLE IF NOT EXISTS ingredient_aliases (
    id                TEXT PRIMARY KEY,
    alias_normalized  TEXT NOT NULL,
    category          TEXT NOT NULL CHECK (category IN ('fermentable', 'hop', 'yeast', 'misc')),
    inventory_item_id TEXT NOT NULL REFERENCES inventory_items(id) ON DELETE CASCADE,
    UNIQUE(alias_normalized, category)
);

CREATE TABLE IF NOT EXISTS library_recipes (
    id                 TEXT PRIMARY KEY,
    name               TEXT NOT NULL,
    author             TEXT DEFAULT '',
    style_name         TEXT DEFAULT '',
    style_category     TEXT DEFAULT '',
    recipe_type        TEXT NOT NULL DEFAULT 'All Grain',
    source_type        TEXT NOT NULL CHECK (source_type IN ('brewfather', 'aha', 'morebeer', 'beerxml', 'beerjson', 'manual')),
    source_external_id TEXT,
    source_url         TEXT DEFAULT '',
    batch_size_ml      REAL NOT NULL,
    boil_time_min      INTEGER NOT NULL DEFAULT 60,
    efficiency_pct     REAL NOT NULL DEFAULT 75.0,
    og                 REAL,
    fg                 REAL,
    abv_pct            REAL,
    ibu                REAL,
    color_srm          REAL,
    recipe_spec_json   TEXT NOT NULL,
    raw_import_payload TEXT,
    tags_json          TEXT NOT NULL DEFAULT '[]',
    notes              TEXT DEFAULT '',
    imported_at        TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    UNIQUE(source_type, source_external_id)
);

CREATE TABLE IF NOT EXISTS recipes (
    id                   TEXT PRIMARY KEY,
    source_library_id    TEXT REFERENCES library_recipes(id) ON DELETE SET NULL,
    equipment_profile_id TEXT REFERENCES equipment_profiles(id) ON DELETE SET NULL,
    name                 TEXT NOT NULL,
    author               TEXT DEFAULT 'Big Trees Brewing',
    style_name           TEXT DEFAULT '',
    recipe_type          TEXT NOT NULL DEFAULT 'All Grain',
    status               TEXT NOT NULL DEFAULT 'active'
                         CHECK (status IN ('active', 'house_regular', 'seasonal', 'archived')),
    batch_size_ml        REAL NOT NULL,
    boil_time_min        INTEGER NOT NULL DEFAULT 60,
    efficiency_pct       REAL NOT NULL DEFAULT 77.0,
    og                   REAL NOT NULL,
    fg                   REAL NOT NULL,
    abv_pct              REAL NOT NULL,
    ibu                  REAL NOT NULL,
    color_srm            REAL NOT NULL,
    recipe_spec_json     TEXT NOT NULL,
    tags_json            TEXT NOT NULL DEFAULT '[]',
    rating               INTEGER CHECK (rating BETWEEN 1 AND 5),
    write_up             TEXT NOT NULL DEFAULT '',
    notes                TEXT DEFAULT '',
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recipe_logos (
    recipe_id    TEXT PRIMARY KEY REFERENCES recipes(id) ON DELETE CASCADE,
    content_type TEXT NOT NULL CHECK (
                     content_type IN ('image/png', 'image/jpeg', 'image/webp', 'image/gif')
                 ),
    filename     TEXT NOT NULL DEFAULT '',
    size_bytes   INTEGER NOT NULL CHECK (size_bytes > 0),
    sha256       TEXT NOT NULL,
    data         BLOB NOT NULL,
    updated_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS batches (
    id                      TEXT PRIMARY KEY,
    batch_number            INTEGER NOT NULL UNIQUE,
    name                    TEXT NOT NULL,
    recipe_id               TEXT REFERENCES recipes(id) ON DELETE SET NULL,
    equipment_profile_id    TEXT NOT NULL REFERENCES equipment_profiles(id),
    status                  TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN (
                                'scheduled', 'ready_to_prep', 'prepped',
                                'brewing', 'fermenting', 'serving', 'completed', 'cancelled'
                            )),
    scheduled_brew_date     TEXT,
    schedule_order          INTEGER NOT NULL DEFAULT 0,
    prepped_at              TEXT,
    inventory_deducted_at   TEXT,
    brewed_at               TEXT,
    brewing_spec_json       TEXT NOT NULL,
    brew_day_plan_json      TEXT NOT NULL,
    target_og               REAL,
    target_fg               REAL,
    target_ibu              REAL,
    target_color_srm        REAL,
    target_abv_pct          REAL,
    actual_preboil_sg       REAL,
    actual_preboil_vol_ml   REAL,
    actual_og               REAL,
    actual_fermenter_vol_ml REAL,
    actual_mash_temp_c      REAL,
    actual_mash_ph          REAL,
    fermenter_vessel_id     TEXT REFERENCES vessels(id) ON DELETE SET NULL,
    fermenter_code_snapshot TEXT,
    fermentation_started_at TEXT,
    fermentation_ended_at   TEXT,
    target_ferm_temp_c      REAL,
    keg_vessel_id           TEXT REFERENCES vessels(id) ON DELETE SET NULL,
    keg_code_snapshot       TEXT,
    kegged_at               TEXT,
    actual_fg               REAL,
    actual_abv_pct          REAL,
    carbonation_vol_co2     REAL,
    kicked_at               TEXT,
    brew_day_notes          TEXT DEFAULT '',
    tasting_notes           TEXT DEFAULT '',
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS batch_ingredients (
    id                     TEXT PRIMARY KEY,
    batch_id               TEXT NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    category               TEXT NOT NULL CHECK (category IN ('fermentable', 'hop', 'yeast', 'misc')),
    recipe_ingredient_name TEXT NOT NULL,
    required_quantity      REAL NOT NULL,
    unit_kind              TEXT NOT NULL CHECK (unit_kind IN ('mass_g', 'volume_ml', 'count')),
    inventory_item_id      TEXT REFERENCES inventory_items(id) ON DELETE SET NULL,
    allocation_status      TEXT NOT NULL DEFAULT 'unmatched'
                           CHECK (allocation_status IN ('matched', 'substituted', 'shortage', 'unmatched')),
    shortage_quantity      REAL NOT NULL DEFAULT 0.0,
    color_lovibond         REAL,
    alpha_acid_pct         REAL,
    stage                  TEXT DEFAULT '',
    addition_time_min      REAL,
    addition_temp_c        REAL,
    location_snapshot      TEXT DEFAULT '',
    pulled                 INTEGER NOT NULL DEFAULT 0,
    actual_pulled_quantity REAL,
    pulled_at              TEXT
);

CREATE TABLE IF NOT EXISTS inventory_transactions (
    id                  TEXT PRIMARY KEY,
    inventory_item_id   TEXT NOT NULL REFERENCES inventory_items(id) ON DELETE CASCADE,
    batch_id            TEXT REFERENCES batches(id) ON DELETE SET NULL,
    batch_ingredient_id TEXT,
    transaction_type    TEXT NOT NULL CHECK (transaction_type IN (
                            'initial_import', 'manual_adjust', 'order_received',
                            'batch_pull', 'batch_pull_reversal'
                        )),
    delta_quantity      REAL NOT NULL,
    balance_after       REAL NOT NULL,
    notes               TEXT DEFAULT '',
    created_at          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_inv_tx_item ON inventory_transactions(inventory_item_id, created_at DESC);

CREATE TABLE IF NOT EXISTS order_items (
    id                  TEXT PRIMARY KEY,
    batch_id            TEXT REFERENCES batches(id) ON DELETE SET NULL,
    batch_ingredient_id TEXT REFERENCES batch_ingredients(id) ON DELETE SET NULL,
    inventory_item_id   TEXT REFERENCES inventory_items(id) ON DELETE SET NULL,
    ingredient_name     TEXT NOT NULL,
    category            TEXT NOT NULL CHECK (category IN ('fermentable', 'hop', 'yeast', 'misc')),
    quantity_needed     REAL NOT NULL,
    quantity_to_order   REAL NOT NULL,
    unit_kind           TEXT NOT NULL CHECK (unit_kind IN ('mass_g', 'volume_ml', 'count')),
    vendor_id           TEXT REFERENCES vendors(id) ON DELETE SET NULL,
    supplier_name       TEXT NOT NULL DEFAULT 'Unassigned Vendor',
    supplier_url        TEXT NOT NULL DEFAULT '',
    source_batch_ids_json TEXT NOT NULL DEFAULT '[]',
    status              TEXT NOT NULL DEFAULT 'needed'
                        CHECK (status IN ('needed', 'ordered', 'received', 'cancelled')),
    ordered_at          TEXT,
    received_at         TEXT,
    notes               TEXT DEFAULT '',
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fermentation_readings (
    id            TEXT PRIMARY KEY,
    batch_id      TEXT NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    recorded_at   TEXT NOT NULL,
    gravity_sg    REAL,
    temperature_c REAL,
    source        TEXT NOT NULL DEFAULT 'manual'
                  CHECK (source IN ('manual', 'tilt', 'rapt_pill', 'ispindel', 'home_assistant')),
    notes         TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS app_settings (
    key        TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_sessions (
    id                  TEXT PRIMARY KEY,
    title               TEXT NOT NULL DEFAULT 'New Conversation',
    agy_conversation_id TEXT,
    focus_source        TEXT CHECK (focus_source IN ('recipe', 'library') OR focus_source IS NULL),
    focus_recipe_id     TEXT,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id                   TEXT PRIMARY KEY,
    session_id           TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    role                 TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content              TEXT NOT NULL,
    context_summary_json TEXT,
    created_at           TEXT NOT NULL
);
"""


def new_id() -> str:
    return str(uuid.uuid4())


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def open_connection(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    conn = sqlite3.connect(str(path), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def get_db(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = open_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _migrate_schema(conn: sqlite3.Connection) -> None:
    """Idempotently add columns and indexes introduced in v1.5 for existing databases."""
    batch_cols = {row["name"] for row in conn.execute("PRAGMA table_info(batches)").fetchall()}
    if "schedule_order" not in batch_cols:
        conn.execute("ALTER TABLE batches ADD COLUMN schedule_order INTEGER NOT NULL DEFAULT 0")

    order_cols = {row["name"] for row in conn.execute("PRAGMA table_info(order_items)").fetchall()}
    if "source_batch_ids_json" not in order_cols:
        conn.execute("ALTER TABLE order_items ADD COLUMN source_batch_ids_json TEXT NOT NULL DEFAULT '[]'")

    recipe_cols = {row["name"] for row in conn.execute("PRAGMA table_info(recipes)").fetchall()}
    if "write_up" not in recipe_cols:
        conn.execute("ALTER TABLE recipes ADD COLUMN write_up TEXT NOT NULL DEFAULT ''")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_batches_status ON batches(status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_batches_schedule ON batches(scheduled_brew_date)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_batches_schedule_order ON batches(status, schedule_order, scheduled_brew_date)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_order_items_status ON order_items(status)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_ferm_readings_batch ON fermentation_readings(batch_id, recorded_at ASC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_chat_sessions_updated ON chat_sessions(updated_at DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id, created_at ASC)"
    )

    # v1.10: expand library_recipes.source_type CHECK constraint to include 'morebeer'
    lib_tbl = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='library_recipes'"
    ).fetchone()
    if lib_tbl and lib_tbl["sql"] and "'morebeer'" not in lib_tbl["sql"]:
        conn.commit()
        conn.execute("PRAGMA foreign_keys = OFF")
        try:
            conn.execute(
                """
                CREATE TABLE library_recipes_new (
                    id                 TEXT PRIMARY KEY,
                    name               TEXT NOT NULL,
                    author             TEXT DEFAULT '',
                    style_name         TEXT DEFAULT '',
                    style_category     TEXT DEFAULT '',
                    recipe_type        TEXT NOT NULL DEFAULT 'All Grain',
                    source_type        TEXT NOT NULL CHECK (source_type IN ('brewfather', 'aha', 'morebeer', 'beerxml', 'beerjson', 'manual')),
                    source_external_id TEXT,
                    source_url         TEXT DEFAULT '',
                    batch_size_ml      REAL NOT NULL,
                    boil_time_min      INTEGER NOT NULL DEFAULT 60,
                    efficiency_pct     REAL NOT NULL DEFAULT 75.0,
                    og                 REAL,
                    fg                 REAL,
                    abv_pct            REAL,
                    ibu                REAL,
                    color_srm          REAL,
                    recipe_spec_json   TEXT NOT NULL,
                    raw_import_payload TEXT,
                    tags_json          TEXT NOT NULL DEFAULT '[]',
                    notes              TEXT DEFAULT '',
                    imported_at        TEXT NOT NULL,
                    updated_at         TEXT NOT NULL,
                    UNIQUE(source_type, source_external_id)
                )
                """
            )
            conn.execute("INSERT INTO library_recipes_new SELECT * FROM library_recipes")
            conn.execute("DROP TABLE library_recipes")
            conn.execute("ALTER TABLE library_recipes_new RENAME TO library_recipes")
            conn.commit()
        finally:
            conn.execute("PRAGMA foreign_keys = ON")


def init_db(db_path: Path | None = None) -> None:
    with get_db(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        _migrate_schema(conn)
        _seed_defaults(conn)
        _backfill_library_profiles(conn)


def _backfill_library_profiles(conn: sqlite3.Connection) -> None:
    """Idempotently hydrate mash/fermentation profile names, water profiles, BJCP styles, and misc units
    from stored raw_import_payload for previously imported library recipes."""
    rows = conn.execute(
        """
        SELECT id, source_type, recipe_spec_json, raw_import_payload
        FROM library_recipes
        WHERE raw_import_payload IS NOT NULL AND raw_import_payload != ''
        """
    ).fetchall()
    if not rows:
        return

    parse_brewfather_recipe = None
    for row in rows:
        try:
            spec = json.loads(row["recipe_spec_json"])
        except Exception:
            continue
        if not isinstance(spec, dict):
            continue

        needs_profile = any(
            k not in spec
            for k in ("mash_profile_name", "fermentation_profile_name", "water_profile", "bjcp_style")
        )
        needs_misc_units = any(
            isinstance(m, dict) and not m.get("unit")
            for m in (spec.get("miscs") or [])
        )
        if not needs_profile and not needs_misc_units:
            continue

        raw_s = (row["raw_import_payload"] or "").strip()
        if row["source_type"] != "brewfather" or not raw_s.startswith("{"):
            continue

        try:
            if parse_brewfather_recipe is None:
                from carson.importers.brewfather import parse_brewfather_recipe as _pbf
                parse_brewfather_recipe = _pbf
            parsed = parse_brewfather_recipe(json.loads(raw_s))
            parsed_spec = parsed.recipe_spec.model_dump()
        except Exception:
            continue

        updated = dict(spec)
        if not updated.get("mash_profile_name"):
            updated["mash_profile_name"] = parsed_spec.get("mash_profile_name", "")
        if not updated.get("fermentation_profile_name"):
            updated["fermentation_profile_name"] = parsed_spec.get("fermentation_profile_name", "")
        if updated.get("water_profile") is None:
            updated["water_profile"] = parsed_spec.get("water_profile")
        if updated.get("bjcp_style") is None:
            updated["bjcp_style"] = parsed_spec.get("bjcp_style")
        if needs_misc_units and len(updated.get("miscs") or []) == len(parsed_spec.get("miscs") or []):
            for cur_m, new_m in zip(updated["miscs"], parsed_spec["miscs"]):
                if not cur_m.get("unit"):
                    cur_m["unit"] = new_m.get("unit", "")
                if "time_is_days" not in cur_m:
                    cur_m["time_is_days"] = bool(new_m.get("time_is_days", False))

        conn.execute(
            "UPDATE library_recipes SET recipe_spec_json = ? WHERE id = ?",
            (json.dumps(updated), row["id"]),
        )


def _seed_defaults(conn: sqlite3.Connection) -> None:
    now = utc_now()

    # 1. Default Equipment Profile: BrewZilla / RoboBrew 65L (10 gal) ONLY
    existing_eq = conn.execute("SELECT COUNT(*) FROM equipment_profiles").fetchone()[0]
    if existing_eq == 0:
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
                new_id(),
                "BrewZilla / RoboBrew 65L (10 gal)",
                37854.12,  # 10.0 US gal
                60,
                4542.49,   # 1.2 gal/hr
                2839.06,   # 0.75 gal
                3500.0,
                1.0,
                2.80,
                0,
                82.0,
                75.0,
                75.56,     # 168°F
                76.67,     # 170°F
                1,
                "Big Trees Brewing primary electric All-in-One system (10 gal batch profile).",
                now,
                now,
            ),
        )

    # 2. Preferred Vendors in exact user-specified priority order
    existing_vendors = conn.execute("SELECT COUNT(*) FROM vendors").fetchone()[0]
    if existing_vendors == 0:
        default_vendors = [
            (
                new_id(),
                "MoreBeer",
                1,
                "https://morebeer.com",
                "https://morebeer.com/search?q={query}",
                "shopify",
                "Primary preferred vendor — Shopify JSON spec auto-fill enabled.",
            ),
            (
                new_id(),
                "Williams Brewing",
                2,
                "https://www.williamsbrewing.com",
                "https://www.williamsbrewing.com/Search?Keywords={query}",
                "custom",
                "Secondary preferred vendor.",
            ),
            (
                new_id(),
                "Great Fermentations",
                3,
                "https://www.greatfermentations.com",
                "https://www.greatfermentations.com/shop?search={query}",
                "odoo",
                "Third preferred vendor.",
            ),
        ]
        conn.executemany(
            """
            INSERT INTO vendors (id, name, priority_rank, website_url, search_url_template, platform_type, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            default_vendors,
        )

    # 3. Storage locations are freeform text strings on inventory items (no presets seeded)

    # 4. Starter Vessels (Fermenters & Kegs)
    existing_vessels = conn.execute("SELECT COUNT(*) FROM vessels").fetchone()[0]
    if existing_vessels == 0:
        default_vessels = [
            (new_id(), "FV-1", "Fermenter #1", "fermenter", 26500.0, "available", None, "", now, now),
            (new_id(), "FV-2", "Fermenter #2", "fermenter", 26500.0, "available", None, "", now, now),
            (new_id(), "KEG-01", "Corny Keg #1", "keg", 18927.06, "available", "Tap 1", "", now, now),
            (new_id(), "KEG-02", "Corny Keg #2", "keg", 18927.06, "available", "Tap 2", "", now, now),
            (new_id(), "KEG-03", "Corny Keg #3", "keg", 18927.06, "available", "Tap 3", "", now, now),
            (new_id(), "KEG-04", "Corny Keg #4", "keg", 18927.06, "available", "Tap 4", "", now, now),
        ]
        conn.executemany(
            """
            INSERT INTO vessels (id, vessel_code, name, vessel_type, capacity_ml, status, tap_slot, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            default_vessels,
        )

    # 5. Default Settings
    existing_settings = conn.execute("SELECT COUNT(*) FROM app_settings").fetchone()[0]
    if existing_settings == 0:
        defaults = {
            "units": {
                "unit_system": "imperial",
                "hop_unit": "oz",       # 'oz' or 'g' (hybrid mode)
                "color_unit": "lovibond",
                "gravity_unit": "sg",
            },
            "brewery": {
                "name": "Big Trees Brewing",
                "default_author": "Big Trees Brewing",
            },
            "brewfather": {
                "user_id": "",
                "api_key": "",
            },
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT INTO app_settings (key, value_json, updated_at) VALUES (?, ?, ?)",
                (k, json.dumps(v), now),
            )
