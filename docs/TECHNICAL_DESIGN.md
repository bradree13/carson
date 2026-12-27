# Carson — Technical Design Document

**Project:** Carson (Big Trees Brewing Management System)  
**Repository:** `skullcreak/carson`  
**Version:** 1.11  
**Date:** December 26, 2026  
**Status:** Phase 1 & Phase 2 Implemented & Live (`https://carson.treehouse.gotabot.ai/`, port `8085`); Section 10.3 Updated for Expanded Carson MCP Server (Inventory, Recipes, Brew Schedule, Kegs & Fermenters)  
**Related Document:** [PRD.md](./PRD.md)

---

## 1. Programming Language & Technology Stack

### Recommended Stack
* **Backend Language & Framework:** **Python 3.12+** with **FastAPI**, **Pydantic v2**, and **SQLAlchemy 2.0 (async) / Alembic**, managed via **`uv`**.
* **Database:** **SQLite 3** (WAL mode, `PRAGMA foreign_keys = ON`, single-file zero-admin storage).
* **Frontend Language & Framework:** **TypeScript 5+**, **React 19**, **Vite**, **Tailwind CSS v4**, **TanStack Query**, and **`vite-plugin-pwa`** (Progressive Web App).
* **Deployment Packaging:** FastAPI serves both the `/api/v1/*` REST API and the compiled static React PWA bundle (`frontend/dist`) from a **single lightweight process/container** on the local mini PC.

### Architectural Rationale & Trade-Off Analysis

| Option | Verdict | Rationale |
|---|---|---|
| **Python (FastAPI) + TypeScript (React PWA) + SQLite** *(Recommended)* | **Selected** | **Highest leverage across the entire workspace.** Aligns with Brad's existing Python/`uv` ecosystem (`boucher`, `rocky`, `wally`, `flowers`, `ccwd-mcp`) and React/TypeScript/Vite frontend familiarity (`gotabot/frontend`). Python excels at HTML/XML/JSON recipe scraping (AHA & Brewfather importers) and brewing math; React + Tailwind + PWA delivers a genuinely first-class mobile & laptop UX for Prep pull sheets, scannable Brew Day instructions & logging, and cellar tracking; SQLite gives ACID transactions and trivial single-file backups on a mini PC. |
| **Rust (Axum) + React + SQLite** | Not Selected | Over-engineered for a single-user LAN brewing app; slower iteration on HTML scraping (AHA parser) and recipe import edge cases compared to Python (`httpx`, `beautifulsoup4`, `lxml`). |
| **Node.js / Next.js Full-Stack** | Not Selected | Introduces SSR complexity unnecessary for a local LAN app, splits ecosystem away from Python/`uv`, and weakens direct reuse with Python MCP/automation scripts. |
| **Python + HTMX / Server-Rendered HTML** | Not Selected | Simpler initially, but degrades on stateful interactive screens—specifically live recipe editing (real-time OG/IBU/SRM updates), live multi-batch schedule inventory impact recalculations, and snappy mobile Prep & Brew Day checklists. |

---

## 2. System Architecture

```mermaid
flowchart TB
    subgraph Clients["Clients (LAN / Tailscale)"]
        Laptop["Laptop / Desktop Browser\n(Sidebar Nav, Tables, Brew Schedule Planner)"]
        Mobile["Mobile Phone / Tablet PWA\n(Bottom Tabs, Prep Pull Sheet, Brew Day Instructions & Log)"]
    end

    subgraph CarsonServer["Carson Server (Single Process on Mini PC)"]
        Static["Static Asset Server\n(Compiled React PWA + Manifest)"]
        API["FastAPI REST API\n(/api/v1/*)"]

        subgraph CoreServices["Domain Services"]
            BrewMath["Brewing Calculation Engine\n(OG/FG, Tinseth IBU, Morey SRM, Water/Mash)"]
            Allocator["Inventory Allocator & Order Builder\n(Matching, Substitutions, Atomic Pull)"]
            Importers["Recipe & Inventory Importers\n(Brewfather API/JSON, AHA Parser, BeerXML)"]
            Cellar["Batch Lifecycle & Vessel Manager\n(Fermenters & Keg State Machine)"]
        end

        DB[("SQLite (WAL Mode)\ncarson.db")]
    end

    subgraph External["External & Local Integrations"]
        BF["Brewfather API v2\n(One-Time / On-Demand Import)"]
        AHA["AHA Website\n(homebrewersassociation.org)"]
        Future["Future Phase 3 Hooks\n(Home Assistant / Tilt / Gotabot MCP)"]
    end

    Laptop <-->|HTTPS / HTTP| Static
    Laptop <-->|JSON REST| API
    Mobile <-->|HTTPS / HTTP| Static
    Mobile <-->|JSON REST| API

    API --> BrewMath
    API --> Allocator
    API --> Importers
    API --> Cellar

    Allocator --> DB
    Importers --> DB
    Cellar --> DB

    Importers -.->|Import| BF
    Importers -.->|Fetch & Parse| AHA
    Future -.->|Webhook / API| API
```

---

## 3. Canonical Units & Conversion Strategy

Because Brewfather exports metric values (`kg`, `g`, `L`, `°C`), AHA publishes US Imperial (`lb`, `oz`, `gal`, `°F`), and Big Trees Brewing works with **Lovibond (`°L`)** and US Imperial (with optional metric hop weighing), **Carson strictly separates internal storage units from UI display units**:

| Dimension | Canonical Storage Unit | Conversion Constants | Default US Display | Metric Display |
|---|---|---|---|---|
| **Mass (Grain / Hops / Misc)** | `grams (g)` (`REAL`) | `1 lb = 453.59237 g`<br>`1 oz = 28.349523125 g` | Grain: `lb` & `oz`<br>Hops: `oz` (or `g` override) | `kg` (grain) / `g` (hops) |
| **Volume (Water / Batch / Keg)** | `milliliters (mL)` (`REAL`) | `1 US gal = 3785.411784 mL`<br>`1 qt = 946.352946 mL` | `gal` (2 decimals) | `L` (2 decimals) |
| **Temperature** | `Celsius (°C)` (`REAL`) | `°F = (°C × 9/5) + 32` | `°F` (1 decimal) | `°C` (1 decimal) |
| **Malt Color** | **Lovibond (`°L`)** (`REAL`) | `SRM ≈ 1.3546 × °L − 0.76`<br>`EBC = SRM × 1.97` | **`°L`** (ingredient), `SRM` (beer) | `EBC` or `°L` |
| **Gravity** | Specific Gravity (`SG`, e.g., `1.068`) | `°P = -616.868 + 1111.14·SG - 630.272·SG² + 135.997·SG³` | `SG` (`1.068`) | `SG` or `°P` |
| **Countable Units** | `count` (`REAL`) | Direct (`pkg`, `tablet`, `unit`, `vial`) | `pkg` / `unit` | `pkg` / `unit` |

> **Design Rule:** Every numeric calculation in the backend operates solely on canonical units. Display formatting occurs exclusively in the frontend formatting layer (`frontend/src/lib/units.ts`) using user preferences (`imperial`, `metric`, or `hybrid`). In `formatMass()`, imperial grain weights round total ounces to tenths **before** splitting pounds and remainder ounces (`Math.floor(roundedTenthsOz / 16)`), ensuring `16.0 oz` cleanly carries into whole pounds (e.g., `4,535.92 g` renders as `10 lb`, never `9 lb 16.0 oz`, and `453.59 g` renders as `1 lb`).

---

## 4. Data Model & Data Types

### 4.1 Entity Relationship Diagram

```mermaid
erDiagram
    STORAGE_LOCATIONS ||--o{ INVENTORY_ITEMS : "houses"
    VENDORS ||--o{ INVENTORY_ITEMS : "supplies"
    VENDORS ||--o{ ORDER_ITEMS : "fulfilled_by"
    INVENTORY_ITEMS ||--o{ INVENTORY_TRANSACTIONS : "audited_by"
    INVENTORY_ITEMS ||--o{ INGREDIENT_ALIASES : "matched_via"
    LIBRARY_RECIPES ||--o{ RECIPES : "promoted_to"
    EQUIPMENT_PROFILES ||--o{ RECIPES : "default_for"
    EQUIPMENT_PROFILES ||--o{ BATCHES : "used_by"
    RECIPES ||--o{ BATCHES : "instantiated_as"
    BATCHES ||--o{ BATCH_INGREDIENTS : "requires"
    INVENTORY_ITEMS ||--o{ BATCH_INGREDIENTS : "allocated_to"
    BATCHES ||--o{ ORDER_ITEMS : "generates"
    BATCHES ||--o{ FERMENTATION_READINGS : "logs"
    VESSELS ||--o{ BATCHES : "fermenter_or_keg"
    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : "contains"
```

### 4.2 Relational SQLite Schema (`DDL`)

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- ============================================================================
-- 1. CONFIGURATION, EQUIPMENT & VESSELS
-- ============================================================================

CREATE TABLE equipment_profiles (
    id                      TEXT PRIMARY KEY,          -- UUIDv7
    name                    TEXT NOT NULL UNIQUE,      -- e.g. 'BrewZilla / RoboBrew 65L'
    batch_size_ml           REAL NOT NULL,             -- Target volume into fermenter (e.g. 18927.06 = 5 gal)
    boil_time_min           INTEGER NOT NULL DEFAULT 60,
    boil_off_rate_ml_hr     REAL NOT NULL DEFAULT 3785.41, -- ~1.0 gal/hr
    trub_chiller_loss_ml    REAL NOT NULL DEFAULT 1892.71, -- ~0.5 gal
    mash_tun_deadspace_ml   REAL NOT NULL DEFAULT 3500.0,  -- BrewZilla false-bottom / under-pipe deadspace
    grain_absorption_ml_g   REAL NOT NULL DEFAULT 1.0,     -- ~0.12 gal/lb ≈ 1.0 mL/g
    water_to_grist_ml_g     REAL NOT NULL DEFAULT 3.13,    -- ~1.5 qt/lb
    no_sparge               INTEGER NOT NULL DEFAULT 0,    -- 1 = Full-volume BIAB/AIO, 0 = Mash + Sparge
    mash_efficiency_pct     REAL NOT NULL DEFAULT 80.0,
    brewhouse_efficiency_pct REAL NOT NULL DEFAULT 75.0,
    default_mash_out_temp_c REAL NOT NULL DEFAULT 75.56,   -- 168°F
    default_sparge_temp_c   REAL NOT NULL DEFAULT 76.67,   -- 170°F
    is_default              INTEGER NOT NULL DEFAULT 0,
    notes                   TEXT DEFAULT '',
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE TABLE vessels (
    id                      TEXT PRIMARY KEY,          -- UUIDv7
    vessel_code             TEXT NOT NULL UNIQUE,      -- Human ID: 'FV-1', 'FV-2', 'KEG-01', 'KEG-02'
    name                    TEXT NOT NULL,             -- e.g. 'FermZilla All Rounder 30L', 'Corny Keg #1'
    vessel_type             TEXT NOT NULL CHECK (vessel_type IN ('fermenter', 'keg')),
    capacity_ml             REAL NOT NULL,             -- e.g. 18927.06 mL (5 gal)
    status                  TEXT NOT NULL DEFAULT 'available'
                            CHECK (status IN ('available', 'in_use', 'cleaning', 'retired')),
    tap_slot                TEXT,                      -- Optional for kegs: 'Tap 1', 'Tap 2', 'Conditioning'
    notes                   TEXT DEFAULT '',
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE TABLE storage_locations (
    id                      TEXT PRIMARY KEY,
    name                    TEXT NOT NULL UNIQUE,      -- e.g. 'Grain Bin #1', 'Chest Freezer - Hops'
    sort_order              INTEGER NOT NULL DEFAULT 0,-- Controls walk-order in Prep / Pull Sheet!
    zone                    TEXT DEFAULT '',           -- 'Garage', 'Freezer', 'Brew Fridge'
    notes                   TEXT DEFAULT ''
);

CREATE TABLE vendors (
    id                      TEXT PRIMARY KEY,
    name                    TEXT NOT NULL UNIQUE,      -- 'MoreBeer', 'Williams Brewing', 'Great Fermentations'
    priority_rank           INTEGER NOT NULL DEFAULT 99, -- 1 = MoreBeer, 2 = Williams Brewing, 3 = Great Fermentations
    website_url             TEXT NOT NULL DEFAULT '',
    search_url_template     TEXT NOT NULL DEFAULT '',  -- e.g. 'https://morebeer.com/search?q={query}'
    platform_type           TEXT NOT NULL DEFAULT 'custom'
                            CHECK (platform_type IN ('shopify', 'odoo', 'custom')),
    notes                   TEXT DEFAULT ''
);

-- ============================================================================
-- 2. INVENTORY & AUDIT LEDGER
-- ============================================================================

CREATE TABLE inventory_items (
    id                      TEXT PRIMARY KEY,
    name                    TEXT NOT NULL,             -- Display name: 'Maris Otter Pale Ale'
    normalized_name         TEXT NOT NULL,             -- Lowercase stripped key for matching
    category                TEXT NOT NULL CHECK (category IN ('fermentable', 'hop', 'yeast', 'misc')),

    -- Quantity & Canonical Unit
    quantity                REAL NOT NULL DEFAULT 0.0, -- Stored in canonical unit (g, mL, or count)
    unit_kind               TEXT NOT NULL CHECK (unit_kind IN ('mass_g', 'volume_ml', 'count')),
    preferred_display_unit  TEXT,                      -- Optional override: 'lb', 'oz', 'g', 'pkg', 'unit'
    reorder_threshold       REAL,                      -- Optional low-stock warning (canonical unit)

    -- Core & Supplier Attributes
    manufacturer_brand      TEXT DEFAULT '',           -- e.g. 'Briess', 'Artisan Hops', 'Fermentis'
    color_lovibond          REAL,                      -- Color in Lovibond (°L); primary for fermentables (e.g. 1.8)
    location_id             TEXT REFERENCES storage_locations(id) ON DELETE SET NULL,
    location_text           TEXT NOT NULL DEFAULT '',  -- Denormalized/freeform location for fast entry
    vendor_id               TEXT REFERENCES vendors(id) ON DELETE SET NULL,
    supplier_name           TEXT NOT NULL DEFAULT '',  -- e.g. 'MoreBeer', 'Williams Brewing', 'Great Fermentations'
    supplier_url            TEXT NOT NULL DEFAULT '',  -- Canonical product page URL (tracking params stripped)
    supplier_sku            TEXT DEFAULT '',           -- e.g. 'GR301C', 'HMIT1', 'DY26'
    unit_price_usd          REAL,                      -- Reference unit/pack price from supplier
    pack_variants_json      TEXT NOT NULL DEFAULT '[]',-- JSON array of ProductVariant (size, milled/unmilled, sku, price)
    datasheet_url           TEXT DEFAULT '',           -- Technical Data Sheet / SDS PDF URL
    flavor_notes            TEXT DEFAULT '',           -- Aroma/flavor profile & usage notes

    -- Fermentable / Malt Attributes (aligned with MoreBeer & Briess specs)
    fermentable_type        TEXT,                      -- 'base_malt', 'crystal_caramel', 'roasted', 'adjunct', 'sugar', 'dry_extract', 'liquid_extract'
    milled_state            TEXT DEFAULT 'unmilled'
                            CHECK (milled_state IN ('unmilled', 'milled', 'na')),
    potential_sg            REAL,                      -- e.g. 1.037 (37 PPG)
    yield_pct               REAL,                      -- e.g. 80.0
    diastatic_power_lintner REAL,                      -- e.g. 140 °L Lintner
    max_usage_pct           REAL,                      -- e.g. 100.0 for base malt, 15.0 for crystal
    maltster                TEXT,                      -- e.g. 'Briess Malting', 'Crisp', 'Weyermann'

    -- Hop Attributes (aligned with MoreBeer Hop Statistics)
    alpha_acid_pct          REAL,                      -- Active lot AA% used in Tinseth IBU calculations
    alpha_acid_min_pct      REAL,                      -- Cultivar typical min AA% (e.g. 2.0)
    alpha_acid_max_pct      REAL,                      -- Cultivar typical max AA% (e.g. 5.5)
    beta_acid_min_pct       REAL,                      -- Cultivar Beta Acid min % (e.g. 3.0)
    beta_acid_max_pct       REAL,                      -- Cultivar Beta Acid max % (e.g. 5.0)
    alpha_beta_ratio        TEXT DEFAULT '',           -- e.g. '0.40 - 1.83'
    cohumulone_pct_range    TEXT DEFAULT '',           -- % of alpha acids, e.g. '23 - 26%'
    total_oils_ml_100g      TEXT DEFAULT '',           -- mL per 100g dried, e.g. '0.7 - 1.3'
    similar_varieties_json  TEXT NOT NULL DEFAULT '[]',-- e.g. '["Liberty", "German Tradition", "Ultra"]'
    hop_form                TEXT,                      -- 'pellet', 'whole', 'cryo'
    crop_year               INTEGER,                   -- e.g. 2024

    -- Yeast Attributes (aligned with MoreBeer / Fermentis specs)
    yeast_form              TEXT,                      -- 'dry', 'liquid', 'slurry'
    yeast_lab               TEXT,                      -- 'Fermentis', 'White Labs', 'Omega'
    yeast_code              TEXT,                      -- 'US-05', 'W-34/70'
    pack_weight_g           REAL,                      -- e.g. 11.5 (standard dry sachet)
    attenuation_pct         REAL,                      -- Midpoint/typical attenuation % used in FG math (e.g. 80.0)
    attenuation_min_pct     REAL,                      -- e.g. 78.0
    attenuation_max_pct     REAL,                      -- e.g. 82.0
    sedimentation           TEXT,                      -- 'low', 'medium', 'high', 'very_high'
    alcohol_tolerance_min_abv REAL,                    -- e.g. 9.0
    alcohol_tolerance_max_abv REAL,                    -- e.g. 11.0
    ferm_temp_min_c         REAL,                      -- e.g. 17.78 (64°F)
    ferm_temp_max_c         REAL,                      -- e.g. 25.56 (78°F)
    rehydration_notes       TEXT DEFAULT '',           -- Pitching / rehydration instructions

    -- Misc Attributes
    misc_type               TEXT,                      -- 'water_agent', 'fining', 'spice', 'flavor', 'other'
    misc_use                TEXT,                      -- 'mash', 'boil', 'primary', 'secondary', 'kegging'

    -- Metadata
    best_before_date        TEXT,                      -- ISO date 'YYYY-MM-DD'
    brewfather_id           TEXT UNIQUE,               -- Deduplication key for Brewfather sync
    notes                   TEXT DEFAULT '',
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE INDEX idx_inventory_category ON inventory_items(category);
CREATE INDEX idx_inventory_norm_name ON inventory_items(normalized_name);
CREATE INDEX idx_inventory_location ON inventory_items(location_text);

CREATE TABLE ingredient_aliases (
    id                      TEXT PRIMARY KEY,
    alias_normalized        TEXT NOT NULL,             -- e.g. 'pale malt 2 row'
    category                TEXT NOT NULL CHECK (category IN ('fermentable', 'hop', 'yeast', 'misc')),
    inventory_item_id       TEXT NOT NULL REFERENCES inventory_items(id) ON DELETE CASCADE,
    UNIQUE(alias_normalized, category)
);

CREATE TABLE inventory_transactions (
    id                      TEXT PRIMARY KEY,
    inventory_item_id       TEXT NOT NULL REFERENCES inventory_items(id) ON DELETE CASCADE,
    batch_id                TEXT REFERENCES batches(id) ON DELETE SET NULL,
    batch_ingredient_id     TEXT,                      -- Enforces idempotent pull deductions
    transaction_type        TEXT NOT NULL CHECK (transaction_type IN (
                                'initial_import', 'manual_adjust', 'order_received',
                                'batch_pull', 'batch_pull_reversal'
                            )),
    delta_quantity          REAL NOT NULL,             -- Negative for deduction, positive for addition
    balance_after           REAL NOT NULL,
    notes                   TEXT DEFAULT '',
    created_at              TEXT NOT NULL
);

CREATE INDEX idx_inv_tx_item ON inventory_transactions(inventory_item_id, created_at DESC);
CREATE INDEX idx_inv_tx_batch ON inventory_transactions(batch_id);

-- ============================================================================
-- 3. LIBRARY RECIPES (IMPORTED REFERENCE CATALOG) & ACTIVE RECIPES
-- ============================================================================

CREATE TABLE library_recipes (
    id                      TEXT PRIMARY KEY,
    name                    TEXT NOT NULL,
    author                  TEXT DEFAULT '',
    style_name              TEXT DEFAULT '',
    style_category          TEXT DEFAULT '',
    recipe_type             TEXT NOT NULL DEFAULT 'All Grain',
    source_type             TEXT NOT NULL CHECK (source_type IN ('brewfather', 'aha', 'morebeer', 'beerxml', 'beerjson', 'manual')),
    source_external_id      TEXT,                      -- Brewfather recipe ID, canonical AHA URL, or canonical MoreBeer PDF URL
    source_url              TEXT DEFAULT '',
    batch_size_ml           REAL NOT NULL,
    boil_time_min           INTEGER NOT NULL DEFAULT 60,
    efficiency_pct          REAL NOT NULL DEFAULT 75.0,

    -- Cached summary specs for fast catalog search/filtering
    og                      REAL,
    fg                      REAL,
    abv_pct                 REAL,
    ibu                     REAL,
    color_srm               REAL,

    -- Structured Recipe Payload (Canonical JSON validated by Pydantic RecipeSpec)
    recipe_spec_json        TEXT NOT NULL,
    raw_import_payload      TEXT,                      -- Original Brewfather JSON / AHA HTML excerpt
    tags_json               TEXT NOT NULL DEFAULT '[]',
    notes                   TEXT DEFAULT '',
    imported_at             TEXT NOT NULL,
    updated_at              TEXT NOT NULL,
    UNIQUE(source_type, source_external_id)
);

CREATE TABLE recipes (
    id                      TEXT PRIMARY KEY,
    source_library_id       TEXT REFERENCES library_recipes(id) ON DELETE SET NULL,
    equipment_profile_id    TEXT REFERENCES equipment_profiles(id) ON DELETE SET NULL,
    name                    TEXT NOT NULL,
    author                  TEXT DEFAULT 'Big Trees Brewing',
    style_name              TEXT DEFAULT '',
    recipe_type             TEXT NOT NULL DEFAULT 'All Grain',
    status                  TEXT NOT NULL DEFAULT 'active'
                            CHECK (status IN ('active', 'house_regular', 'seasonal', 'archived')),
    batch_size_ml           REAL NOT NULL,
    boil_time_min           INTEGER NOT NULL DEFAULT 60,
    efficiency_pct          REAL NOT NULL DEFAULT 75.0,

    -- Calculated summary specs
    og                      REAL NOT NULL,
    fg                      REAL NOT NULL,
    abv_pct                 REAL NOT NULL,
    ibu                     REAL NOT NULL,
    color_srm               REAL NOT NULL,

    -- Editable Structured Recipe Payload (Canonical JSON validated by Pydantic RecipeSpec)
    recipe_spec_json        TEXT NOT NULL,
    tags_json               TEXT NOT NULL DEFAULT '[]',
    rating                  INTEGER CHECK (rating BETWEEN 1 AND 5),
    write_up                TEXT NOT NULL DEFAULT '',  -- Short beer description shown on My Recipe Details
    notes                   TEXT DEFAULT '',           -- Technical brewing notes
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE TABLE recipe_logos (
    recipe_id               TEXT PRIMARY KEY REFERENCES recipes(id) ON DELETE CASCADE,
    content_type            TEXT NOT NULL CHECK (
                                content_type IN ('image/png', 'image/jpeg', 'image/webp', 'image/gif')
                            ),
    filename                TEXT NOT NULL DEFAULT '',
    size_bytes              INTEGER NOT NULL CHECK (size_bytes > 0),
    sha256                  TEXT NOT NULL,
    data                    BLOB NOT NULL,
    updated_at              TEXT NOT NULL
);

-- ============================================================================
-- 4. BATCHES, BREWING RECIPE ALLOCATIONS, ORDERS & FERMENTATION LOGS
-- ============================================================================

CREATE TABLE batches (
    id                      TEXT PRIMARY KEY,
    batch_number            INTEGER NOT NULL UNIQUE,   -- Sequential human number (e.g. 1, 2, 42 -> BTB-042)
    name                    TEXT NOT NULL,
    recipe_id               TEXT REFERENCES recipes(id) ON DELETE SET NULL,
    equipment_profile_id    TEXT NOT NULL REFERENCES equipment_profiles(id),

    -- Lifecycle Stage
    status                  TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN (
                                'scheduled',     -- On Brew Schedule
                                'ready_to_prep', -- Ready for Prep / Pull Sheet
                                'prepped',       -- Ingredients weighed, pulled & deducted from inventory
                                'brewing',       -- Active brew day
                                'fermenting',    -- In fermenter (fermenter_vessel_id occupied)
                                'serving',       -- Packaged in keg (keg_vessel_id occupied)
                                'completed',     -- Keg kicked / archived
                                'cancelled'
                            )),

    -- Schedule Ordering & Milestone Dates (ISO-8601; internal Carson date only, no external calendar sync)
    scheduled_brew_date     TEXT,                      -- Local 'YYYY-MM-DD'; < today_local partitions into Past Brews
    schedule_order          INTEGER NOT NULL DEFAULT 0,-- Explicit 0-based order in Current Brew Schedule (drag / up-down)
    prepped_at              TEXT,
    inventory_deducted_at   TEXT,                      -- Non-null once Prep deduction commits
    brewed_at               TEXT,                      -- Local 'YYYY-MM-DD' actual date brewed (distinct from scheduled_brew_date)

    -- Frozen Snapshot of Recipe & Calculated Brew Day Plan
    brewing_spec_json       TEXT NOT NULL,             -- Snapshot RecipeSpec (reflects substitutions & AA% tweaks)
    brew_day_plan_json      TEXT NOT NULL,             -- Calculated water vols, strike/mash/mash-out/sparge/hop plan

    -- Target vs. Actual Brew Day Measurements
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

    -- Fermentation Tracking (Required: Fermenter ID + Start Date)
    fermenter_vessel_id     TEXT REFERENCES vessels(id) ON DELETE SET NULL,
    fermenter_code_snapshot TEXT,                      -- Preserves ID e.g. 'FV-1' even if vessel renamed later
    fermentation_started_at TEXT,                      -- ISO date/timestamp
    fermentation_ended_at   TEXT,
    target_ferm_temp_c      REAL,

    -- Serving / Packaging Tracking (Required: Keg ID + Date Kegged)
    keg_vessel_id           TEXT REFERENCES vessels(id) ON DELETE SET NULL,
    keg_code_snapshot       TEXT,                      -- Preserves ID e.g. 'KEG-03'
    kegged_at               TEXT,                      -- ISO date/timestamp
    actual_fg               REAL,
    actual_abv_pct          REAL,
    carbonation_vol_co2     REAL,
    kicked_at               TEXT,                      -- When keg emptied -> moves batch to 'completed'

    brew_day_notes          TEXT DEFAULT '',
    tasting_notes           TEXT DEFAULT '',
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE INDEX idx_batches_status ON batches(status);
CREATE INDEX idx_batches_schedule ON batches(scheduled_brew_date);
CREATE INDEX idx_batches_schedule_order ON batches(status, schedule_order, scheduled_brew_date);

CREATE TABLE batch_ingredients (
    id                      TEXT PRIMARY KEY,
    batch_id                TEXT NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    category                TEXT NOT NULL CHECK (category IN ('fermentable', 'hop', 'yeast', 'misc')),
    recipe_ingredient_name  TEXT NOT NULL,             -- Original name from recipe
    required_quantity       REAL NOT NULL,             -- Canonical unit (g, mL, or count)
    unit_kind               TEXT NOT NULL CHECK (unit_kind IN ('mass_g', 'volume_ml', 'count')),

    -- Inventory Mapping & Substitution
    inventory_item_id       TEXT REFERENCES inventory_items(id) ON DELETE SET NULL,
    allocation_status       TEXT NOT NULL DEFAULT 'unmatched' CHECK (allocation_status IN (
                                'matched',       -- Exact or alias match, sufficient stock
                                'substituted',   -- Brewer chose an alternate in-stock item
                                'shortage',      -- Matched item exists, but stock < required
                                'unmatched'      -- Not in inventory -> needs order or substitution
                            )),
    shortage_quantity       REAL NOT NULL DEFAULT 0.0,

    -- Brewing Metadata Snapshot (for Pull Sheet & Brew Day Schedule)
    color_lovibond          REAL,
    alpha_acid_pct          REAL,
    stage                   TEXT DEFAULT '',           -- 'mash', 'boil', 'hopstand', 'dry_hop', 'primary'
    addition_time_min       REAL,                      -- e.g. 60, 15, 1, 0
    addition_temp_c         REAL,                      -- e.g. 80°C for hopstand
    location_snapshot       TEXT DEFAULT '',           -- Copied from inventory_item for fast Prep sheet

    -- Prep / Pull State
    pulled                  INTEGER NOT NULL DEFAULT 0,
    actual_pulled_quantity  REAL,                      -- Defaults to required_quantity when checked off
    pulled_at               TEXT
);

CREATE INDEX idx_batch_ing_batch ON batch_ingredients(batch_id);

CREATE TABLE order_items (
    id                      TEXT PRIMARY KEY,
    batch_id                TEXT REFERENCES batches(id) ON DELETE SET NULL,
    source_batch_ids_json   TEXT NOT NULL DEFAULT '[]',-- JSON array of scheduled batch IDs contributing to an aggregated order line
    batch_ingredient_id     TEXT REFERENCES batch_ingredients(id) ON DELETE SET NULL,
    inventory_item_id       TEXT REFERENCES inventory_items(id) ON DELETE SET NULL,
    ingredient_name         TEXT NOT NULL,
    category                TEXT NOT NULL CHECK (category IN ('fermentable', 'hop', 'yeast', 'misc')),
    quantity_needed         REAL NOT NULL,             -- Canonical unit
    quantity_to_order       REAL NOT NULL,             -- User may round up to vendor pack size (e.g. 1 lb / 10 lb)
    unit_kind               TEXT NOT NULL CHECK (unit_kind IN ('mass_g', 'volume_ml', 'count')),
    vendor_id               TEXT REFERENCES vendors(id) ON DELETE SET NULL,
    supplier_name           TEXT NOT NULL DEFAULT 'Unassigned Vendor',
    supplier_url            TEXT NOT NULL DEFAULT '',
    status                  TEXT NOT NULL DEFAULT 'needed'
                            CHECK (status IN ('needed', 'ordered', 'received', 'cancelled')),
    ordered_at              TEXT,
    received_at             TEXT,
    notes                   TEXT DEFAULT '',
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE TABLE fermentation_readings (
    id                      TEXT PRIMARY KEY,
    batch_id                TEXT NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    recorded_at             TEXT NOT NULL,
    gravity_sg              REAL,
    temperature_c           REAL,
    source                  TEXT NOT NULL DEFAULT 'manual'
                            CHECK (source IN ('manual', 'tilt', 'rapt_pill', 'ispindel', 'home_assistant')),
    notes                   TEXT DEFAULT ''
);

CREATE INDEX idx_ferm_readings_batch ON fermentation_readings(batch_id, recorded_at);

CREATE TABLE app_settings (
    key                     TEXT PRIMARY KEY,
    value_json              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE TABLE chat_sessions (
    id                      TEXT PRIMARY KEY,
    title                   TEXT NOT NULL DEFAULT 'New Conversation',
    agy_conversation_id     TEXT,
    focus_source            TEXT CHECK (focus_source IN ('recipe', 'library') OR focus_source IS NULL),
    focus_recipe_id         TEXT,
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE INDEX idx_chat_sessions_updated ON chat_sessions(updated_at DESC);

CREATE TABLE chat_messages (
    id                      TEXT PRIMARY KEY,
    session_id              TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    role                    TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content                 TEXT NOT NULL,
    context_summary_json    TEXT,
    created_at              TEXT NOT NULL
);

CREATE INDEX idx_chat_messages_session ON chat_messages(session_id, created_at);
```

> **Idempotent Schema Migration (`backend/carson/db.py`):** Existing Phase 1 SQLite databases are upgraded cleanly at startup via column-existence checks:
> * `ALTER TABLE batches ADD COLUMN schedule_order INTEGER NOT NULL DEFAULT 0;`
> * `ALTER TABLE order_items ADD COLUMN source_batch_ids_json TEXT NOT NULL DEFAULT '[]';`
> * `CREATE INDEX IF NOT EXISTS idx_batches_schedule_order ON batches(status, schedule_order, scheduled_brew_date);`

### 4.3 Domain Data Types (Python Pydantic v2 & TypeScript Mirror)

Using Pydantic v2 on the backend allows auto-generating an OpenAPI 3.1 schema, from which TypeScript interfaces are generated (`openapi-typescript`) so backend and frontend types can **never drift**.

#### Core Canonical Structures (TypeScript Representation)

```typescript
export type IngredientCategory = 'fermentable' | 'hop' | 'yeast' | 'misc';
export type UnitKind = 'mass_g' | 'volume_ml' | 'count';
export type UnitSystem = 'imperial' | 'metric' | 'hybrid';

export type BatchStatus =
  | 'scheduled'
  | 'ready_to_prep'
  | 'prepped'
  | 'brewing'
  | 'fermenting'
  | 'serving'
  | 'completed'
  | 'cancelled';

export interface Vendor {
  id: string;
  name: string;                   // 'MoreBeer' | 'Williams Brewing' | 'Great Fermentations'
  priorityRank: number;           // 1, 2, 3
  websiteUrl: string;
  searchUrlTemplate: string;      // e.g. 'https://morebeer.com/search?q={query}'
  platformType: 'shopify' | 'odoo' | 'custom';
}

export interface ProductVariant {
  title: string;                  // e.g. '10 lb. / Unmilled', '2 oz.', '11.5 G'
  sku: string;                    // e.g. 'GR301F', 'HMIT2', 'DY26'
  priceUsd: number;
  quantityCanonical: number;      // grams / mL / count represented by this pack
  milled?: boolean | null;        // For grains
}

export interface InventoryItem {
  id: string;
  name: string;
  manufacturerBrand?: string;     // 'Briess', 'Artisan Hops', 'Fermentis'
  category: IngredientCategory;
  quantity: number;               // Canonical unit
  reservedQuantity: number;       // Computed from scheduled/ready_to_prep batches
  availableQuantity: number;      // quantity - reservedQuantity
  unitKind: UnitKind;
  preferredDisplayUnit?: string;
  colorLovibond?: number | null;  // °L (Fermentables, e.g. 1.8)
  locationText: string;           // Physical storage location
  vendorId?: string | null;
  supplierName: string;           // Preferred vendor name
  supplierUrl: string;            // Canonical reorder product link
  supplierSku?: string;
  unitPriceUsd?: number | null;
  packVariants: ProductVariant[]; // Available vendor pack sizes & pricing
  datasheetUrl?: string;
  flavorNotes?: string;

  // Fermentable-specific
  fermentableType?: 'base_malt' | 'crystal_caramel' | 'roasted' | 'adjunct' | 'sugar' | 'dry_extract' | 'liquid_extract';
  milledState?: 'unmilled' | 'milled' | 'na';
  potentialSg?: number;
  yieldPct?: number;
  diastaticPowerLintner?: number;
  maxUsagePct?: number;
  maltster?: string;

  // Hop-specific (MoreBeer Hop Statistics aligned)
  alphaAcidPct?: number;          // Active lot AA% for IBU math
  alphaAcidRange?: [number, number];
  betaAcidRange?: [number, number];
  alphaBetaRatio?: string;
  cohumulonePctRange?: string;
  totalOilsMlPer100g?: string;
  similarVarieties: string[];     // Powers automatic batch substitution suggestions
  hopForm?: 'pellet' | 'whole' | 'cryo';
  cropYear?: number;

  // Yeast-specific (MoreBeer / Fermentis aligned)
  yeastForm?: 'dry' | 'liquid' | 'slurry';
  yeastLab?: string;
  yeastCode?: string;
  packWeightG?: number;
  attenuationPct?: number;
  attenuationRange?: [number, number];
  sedimentation?: 'low' | 'medium' | 'high' | 'very_high';
  alcoholToleranceRangeAbv?: [number, number];
  fermTempMinC?: number;
  fermTempMaxC?: number;
  rehydrationNotes?: string;

  // Misc-specific
  miscType?: 'water_agent' | 'fining' | 'spice' | 'flavor' | 'other';
  bestBeforeDate?: string | null;
}

export interface WaterProfile {
  name?: string;                  // Target/style water profile name (e.g. 'Hoppy NEIPA')
  source_name?: string;           // Source water name (e.g. 'Distilled Water', 'RO Water')
  calcium_ppm?: number | null;
  magnesium_ppm?: number | null;
  sodium_ppm?: number | null;
  chloride_ppm?: number | null;
  sulfate_ppm?: number | null;
  bicarbonate_ppm?: number | null;
  ph?: number | null;
  mash_ph?: number | null;
  so4_cl_ratio?: number | null;
}

export interface BjcpStyle {
  code?: string;                  // e.g. '20B', '03D', '26D'
  guide?: string;                 // e.g. 'BJCP 2021', 'BJCP 2015'
  name?: string;
  category?: string;
  og_min?: number | null;
  og_max?: number | null;
  fg_min?: number | null;
  fg_max?: number | null;
  ibu_min?: number | null;
  ibu_max?: number | null;
  abv_min?: number | null;
  abv_max?: number | null;
  color_srm_min?: number | null;
  color_srm_max?: number | null;
}

export interface IngredientInventoryMeta {
  inventory_item_id: string;
  supplier_name: string;
  supplier_url: string;
  location_text: string;
  quantity: number;               // Live on-hand stock in canonical unit
  unit_kind: UnitKind;
}

export interface WaterEquationsSettings {
  trub_chiller_loss_ml: number;   // Default 2839.06 (0.75 gal)
  boil_off_rate_ml_hr: number;    // Default 4542.49 (1.20 gal/hr)
  mash_tun_deadspace_ml: number;  // Default 3500.0 (0.92 gal)
  grain_absorption_ml_g: number;  // Default 1.0 (~0.12 gal/lb)
  water_to_grist_ml_g: number;    // Default 2.8 (~1.34 qt/lb)
  grain_temp_c: number;           // Default 20.0 (68.0 °F)
  strike_temp_constant: number;   // Default 0.2 (Palmer infusion constant)
  sparge_temp_c: number;          // Default 76.67 (170.0 °F)
  no_sparge: boolean;             // Default false
}

export interface RecipeSpec {
  fermentables: Array<{
    inventory_item_id?: string | null;
    name: string;
    amount_g: number;
    color_lovibond: number;       // °L
    potential_sg: number;         // e.g. 1.037
    type: 'grain' | 'sugar' | 'dry_extract' | 'liquid_extract' | 'adjunct';
    add_after_boil?: boolean;
  }>;
  hops: Array<{
    inventory_item_id?: string | null;
    name: string;
    amount_g: number;
    alpha_acid_pct: number;
    form: 'pellet' | 'whole' | 'cryo';
    use: 'first_wort' | 'boil' | 'flameout' | 'hopstand' | 'dry_hop';
    time_min?: number | null;     // Minutes in boil or hopstand
    temp_c?: number | null;       // Hopstand temp (e.g. 80°C)
    dry_hop_day?: number | null;  // Day of fermentation
  }>;
  yeasts: Array<{
    inventory_item_id?: string | null;
    name: string;
    lab?: string;
    code?: string;
    amount_count: number;         // e.g. 1.0 pkg
    form: 'dry' | 'liquid' | 'slurry';
    attenuation_pct: number;
    min_temp_c?: number | null;
    max_temp_c?: number | null;
  }>;
  miscs: Array<{
    inventory_item_id?: string | null;
    name: string;
    amount: number;
    unit_kind: UnitKind;
    unit?: string;                // Display unit preserved from import ('g', 'ml', 'oz', 'tsp', 'items', 'pkg')
    use: string;                  // 'mash' | 'sparge' | 'boil' | 'primary' | 'secondary' | 'bottling'
    time_min?: number | null;
    time_is_days?: boolean;
    type: string;
  }>;
  mash_profile_name?: string;
  mash_steps: Array<{
    name: string;                 // e.g. 'Saccharification', 'Mash Out'
    step_type: string;
    target_temp_c: number;
    duration_min: number;
  }>;
  fermentation_profile_name?: string;
  fermentation_steps: Array<{
    name: string;                 // e.g. 'Primary', 'Diacetyl Rest', 'Cold Crash'
    target_temp_c: number;
    duration_days: number;
  }>;
  water_profile?: WaterProfile | null;
  bjcp_style?: BjcpStyle | null;
  boil_time_min: number;
  carbonation_vol_co2: number;
}

export interface BrewDayPlan {
  totalGrainMassG: number;
  strikeWaterMl: number;
  strikeWaterTempC: number;
  spargeWaterMl: number;
  spargeWaterTempC: number;
  totalWaterMl: number;
  preBoilVolumeMl: number;
  preBoilGravitySg: number;
  postBoilVolumeMl: number;
  fermenterVolumeMl: number;
  mashSteps: Array<{
    name: string;
    targetTempC: number;
    durationMin: number;
    isMashOut: boolean;
  }>;
  boilTimeline: Array<{
    offsetFromEndMin: number;     // 60, 15, 1, 0
    stage: string;
    ingredientName: string;
    amount: number;
    unitKind: UnitKind;
    tempC?: number;
  }>;
  pitchTempC: number;
  fermentationSchedule: Array<{
    name: string;
    targetTempC: number;
    durationDays: number;
  }>;
}

// --- Multi-Batch Brew Schedule & Supplier Order List Types (v1.5) ---

export interface ScheduledBatchEntry {
  id?: string | null;             // Null/omitted for newly staged unsaved entries in client draft
  clientTempId?: string;          // Stable frontend key for drag-and-drop before first save
  batchNumber?: number | null;
  recipeId: string;
  recipeName: string;
  styleName?: string;
  equipmentProfileId?: string | null;
  scheduledBrewDate: string;      // Internal Carson local date 'YYYY-MM-DD' (no external calendar sync)
  scheduleOrder: number;          // 0-based explicit user-controlled sequence
  status: BatchStatus;
  isPast: boolean;                // True when scheduledBrewDate < todayLocalDate
}

export interface ScheduleIngredientContribution {
  entryKey: string;               // batch.id or clientTempId
  recipeId: string;
  recipeName: string;
  scheduledBrewDate: string;
  scheduleOrder: number;
  requiredQuantity: number;       // Canonical unit (g, mL, or count)
  runningBalanceAfter: number;    // On-hand minus cumulative demand through this batch in scheduleOrder
  causesShortage: boolean;        // True if runningBalanceAfter < 0
}

export interface ScheduleIngredientImpact {
  key: string;                    // 'inv:{inventoryItemId}:{unitKind}' or 'unmatched:{category}:{norm}:{unitKind}'
  inventoryItemId?: string | null;
  ingredientName: string;
  category: IngredientCategory;
  unitKind: UnitKind;
  totalRequired: number;          // Sum across all entries in Current Brew Schedule
  onHandQuantity: number;         // Current inventory_items.quantity (0 if unmatched)
  netRemaining: number;           // onHandQuantity - totalRequired (negative => shortage)
  shortageQuantity: number;       // max(0, totalRequired - onHandQuantity)
  hasShortage: boolean;           // Drives prominent RED highlight in UI
  vendorId?: string | null;
  supplierName: string;           // e.g. 'MoreBeer', 'Williams Brewing', or 'Unassigned Vendor'
  supplierUrl: string;            // Canonical product URL opened on ingredient click
  fallbackSearchUrl?: string;     // Preferred-vendor search deep-link if supplierUrl is empty
  contributions: ScheduleIngredientContribution[];
}

export interface BrewScheduleResponse {
  todayLocalDate: string;         // 'YYYY-MM-DD' cutoff used for Current vs. Past partitioning
  currentSchedule: ScheduledBatchEntry[];
  pastBrews: ScheduledBatchEntry[];
  ingredientImpacts: ScheduleIngredientImpact[];
  shortageCount: number;
}

export interface BrewScheduleDraftPayload {
  localDate: string;              // Client local 'YYYY-MM-DD'
  entries: Array<{
    id?: string | null;
    clientTempId?: string;
    recipeId: string;
    scheduledBrewDate: string;
    scheduleOrder: number;
    equipmentProfileId?: string | null;
  }>;
}

export interface SupplierOrderGroup {
  vendorId?: string | null;
  supplierName: string;
  vendorPriority: number;
  items: Array<{
    id: string;
    ingredientName: string;
    category: IngredientCategory;
    quantityNeeded: number;
    quantityToOrder: number;
    unitKind: UnitKind;
    supplierName: string;
    supplierUrl: string;          // Direct clickable link to supplier product page
    fallbackSearchUrl?: string;
    sourceBatchIds: string[];
    status: 'needed' | 'ordered' | 'received' | 'cancelled';
  }>;
}
```

---

## 5. Brewing Calculation Engine

All calculations live in a pure, side-effect-free module (`backend/carson/engine/brewing.py`) with 100% unit test coverage verified against known Brewfather outputs (e.g., Big Trees Brewing's *Sunset Red Ale* and *Falling Leaf Lager*).

### 5.1 Gravity, Efficiency & ABV
* **Gravity Points per Fermentable:**
  $$\text{Points}_i = (\text{potential\_sg}_i - 1.0) \times 1000 \times \text{mass\_lb}_i$$
* **Original Gravity (`OG`):**
  $$\text{OG} = 1.0 + \frac{\sum (\text{Points}_i \times \eta_i)}{1000 \times V_{\text{batch, gal}}}$$
  where $\eta_i = \text{brewhouse\_efficiency}$ for mashed grains and $\eta_i = 1.0$ for sugars/extracts.
* **Final Gravity (`FG`):**
  $$\text{FG} = 1.0 + (\text{OG} - 1.0) \times (1 - \text{attenuation\_fraction})$$
* **ABV (Standard Alternate Formula for accuracy across high-gravity Imperial Stouts):**
  $$\text{ABV\%} = \frac{76.08 \times (\text{OG} - \text{FG})}{1.775 - \text{OG}} \times \frac{\text{FG}}{0.794}$$

### 5.2 Malt Color (Lovibond `°L` → Morey SRM)
* **Malt Color Units (`MCU`):**
  $$\text{MCU} = \sum \frac{\text{mass\_lb}_i \times \text{color\_lovibond}_i}{V_{\text{batch, gal}}}$$
* **Morey SRM:**
  $$\text{SRM} = 1.4922 \times \text{MCU}^{0.6859}$$
  *(When importing Brewfather data expressed in EBC, Carson converts to Lovibond via $\text{SRM} = \text{EBC} / 1.97$ and $^{\circ}\text{L} = (\text{SRM} + 0.76) / 1.3546$.)*

### 5.3 Bitterness (Tinseth IBU with Hopstand Support)
* **Bigness Factor:** $f_G = 1.65 \times 0.000125^{(G_{\text{boil}} - 1.0)}$
* **Boil Time Factor:** $f_T = \frac{1 - e^{-0.04 \times t_{\text{min}}}}{4.15}$
* **Utilization:** $U = f_G \times f_T \times k_{\text{form}}$ (where $k_{\text{form}} = 1.10$ for pellets, $1.00$ for whole leaf).
* **Hopstand / Whirlpool Utilization:** Scaled by an Arrhenius temperature factor for sub-boiling additions (e.g., `80°C / 176°F` yields ~40% of boiling utilization rate).
* **IBU per Addition:**
  $$\text{IBU}_i = \frac{U_i \times \text{mass\_g}_i \times \text{AA\%}_i \times 10}{V_{\text{post\_boil, L}}}$$

### 5.4 Brew Day Water & Strike Temperature Plan (AIO / BrewZilla Aware)
1. **Post-Boil Volume:** $V_{\text{post}} = V_{\text{batch}} + V_{\text{trub\_loss}}$
2. **Pre-Boil Volume:** $V_{\text{pre}} = V_{\text{post}} + \left(\text{boil\_off\_rate} \times \frac{t_{\text{boil}}}{60}\right)$
3. **Grain Absorption Loss:** $V_{\text{abs}} = M_{\text{grain, g}} \times \text{grain\_absorption\_ml\_g}$
4. **Total Water Needed:** $V_{\text{total}} = V_{\text{pre}} + V_{\text{abs}}$
5. **Strike vs. Sparge Split:**
   * If `no_sparge == true`: $V_{\text{strike}} = V_{\text{total}}$, $V_{\text{sparge}} = 0$.
   * Otherwise: $V_{\text{strike}} = (M_{\text{grain, g}} \times \text{water\_to\_grist\_ml\_g}) + V_{\text{mash\_tun\_deadspace}}$, clamped to $\le V_{\text{total}}$, and $V_{\text{sparge}} = \max(0, V_{\text{total}} - V_{\text{strike}})$.
6. **Strike Water Temperature** (Palmer infusion formula, configurable grain temp $T_{\text{grain}}$ [default $20^{\circ}\text{C} / 68^{\circ}\text{F}$] and Palmer constant $C_{\text{strike}}$ [default `0.20`]):
   $$T_{\text{strike, °F}} = \frac{C_{\text{strike}}}{R_{\text{qt/lb}}} \times (T_{\text{mash, °F}} - T_{\text{grain, °F}}) + T_{\text{mash, °F}}$$
   where $R_{\text{qt/lb}}$ is the mash thickness in quarts per pound of grain.
* **Settings Override Integration:** All water equation parameters (`WaterEquationsSettings`) are stored in `app_settings['water_equations']` (defaulting to the primary BrewZilla 65L profile), displayed alongside all 7 equations on `/settings`, and overlaid via `apply_water_equations_to_equipment()` in both `POST /api/v1/recipes/calculate` and `mcp_server.py`.
7. **Mash-Out:** Automatically appended if not already defined in the recipe's mash steps, using `equipment.default_mash_out_temp_c` (`75.56°C / 168°F` for 10 min).

---

## 6. Key Workflow Algorithms

### 6.1 Multi-Batch Brew Schedule, Live Inventory Impact, Save/Cancel & Past Brews

#### 6.1.1 Current Brew Schedule vs. Past Brews Partitioning (Local-Date Cutoff)
* Brew dates (`scheduled_brew_date`) are stored strictly as local ISO date strings (`YYYY-MM-DD`) purely for internal planning inside Carson—**zero calendar reminders, background notifications, ICS feeds, or external calendar integrations** are generated.
* Partitioning between **Current Brew Schedule** and **Past Brews** is deterministic at query time (no brittle midnight cron job required), using `today_local` (supplied by the browser as `local_date=YYYY-MM-DD` or defaulting to server local `date.today().isoformat()`):
  * Eligible planning statuses: `status IN ('scheduled', 'ready_to_prep')`.
  * **Current Brew Schedule:** `scheduled_brew_date >= today_local` (or null), ordered by `schedule_order ASC, scheduled_brew_date ASC, created_at ASC`.
  * **Past Brews List:** `scheduled_brew_date < today_local`, ordered by `scheduled_brew_date DESC, schedule_order ASC`.
* **Automatic Exclusion:** Once a beer's `scheduled_brew_date` falls prior to `today_local`, it automatically moves to **Past Brews** and is **excluded** from the Current Brew Schedule's aggregated ingredient totals, inventory shortage impact, and newly generated supplier order lists.
* **Past Brews Actions:**
  * **Delete (`DELETE /api/v1/schedule/past/{batch_id}`):** Guarded to pre-brew statuses; permanently deletes the batch row (cascading `batch_ingredients` and pruning stale un-ordered `order_items`).
  * **Change Brew Date (`PATCH /api/v1/schedule/past/{batch_id}`):** Updates `scheduled_brew_date`. If `new_date >= today_local`, assigns `schedule_order = COALESCE(MAX(schedule_order), -1) + 1` among current scheduled batches so the beer **immediately moves from Past Brews back into Current Brew Schedule** and enters the aggregated ingredient and inventory impact calculation.

#### 6.1.2 Live Aggregated Ingredient Rollup & Red-Shortage Inventory Impact
A pure server-side computation (`compute_schedule_ingredient_impacts`) backs both `GET /api/v1/schedule` (persisted state) and `POST /api/v1/schedule/preview` (live draft edits before saving):
1. Iterate over entries in the **Current Brew Schedule** in `schedule_order ASC` sequence.
2. For each entry, load `RecipeSpec` from the batch's `brewing_spec_json` (if persisted) or `recipes.recipe_spec_json` (if newly staged in the draft).
3. Resolve every ingredient (`fermentables`, `hops`, `yeasts`, `miscs`) to an `inventory_item_id` using the same deterministic lookup used in `recipes.py`:
   * Explicit `inventory_item_id` → exact `(category, normalize_ingredient_name(name))` → `ingredient_aliases`.
4. Group and sum required quantities in canonical units (`mass_g`, `volume_ml`, `count`) keyed by:
   * `inv:{inventory_item_id}:{unit_kind}` when matched to an inventory item, or
   * `unmatched:{category}:{normalized_name}:{unit_kind}` when not yet in inventory.
5. Maintain running order-aware consumption across entries (`running_balance_after = on_hand - cumulative_required`) so reordering beers immediately reveals which batch in the sequence triggers a stockout.
6. Compute per-ingredient impact metrics:
   * `net_remaining = on_hand_quantity - total_required`
   * `shortage_quantity = max(0.0, total_required - on_hand_quantity)`
   * `has_shortage = shortage_quantity > 1e-6`
   * Any ingredient with `has_shortage == true` renders in **red** in the UI (red shortage badge, red negative remaining delta, subtle red row tint/border).
7. Attach supplier routing metadata (`vendor_id`, `supplier_name`, `supplier_url`) from the linked `inventory_items` row; if unmatched or missing a URL, attach a prebuilt `fallback_search_url` targeting the #1 Approved Vendor.
8. **Manual Refresh & Live Inventory Sync (`POST /api/v1/schedule/refresh`):** Inventory mutations (`inventory.py` and MCP `update_inventory`) immediately call `sync_batch_readiness_for_schedule` and invalidate `['schedule']` / `['batches']` client caches. The Brew Schedule right-hand panel also provides a dedicated **Refresh** button: when clean (`isDirty === false`), it invokes `POST /api/v1/schedule/refresh` to re-sync batch readiness and return fresh impacts; when unsaved draft edits exist (`isDirty === true`), it re-runs `POST /api/v1/schedule/preview` against live inventory without discarding draft edits.

#### 6.1.3 Explicit Save / Cancel Draft Editing (`POST /api/v1/schedule/preview` + `PUT /api/v1/schedule`)
* **Draft Isolation:** On the client, `BrewSchedulePage` keeps `savedSchedule` (last fetched server snapshot) separate from `draftEntries` (local editable array) and tracks `isDirty`.
* Adding a recipe from **My Recipes** + date, changing a date, removing a recipe, or reordering via drag-and-drop / `↑` `↓` buttons mutates only `draftEntries` and fires a debounced (`150ms`) `POST /api/v1/schedule/preview` to recompute live aggregated ingredient totals and red inventory shortages without writing to SQLite.
* **Cancel:** Immediately resets `draftEntries` to `savedSchedule`, clears `isDirty`, and restores the persisted ingredient impact table (zero DB mutations). Navigating away while `isDirty` triggers an unsaved-changes confirmation guard.
* **Save Schedule (`PUT /api/v1/schedule`):** Executes atomically inside a single SQLite `IMMEDIATE` transaction:
  1. Diff submitted `entries` against currently persisted Current Brew Schedule rows (`status IN ('scheduled', 'ready_to_prep') AND scheduled_brew_date >= local_date`):
     * **Deleted entries:** Delete removed scheduled batch IDs (returning `409 Conflict` if a batch has already progressed to `prepped` or later).
     * **Updated entries:** Update `scheduled_brew_date` and `schedule_order` (normalized to `0..N-1`); if a date was changed to `< local_date`, it cleanly transitions to `pastBrews` in the returned response.
     * **Added entries:** Allocate next sequential `batch_number`, snapshot `recipes.recipe_spec_json` + calculated `brew_day_plan_json` using the default or chosen `equipment_profile_id`, insert into `batches` (`status = 'scheduled'`) and `batch_ingredients`.
  2. Commit transaction and return the refreshed `BrewScheduleResponse`.

#### 6.1.4 Generating Supplier-Grouped Order Lists (`POST /api/v1/schedule/generate-orders`)
* **Saved-State Guard:** If the Brew Schedule has unsaved edits (`isDirty === true`), the UI prompts the brewer to **Save Schedule** (or offers one-click **Save & Generate Order List**) before generating orders so supplier lists never diverge from the committed schedule.
* Server computes `ingredientImpacts` over the saved Current Brew Schedule (`scheduled_brew_date >= local_date`) and selects every row with `has_shortage == true`.
* Inside a single SQLite transaction:
  1. Replaces stale `'needed'` rows generated from prior schedule runs while **preserving** any rows already marked `'ordered'` or `'received'` (subtracting already-ordered quantities if applicable so items aren't double-ordered).
  2. Inserts/updates aggregated `order_items` rows storing `quantity_needed = shortage_quantity`, `quantity_to_order = shortage_quantity`, `source_batch_ids_json`, `vendor_id`, `supplier_name`, and canonical `supplier_url`.
* Returns `SupplierOrderGroup[]` sorted by Approved Vendor `priority ASC` (`MoreBeer` → `Williams Brewing` → `Great Fermentations` → custom vendors → `Unassigned Vendor`). Clicking any ingredient opens its `supplier_url` (or `fallback_search_url`) directly in a new tab (`target="_blank" rel="noopener noreferrer"`).

### 6.2 Supplier-Grouped Order List & Receiving (from Stage 1 Brew Schedule)
* `POST /api/v1/schedule/generate-orders` aggregates net shortages across the saved Current Brew Schedule by `(inventory_item_id or normalized_name)` and persists `source_batch_ids_json`.
* `GET /api/v1/orders` returns `SupplierOrderGroup[]` ordered by Approved Vendor priority, preserving direct clickable `supplier_url` per ingredient so clicking an ingredient navigates straight to the supplier's product page.
* `POST /api/v1/orders/{id}/receive`:
  * Runs inside a single SQLite transaction:
    1. Marks `order_items.status = 'received'`, `received_at = now`.
    2. Increments `inventory_items.quantity += quantity_received` (or creates the new `inventory_items` row with the vendor & URL if it was previously unmatched).
    3. Appends an `order_received` row to `inventory_transactions`.
    4. Re-evaluates schedule inventory impact and batch readiness (`scheduled` → `ready_to_prep` when zero shortages remain).

### 6.3 Stage 2 — Atomic Prep / Pull Sheet Inventory Deduction
* The Prep UI sorts `batch_ingredients` by `storage_locations.sort_order`, then `location_snapshot`, then `category`.
* As the brewer weighs each ingredient on mobile, `PATCH /api/v1/batches/{id}/ingredients/{ing_id}/pull` persists `pulled = 1` and `actual_pulled_quantity`.
* Clicking **"Commit Pulled Ingredients & Deduct Inventory"** calls `POST /api/v1/batches/{id}/commit-prep`:
  * Executes inside an `IMMEDIATE` SQLite transaction:
    1. Guard: If `batch.inventory_deducted_at IS NOT NULL`, return `409 Conflict` (prevents double-deduction on flaky Wi-Fi retries).
    2. For each pulled `batch_ingredient` linked to an `inventory_item_id`:
       * Deduct `actual_pulled_quantity` (clamping warning if it goes slightly negative due to scale variance, never blocking brew day).
       * Insert `inventory_transactions` row (`transaction_type = 'batch_pull'`, `delta_quantity = -qty`).
    3. Set `batch.status = 'prepped'`, `batch.inventory_deducted_at = now`.
* `POST /api/v1/batches/{id}/undo-prep` reverses every `batch_pull` transaction for that batch with matching `batch_pull_reversal` ledger entries and clears `inventory_deducted_at`.

### 6.4 Stage 3 — Brew Day Instructions & Brew Log (No Built-In Timers)
* **Instructions View (Static, Tab-Switch Safe):** Stage 3 renders the batch's frozen `brew_day_plan_json` (strike water volume/temp, mash & mash-out steps, sparge water, chronological boil/hop/misc additions, and chill/pitch/fermentation targets) as a clean mobile-optimized instruction sheet with optional tap-to-checkoff step boxes. **No built-in countdown timers, Web Audio chimes, push alerts, or Screen Wake Lock orchestration** are implemented in Phase 2—the brewer uses an external kitchen timer.
* **Log Brew Day & Assign Fermenter (`POST /api/v1/batches/{id}/complete-brewday`):**
  * Primary Stage 3 submission payload:
    * `brewed_at` (`YYYY-MM-DD`, required, defaults to local today in UI — actual date the batch was brewed, stored separately from `scheduled_brew_date`).
    * `actual_og` (`float`, optional/recommended, e.g. `1.064` — validated in `[0.990, 1.200]` when provided).
    * `fermenter_vessel_id` (`string`, optional on draft save, required when sending to fermenter — selected from `vessels` where `vessel_type = 'fermenter'`).
    * Optional secondary actuals: `actual_preboil_sg`, `actual_preboil_vol_ml`, `actual_fermenter_vol_ml`, `actual_mash_temp_c`, `actual_mash_ph`, `brew_day_notes`.
  * **Atomic SQLite Transaction:**
    1. Saves `brewed_at`, `actual_og`, and any optional brew-day actuals/notes onto `batches`.
    2. When `fermenter_vessel_id` is supplied:
       * Validates `vessel_type = 'fermenter'` and `status = 'available'` (or permits retaining the batch's own currently assigned `fermenter_vessel_id` on edit; if reassigning to a different available fermenter, releases the prior fermenter to `'available'`).
       * Atomically marks the chosen fermenter `status = 'in_use'`, records `fermenter_vessel_id` and `fermenter_code_snapshot`, sets `fermentation_started_at = COALESCE(fermentation_started_at, brewed_at)`, and transitions `batch.status = 'fermenting'`.
    3. If the brewer saves draft brew-day values (`PATCH /api/v1/batches/{id}`) without assigning a fermenter yet, persists `brewed_at`, `actual_og`, and notes without occupying a vessel (batch remains in `'prepped'` or `'brewing'`).

### 6.5 Stages 4 & 5 — Vessel State Machine (Fermenters & Kegs)
* **Start / Update Fermentation (`POST /api/v1/batches/{id}/start-fermentation`):**
  * Supports entering `fermenting` directly from Stage 4 (if not already transitioned via Stage 3's `complete-brewday`) or updating the assigned `fermenter_vessel_id` / `fermentation_started_at`.
  * Validates chosen `fermenter_vessel_id` has `vessel_type = 'fermenter'` and `status = 'available'` (releasing any prior fermenter assigned to the same batch if reassigned).
  * Atomically sets vessel `status = 'in_use'`, sets batch `status = 'fermenting'`, records `fermenter_vessel_id`, `fermenter_code_snapshot`, `fermentation_started_at` (defaulting to `brewed_at` or today), and optionally updates `brewed_at` / `actual_og` if supplied.
* **Package to Keg (`POST /api/v1/batches/{id}/keg`):**
  * Validates chosen `keg_vessel_id` has `vessel_type = 'keg'` and `status = 'available'`.
  * Atomically releases previous `fermenter_vessel_id` (`status = 'cleaning'` or `'available'` per user checkbox), marks `keg_vessel_id` as `'in_use'`, sets batch `status = 'serving'`, records `kegged_at`, `actual_fg`, and computes `actual_abv_pct`.
* **Mark Keg Kicked (`POST /api/v1/batches/{id}/kick`):**
  * Atomically releases `keg_vessel_id` (`status = 'cleaning'` or `'available'`), sets `kicked_at`, and moves batch to `status = 'completed'`.

---

## 7. Recipe & Inventory Importer Architecture

All importers output a standardized **`ImportPreviewResponse`** so the UI renders a unified verification screen before committing to the database.

### 7.1 Brewfather Importer (`backend/carson/importers/brewfather.py`)
1. **Brewfather API v2 Direct Sync:**
   * Authenticates via HTTP Basic Auth (`user_id:api_key`, stored server-side in `app_settings` / `.env`, never sent to browser).
   * Endpoints:
     * `GET https://api.brewfather.app/v2/recipes?complete=true&limit=50` (paginates via `start_after` cursor)
     * `GET https://api.brewfather.app/v2/inventory/fermentables`, `/hops`, `/yeasts`, `/miscs`
   * Maps Brewfather metric fields directly into Carson canonical units (`kg → g`, `L → mL`, `EBC → °L`, `°C → °C`), preserving `brewfather_id` for idempotent re-imports.
2. **Brewfather JSON / BeerXML 1.0 / BeerJSON 1.0 File Upload:**
   * Enables offline bulk migration even after a Brewfather subscription is canceled.
   * Extracts full **Mash Profiles** (`mash_profile_name` + steps), **Fermentation Profiles** (`fermentation_profile_name` + multi-stage steps), **Misc Ingredients** (preserving display `unit` and `time_is_days`), **Water Profiles** (`WaterProfile`: target/source name, 6-ion ppm chemistry, pH, mash pH, `SO₄:Cl` ratio), and **BJCP Style** metadata (`BjcpStyle`: code, guide, name, category, OG/FG/IBU/ABV/SRM target ranges).
3. **Idempotent Library Profile Backfill (`db._backfill_library_profiles`):**
   * On `init_db()`, hydrates any existing `library_recipes` rows that lack `water_profile`, `bjcp_style`, `mash_profile_name`, `fermentation_profile_name`, or misc `unit` fields directly from their stored `raw_import_payload`.

### 7.2 American Homebrewers Association (AHA) Importer (`backend/carson/importers/aha.py`)

AHA recipe pages (`homebrewersassociation.org/homebrew-recipe/<slug>/`) use a consistent WordPress DOM (`<article class="recipes">`) without BeerXML downloads or `schema.org/Recipe` JSON-LD. Carson implements a **100% deterministic, section-aware 3-stage pipeline** governed by four strict invariants:

* **Library-Only Destination:** Imported AHA recipes save exclusively to **`library_recipes`** (never directly into `recipes` / My Recipes). Promoting and converting to vendor-backed inventory remains the explicit `LIB-05` workflow.
* **Zero Scaling on Import:** Preserve AHA's exact published **Yield** (`batch_size_ml`), **Efficiency** (`efficiency_pct`), and raw ingredient amounts verbatim. Brewhouse scaling happens only later inside My Recipes (`REC-04`).
* **Deterministic Only (No LLM Calls):** All extraction, unit normalization, schedule parsing, and reconciliation run purely in local Python with zero external AI calls or latency.
* **Authenticated Member Access (No Paywall Bypass):** Fetch publicly first; only when a recipe returns `#members-only-prompt` and the user has stored their own AHA credentials (`app_settings['aha']`, server-side only, password masked on `GET /api/v1/settings`) does Carson authenticate via AHA's official MemberClicks OAuth flow (`homebrewer.memberclicks.net/oauth/v1/authorize` → `POST /ui-login/v1/authenticate` → `POST /index.php?option=com_user&task=loginByToken` → authenticated recipe fetch). Without credentials, return `paywall_detected: true` with a link to Settings and a paste-text/HTML fallback.

#### Stage 1: URL Allowlist, Fetch & Paywall Detection
1. **SSRF Allowlist:** Validate `https` scheme and hostname in `{"homebrewersassociation.org", "www.homebrewersassociation.org"}`.
2. **Fetch:** Request via `httpx` (timeout 15s, browser-compatible `User-Agent` and `Accept: text/html` headers to avoid Cloudflare bot `403`s); also accept pasted recipe text, pasted HTML, or uploaded `.html` / BeerXML files.
3. **Paywall Detection:** If `.ingredients` is absent and member-gate markers (`members-only`, `member-only`, `memberclicks.net/oauth`) are present, return `paywall_detected = true` with a user-facing prompt to paste the recipe text/HTML instead.

#### Stage 2: Section-Aware AHA DOM Extractor (`article.recipes`)
Instead of flat-scraping `<main>`, isolate each semantic DOM region before running any line parser:

| DOM Selector | Extracted Data | Target Field(s) |
|---|---|---|
| `h1.entry-title` | Recipe title | `name` |
| `.entry-header .specs p.spec` | Published `ABV`, `IBU`, `SRM`, `OG`, `FG` | `published_specs` (reconciliation reference) |
| `.recipe-meta .style a[itemprop="recipeCuisine"]` | Top-level style (e.g., `Hybrid Beer`) | `style_name` / `bjcp_style` hint |
| `.ingredients > div:nth-of-type(2)` (`Specifications:`) | `Yield` (e.g. `5 U.S. gal. (18.93 L)`), `Efficiency` (e.g. `67%`), published targets | `batch_size_ml`, `efficiency_pct`, `published_specs` |
| `.ingredients > div:nth-of-type(1)` (`Ingredients:`) | Walk child blocks sequentially by `<p><strong>{Heading}</strong></p>` into scoped buckets: `malts`, `hops`, `water`, `yeast`, `misc` | Routed exclusively to matching section parser |
| `.directions [itemprop="recipeInstructions"]` | Strip sponsor boilerplate (`Brought to you by ...`); extract `author` (`Recipe courtesy of [AHA member] <Name>...`) & competition/style metadata | `author`, `tags`, `notes` (background) |
| `.recipe-additional` | Split by `<p><strong>{Subheading}</strong></p>`: parse `Brewing Notes` for schedules; isolate `Partial Mash Version` / `Extract Version` into `notes` only | `mash_steps`, `fermentation_steps`, `boil_time_min`, `dry_hop_day`, `notes` |

#### Stage 3: Deterministic Section Parsers & Reconciliation Guardrails
1. **Fermentables (`malts` bucket):**
   * Sanitize both closed `(\d+(?:\.\d+)?\s*(?:kg|g|lb|oz))` and **unclosed** `\(\d+(?:\.\d+)?\s*(?:kg|g)` metric parentheticals (handling real-world AHA typos like `8 oz. (227 g melanoidin malt`).
   * Extract inline Lovibond ratings (`20L`, `60L`, `30L`, `60°L`) before falling back to `malt_lookup.guess_malt_specs()`.
   * Classify `type` cleanly (`crystal_caramel`, `roasted`, `specialty`, `adjunct`, `extract`, `sugar`, `base_malt`).
2. **Hops (`hops` bucket):**
   * Enforce strict word boundaries (`0\s*min|flameout|knockout`) so `@ 60 min` and `@ 10 min` boil additions are never misclassified as `0 min` flameout.
   * Parse `(?:@\s*)?(\d+(?:\.\d+)?)\s*(?:min|minutes?)`, alpha acid `% a.a.`, and addition use (`first_wort`, `boil`, `flameout`, `hopstand`, `dry_hop`).
   * Backfill missing whirlpool duration (e.g. `whirlpool 20 min`) and dry-hop duration (e.g. `dry hop 3 days`) from `Brewing Notes`.
3. **Water (`water` bucket):**
   * Normalize typo `S04` → `SO4`, parse target 6-ion ppm chemistry (`Ca`, `Mg`, `Na`, `SO4`, `Cl`, `HCO3`) into `RecipeSpec.water_profile`, and compute `so4_cl_ratio`.
   * Extract inline water salt additions (`gypsum`, `calcium chloride`, `Epsom salts`, `baking soda`, `chalk`, `canning salt`, `lactic/phosphoric acid`) into `RecipeSpec.miscs` with `type="water_agent", use="mash"` (never misparsing `"10 gal."` as `"10 g"`).
4. **Misc / Additional Items (`misc` bucket):**
   * Support both quantified lines (`1 Whirlfloc tablet at 15 min`) and **quantity-less lines** (`Irish moss at 15 min` → default `1.0 unit` / `1 tsp`, `use="boil"`, `time_min=15.0`, `type="fining"`, flagged with a soft confirmation warning).
5. **Yeast (`yeast` bucket):**
   * Ignore section heading nodes (preventing phantom `RecipeYeast(name="Yeast")` entries).
   * Extract all named strains (`White Labs WLP\d+`, `Wyeast \d+`, `SafAle ...`, `SafLager ...`, `Imperial ...`, `Omega ...`, `Lallemand ...`), selecting the first listed strain as primary (`lab`, `code`, `form`) and returning any remaining options in `yeast_alternatives` so the brewer can pick their preferred strain in the Library Import Preview Modal before saving.
6. **Mash & Fermentation Schedules (`Brewing Notes`):**
   * Deterministically extract sequential mash steps (`Mash in at ... Rest N min`, `Ramp up to ... hold N min`, `Mash out at ...`), boil duration (`Boil N min`), and fermentation stages (primary, temperature ramp/diacetyl rest, cold conditioning). When AHA documents dual yeast paths (e.g., ale vs. hybrid lager), expose `fermentation_alternatives` aligned to the selected yeast.
   * Store clean, chrome-free text (Background + Brewing Notes + isolated Partial Mash / Extract Version) in `notes`, and preserve the raw fetched HTML/text in `raw_import_payload`.
7. **Published-vs-Calculated Reconciliation Guardrails:**
   * Compare `calculate_recipe_summary(recipe)` against `published_specs` (`OG`, `FG`, `ABV`, `IBU`, `SRM`).
   * Emit actionable amber warnings inside `ImportPreviewItem.warnings` whenever `|ΔOG| > 0.006`, `|ΔIBU| > 8`, `|ΔSRM| > 3`, or `|ΔABV| > 0.6`, and display Published vs. Calculated stats side-by-side inside the **Library Import Preview Modal** before committing to `library_recipes`.

---

### 7.3 MoreBeer All-Grain Kit PDF Importer (`backend/carson/importers/morebeer_pdf.py`)

MoreBeer recipe kit instruction sheets (`KIT*.pdf`, commonly hosted on `morebeer.com/cdn/shop/files/*.pdf` or `cdn.shopify.com`) pack multiple kit formats (`LME KIT`, `DME KIT`, `Mini Mash`, `ALL-GRAIN KIT`) into side-by-side columns on Page 1 alongside a mixed liquid + dry `SUGGESTED YEAST` block, single- or two-column `HOPS`, `Other Additions`, and a rotated vertical tap-handle cutout, followed by Page 2 `RECIPE TIPS` and `BEER STATS` adjacent to a tasting/record-keeping sheet. Carson implements a **100% deterministic, coordinate-aware PDF extraction pipeline** using pure-Python `pypdf` (`visitor_text` matrix coordinates) with zero LLM calls and zero external system binaries:

* **Library-Only Destination:** Imported MoreBeer PDFs save exclusively to **`library_recipes`** (`source_type = 'morebeer'`), never directly into `recipes` / My Recipes.
* **All-Grain + Dry Yeast Isolation:** Strictly extracts the **All-Grain** fermentable column and **Dry Yeast** recommendations—ignoring LME/DME/Mini-Mash columns, `(Extract Only)` additions, and liquid yeast strains (`White Labs`, `Wyeast`, `Imperial`, `Omega`, `Giga`).

#### Stage 1: SSRF-Guarded Fetch & Product-URL Resolution
1. **Allowlist & Normalization:** Normalize protocol-relative `//morebeer.com/...` URLs to `https://`. Validate `http`/`https` scheme and hostname in `{"morebeer.com", "www.morebeer.com", "cdn.morebeer.com", "cdn.shopify.com", "moreflavor.com", "www.moreflavor.com"}` (re-validating redirect targets and enforcing a 25 MB download cap).
2. **Product-Page Auto-Resolution:** If the user pastes a MoreBeer kit product page URL (HTML response instead of `%PDF`), scan anchors for the recipe sheet `.pdf` link (excluding generic `All-Grain-Brewing*.pdf` instructions) and fetch that PDF automatically. Also support direct `.pdf` uploads via `POST /api/v1/library/import/file`.
3. **Magic-Byte Check:** Verify `%PDF` header before invoking `PdfReader`.

#### Stage 2: Coordinate-Aware Layout Segmentation (`pypdf` `visitor_text`)
Extract upright text runs `(x, y, text)` combining `cm` and `tm` transforms while discarding rotated tap-handle text (`|tm[1]| > 0.1` or `|tm[2]| > 0.1`):
1. **Title & Kit Code (Page 1 Top-Left):** Join wrapped title lines (`x < 290`, above kit headers) and capture optional `XKIT###`/`KIT###` footer code for tags/metadata.
2. **Dry Yeast Extraction (`SUGGESTED YEAST`, Page 1 Top-Right):** Group same-row runs (`x >= 285` and left of tap-handle cutout `x < 435`) and retain only dry yeast lines (`Dry:` / dry yeast brands such as `CellarScience Dry`, `Fermentis Dry`, `Lallemand Dry`, `LalBrew Dry`, `Mangrove Jack's Dry`, `Danstar Dry`). Parse `lab`, `code`, `name`, `form = "dry"`, and realistic `attenuation_pct` / fermentation temp ranges. Select the first dry yeast as primary `recipe_spec.yeasts[0]` and return all extracted dry yeasts in `yeast_alternatives` so the brewer can switch between them in the Import Preview Modal.
3. **All-Grain Fermentables Isolation:** Locate the `ALL-GRAIN` header (`ALL-GRAIN KIT`, `ALL-GRAIN (KIT###)`, or single-column `ALL-GRAIN`) and any sibling headers on the same row (`LME KIT`, `DME KIT`, `Mini Mash`). Compute horizontal boundaries `[x_min, x_max]` via midpoints between adjacent column headers (or full left-of-tap-handle width for single-column All-Grain PDFs), extracting base malts and `SPECIALTY MALTS` strictly above `HOPS` and applying `malt_lookup.guess_malt_specs()`.
4. **Hops (Single- & Two-Column):** Segment between `HOPS` and `Other Additions`. Detect two-column hop blocks (e.g., Pliny the Elder) via X-coordinate clustering of bullet/quantity starts, reading left sub-column then right sub-column top-to-bottom and joining wrapped continuation lines. Parse quantity, form (`Whole` → `leaf`, default `pellet`), reference `alpha_acid_pct`, use (`boil`, `flameout`, `hopstand`, `dry_hop`, `mash`, `first_wort`), time (`time_min` / `dry_hop_day`), and cross-reference `(see recipe tips pg. 2)` against Page 2 all-grain instructions (e.g., mash hops).
5. **Other Additions:** Below `Other Additions` (excluding `XKIT###` footer), skip `(Extract Only)` lines, promote non-duplicate fermentable sugars (e.g., `Corn Sugar`) into `fermentables` (`type = "sugar"`), and add clarifiers/finings/spices to `miscs`.
6. **Page 2 Recipe Tips & Beer Stats:** Isolate left-hand `RECIPE TIPS` (`x < 260`) to extract mash temperature (`MashStep`), fermentation temperature (`FermentationStep`), boil duration, and clean brewer notes; isolate bottom-left `BEER STATS` (`x < 180`) to parse `EST. Original Gravity` (expanding ranges like `1.046–53`), `SRM`, `IBU's`, and `EST. ABV %` into `PublishedRecipeSpecs` for side-by-side Published vs. Calculated reconciliation warnings.

---

### 7.4 Supplier Product Auto-Fill Scraper & Preferred Vendors (`backend/carson/importers/suppliers.py`)

Carson seeds the user's **Preferred Vendor Registry** in ranked priority order:

| Priority | Vendor | Platform | Search URL Template |
|---|---|---|---|
| **1** | **MoreBeer** (`https://morebeer.com`) | Shopify | `https://morebeer.com/search?q={query}` |
| **2** | **Williams Brewing** (`https://www.williamsbrewing.com`) | Custom | `https://www.williamsbrewing.com/Search?Keywords={query}` |
| **3** | **Great Fermentations** (`https://www.greatfermentations.com`) | Odoo | `https://www.greatfermentations.com/shop?search={query}` |

#### Paste-URL Auto-Fill Pipeline (`POST /api/v1/inventory/fetch-supplier-url`)
When the user pastes any supplier product link into the Inventory or Order form:
1. **Canonical URL Normalization:** Strip storefront search/tracking query parameters (e.g., `?_pos=1&_psq=2-row&_psid=...&_ss=e` → `https://morebeer.com/products/2row-malt-briess-malting`).
2. **Vendor-Specific Extractor:**
   * **MoreBeer Adapter (Shopify):**
     * Fetches `<canonical_url>.json` directly (fast, structured Shopify JSON) to extract `title`, `vendor` (manufacturer/maltster/lab), `product_type` (auto-classifies into `fermentable`, `hop`, `yeast`, or `misc`), `body_html`, and all `variants` (pack sizes like `1 lb / 3 lb / 5 lb / 10 lb / 50 lb`, `Milled / Unmilled`, `1 oz / 2 oz / 8 oz / 1 lb`, `11.5 G`, SKU, and price).
     * Runs deterministic spec extractors against `body_html`:
       * **Malt:** Leading Lovibond notation (`1.8° L` → `color_lovibond = 1.8`), milled option detection, and HTML pass for `Documents` PDF links (`Briess_PISB_*`, `SDS`).
       * **Hops:** Parses `Hop Statistics:` block (`Alpha Acids: 2.0 – 5.5%`, `Beta Acids: 3.0 – 5.0%`, `Alpha-Beta Ratio: 0.40 – 1.83`, `Cohumulone: 23 – 26%`, `Total Oils: 0.7 – 1.3`, and comma-separated `Similar Hop Varieties: Liberty, German Tradition, Ultra`). Sets default `alpha_acid_pct` to the range midpoint until the brewer enters the actual lot `AA%` printed on the bag.
       * **Yeast:** Parses `Attenuation: 78-82%`, `Sedimentation Time: Medium`, `Alcohol Tolerance: 9-11% ABV`, `Optimum Fermentation Temp: 64-78°F` (converted to canonical `°C`), pack weight (`11.5 G`), and rehydration notes + `SafAle-*` PDF tech sheet link.
   * **Williams Brewing & Great Fermentations Adapters:**
     * Parse Schema.org `application/ld+json` (`@type: Product`) for title, brand, SKU, price, and description, then apply the shared regex brewing-spec extractor (`°L`, `Alpha Acids`, `Attenuation`, `Flocculation/Sedimentation`, `Fermentation Temp`) for uniform auto-fill.
3. **Interactive Form Population:** Returns a `SupplierProductPreview` payload that populates the Add/Edit Inventory form—never overwriting user-owned fields (`quantity`, `location_text`, or brewer-entered lot `alpha_acid_pct`) without confirmation.

---

### 7.4 Strict 3-Vendor Inventory & Antigravity (`agy`) Ingredient Conversion (`backend/carson/engine/converter.py`)

* **Library vs. Inventory Boundary & Rename Propagation:**
  * `library_recipes` preserves raw text descriptions for malt names, hop varieties, and yeast names imported from Brewfather, AHA, or BeerXML.
  * `inventory_items` dynamically loads the `vendors` table (`ORDER BY priority_rank ASC`) and enforces `validate_allowed_vendor_url(url, approved_vendors)` against the user's current Approved Vendor list (preloaded with MoreBeer, Williams Brewing, and Great Fermentations; add/delete/reorder via `/api/v1/vendors` and `POST /api/v1/vendors/reorder`). Technical specs (**Lovibond `°L`**, AA%, attenuation) and `supplier_url` remain strictly locked to the vendor page (`POST /api/v1/inventory/from-url` supports link-only creation with `quantity = 0` and blank `location_text`; specs can be re-synced via `POST /api/v1/inventory/{id}/refresh`).
  * `PATCH /api/v1/inventory/{id}` allows editing `name`, `quantity`, freeform `location_text`, `reorder_threshold`, `best_before_date`, and `notes`. When `name` changes, `_propagate_inventory_rename_to_recipes()` updates all matching ingredients in `recipes.recipe_spec_json` (by `inventory_item_id` or prior normalized name) and inserts the prior normalized name into `ingredient_aliases`.
* **Live Preferred-Vendor Search with Fermentable Lovibond Extraction (`backend/carson/importers/vendor_search.py` & `malt_lookup.py`):**
  * Concurrently queries **MoreBeer** (`/search/suggest.json`), **Williams Brewing** (`/Search?Keywords=...`), and **Great Fermentations** (`/shop?search=...`) in ranked priority order.
  * For `category == "fermentable"`, runs `extract_lovibond_from_text()` against Shopify HTML `body` snippets, Odoo product cards, and titles (with `MALT_REFERENCE` fallback and non-grain title filtering) to populate `VendorSearchHit.color_lovibond`.
* **Antigravity (`agy`) Recipe Promotion Pipeline (`POST /api/v1/library/{id}/convert-preview` → `POST /api/v1/library/{id}/promote`):**
  * Invokes the local `agy` CLI (`--print --output-format json --disable-slash-commands --json-schema ...`) with the Library recipe's text ingredients (including `color_lovibond`), current Inventory catalog (including `color_lovibond`), and live vendor search results (including `color_lovibond`).
  * `IngredientConversionItem` returns `recipe_color_lovibond`, `matched_inventory_color_lovibond`, `recommended_inventory_color_lovibond`, `recommended_vendor_color_lovibond`, and `vendor_candidates[].color_lovibond` so the conversion modal displays Lovibond ratings for both the recipe grain and every suggested grain (inventory match, dropdown options, and vendor candidates).
  * In the review modal, the user can accept an exact/close inventory match OR click **"Add Link & Use"** to create a link-only (`Qty 0`, no location) inventory item from the recommended vendor URL and map the promoted recipe's ingredient (`inventory_item_id` + name & specs) directly to it.

---

### 7.5 Ask Carson — Antigravity (`agy`) Brewing Advisor Chat (`backend/carson/engine/ask_carson.py` & `routers/chat.py`)

* **Architecture Overview:**
  * **Ask Carson** provides a persisted, multi-turn conversational brewing assistant accessible directly under **Settings** in the navigation menu (`/ask-carson`).
  * Every user prompt is routed through the Carson backend (`POST /api/v1/chat/sessions/{session_id}/messages/stream` for SSE streaming, or `POST /api/v1/chat/sessions/{session_id}/messages` for synchronous JSON), which queries SQLite in read-only fashion to construct a live **Big Trees Brewing Context Snapshot** and sends the enriched prompt to the local **Antigravity (`agy`)** CLI.
* **Live Brewery Context Snapshot Builder (`build_brewery_context_snapshot()`):**
  * **Brewery Settings & Equipment:** Active display units (`unit_system`, `hop_unit`, `color_unit`), default Equipment Profile (e.g., BrewZilla 65L batch size, boil-off rate, efficiency), and priority-ranked Approved Vendors.
  * **Inventory (`inventory_items`):** All items grouped by category (`fermentable`, `hop`, `yeast`, `misc`) with human-formatted on-hand stock (honoring 16 oz → 1 lb rollover and unit preferences, flagging `0` stock explicitly), storage location, supplier, and technical brewing metadata:
    * Fermentables: Lovibond (`°L`), maltster, fermentable type, diastatic power, max usage %, flavor notes.
    * Hops: AA%, hop form, crop year, flavor notes, similar varieties.
    * Yeast: lab, code, form, attenuation %, fermentation temp range, flavor notes.
  * **My Recipes (`recipes`):** Full A–Z list of active recipes with style, batch size, calculated OG/FG/ABV/IBU/SRM, mash/ferm targets, brewer notes, and complete ingredient lists (including Lovibond `°L`, AA%, hop timing/use, and inventory links).
  * **Recipe Library (`library_recipes`):** All imported Brewfather & AHA recipes with source, style, batch size, specs, and ingredient lists. Includes a **context-budget guardrail**: when the library is large (`> 60` recipes), full ingredient bills are always included for any **Focused Recipe** and library recipes matching keywords in the user's question, while remaining library entries are compacted to concise one-line summaries (name, style, OG/IBU/SRM, key ingredients) so prompts stay fast and within model context limits.
  * **Active Cellar & Schedule:** Compact summary of currently scheduled/prepped/fermenting/serving batches and assigned vessels (`FV-*`, `KEG-*`).
  * **Optional Focused Recipe:** When the user selects a specific recipe (`focus_source` = `'recipe'` | `'library'`, `focus_recipe_id`) in the chat header, that recipe's full bill—and live on-hand stock comparison for each ingredient—is pinned at the top of the prompt context.
* **Antigravity (`agy`) Execution & Streaming Protocol:**
  * Resolves the CLI binary via `CARSON_AGY_BIN` or `shutil.which("agy")` (respects `CARSON_DISABLE_AGY=1` for offline/test environments, optional `CARSON_AGY_MODEL`, optional `CARSON_AGY_AGENT`, and `CARSON_ASK_TIMEOUT_SEC` defaulting to `120` seconds).
  * Invokes `agy --print <prompt> --output-format stream-json --disable-slash-commands --print-timeout <timeout>s` (never passes `--dangerously-skip-permissions`; embeds strict read-only advisory instructions so Antigravity answers directly from Carson's live brewery data without executing shell commands or mutating files/databases).
  * **Multi-Turn Continuity:** Stores `agy_conversation_id` returned by `agy`'s `init`/`result` event on `chat_sessions`. Subsequent turns pass `--conversation <agy_conversation_id>` together with a fresh live brewery snapshot (so mid-chat inventory or recipe edits are immediately visible). If resuming `--conversation` fails (e.g., expired session), the engine automatically retries once as a fresh `agy` turn seeded with the recent SQLite `chat_messages` transcript.
  * **NDJSON → SSE Streaming:** Parses `agy` `stream-json` lines (`event: "init"`, `event: "step_update"` where `step_type == "agent_response"` → `text_delta`, and `event: "result"`), streaming `text/event-stream` events (`start`, `delta`, `done`, `error`) to the React chat window and cleanly killing the subprocess on timeout or client disconnect.

---

## 8. REST API Specification (`/api/v1`)

| Domain | Method & Path | Purpose |
|---|---|---|
| **Dashboard** | `GET /api/v1/dashboard` | Active fermenters, active kegs, next scheduled batches, open order counts, low-stock alerts |
| **Library** | `GET /api/v1/library` | Search/filter Library recipes (sorted `LOWER(name) ASC`) |
| | `POST /api/v1/library/import/brewfather-api` | Pull & preview/commit recipes from Brewfather API |
| | `POST /api/v1/library/import/aha` | Fetch & deterministically parse AHA URL (or pasted HTML/text) into Library preview payload (`published_specs`, `yeast_alternatives`, `fermentation_alternatives`, `paywall_detected`, `warnings`, `duplicate_library_id`; no scaling) |
| | `POST /api/v1/library/import/morebeer-pdf` | Fetch & deterministically parse a MoreBeer kit PDF URL (or MoreBeer kit product URL) extracting the All-Grain kit and Dry Yeast into a Library preview payload (`published_specs`, `yeast_alternatives`, `warnings`, `duplicate_library_id`) |
| | `POST /api/v1/library/import/file` | Parse uploaded Brewfather JSON, BeerXML, BeerJSON, AHA HTML, or MoreBeer PDF |
| | `POST /api/v1/library` | Commit verified import into `library_recipes` |
| | `POST /api/v1/library/{id}/convert-preview` | Run Antigravity (`agy`) + live vendor search conversion preview (with grain Lovibond ratings) |
| | `POST /api/v1/library/{id}/promote` | Promote Library recipe into active `recipes` table with mapped `inventory_item_id`s |
| **Recipes** | `GET /api/v1/recipes` | List curated recipes (`LOWER(name) ASC`) with `logo_url`, `write_up`, live `stock_readiness`, and `ingredient_links` (vendor URL, location, stock qty) |
| | `GET /api/v1/recipes/{id}` | Full recipe detail with `logo_url`, `write_up`, live `stock_readiness`, and `ingredient_links` |
| | `POST /api/v1/recipes` / `PUT /api/v1/recipes/{id}` | Create or update recipe, `write_up`, and `notes` (auto-recalculates OG/FG/IBU/SRM/ABV) |
| | `PATCH /api/v1/recipes/{id}` | Partial metadata update for `write_up` (max 1000 chars) and/or `notes` without recalculating recipe spec |
| | `POST /api/v1/recipes/{id}/logo` | Upload or replace recipe logo (PNG/JPEG/WebP/GIF verified by magic bytes, max 2 MiB, stored in `recipe_logos`) |
| | `GET /api/v1/recipes/{id}/logo` | Serve stored recipe logo bytes with `ETag`/`If-None-Match` (`304`), `X-Content-Type-Options: nosniff`, and cache-busted `?v=` immutability |
| | `DELETE /api/v1/recipes/{id}/logo` | Remove recipe logo and return updated `RecipeOut` (`logo_url: null`) |
| | `POST /api/v1/recipes/calculate` | Stateless live math + water/mash preview applying saved `water_equations` settings |
| | `POST /api/v1/recipes/{id}/scale` | Scale recipe to target batch volume & equipment efficiency |
| **Inventory** | `GET /api/v1/inventory` | List items (filter by `category`, `location`, `vendor`, `q`, `low_stock`), includes `reserved` & `available` |
| | `POST /api/v1/inventory/from-url` | Add vendor-validated item from approved vendor product URL (supports link-only `Qty = 0`, blank location) |
| | `GET /api/v1/inventory/vendor-search` | Live priority-ranked product search across Approved Vendors (with fermentable `color_lovibond`) |
| | `PATCH /api/v1/inventory/{id}` | Update user-editable fields (`name`, `quantity`, `location_text`, `notes`, `reorder_threshold`, `best_before_date`; keeps Lovibond & vendor URL locked; propagates renames to My Recipes) |
| | `POST /api/v1/inventory/{id}/refresh` | Re-scrape vendor product URL to refresh specs without touching quantity or location |
| | `POST /api/v1/inventory/{id}/adjust` | Quick stock adjustment with ledger entry |
| | `GET /api/v1/inventory/{id}/transactions` | View audit trail for an item |
| | `POST /api/v1/inventory/fetch-supplier-url` | Scrape Approved Vendor URL to auto-fill ingredient specs, variants & pricing |
| | `POST /api/v1/inventory/import/brewfather` | Import inventory items from Brewfather API/JSON |
| **Brew Schedule** | `GET /api/v1/schedule` | Fetch Current Brew Schedule (`>= local_date`, ordered by `schedule_order`), Past Brews (`< local_date`), and live aggregated `ingredient_impacts` with red-shortage flags |
| | `POST /api/v1/schedule/preview` | Stateless draft calculation: evaluate unsaved schedule additions, removals, date edits, and reordering to return live aggregated ingredient totals & inventory impact |
| | `PUT /api/v1/schedule` | Atomically Save all drafted Brew Schedule edits (add, remove, date change, reorder) in one SQLite transaction |
| | `POST /api/v1/schedule/generate-orders` | Generate/refresh Supplier-Grouped `order_items` from net shortages across the saved Current Brew Schedule |
| | `PATCH /api/v1/schedule/past/{batch_id}` | Update `scheduled_brew_date` on a Past Brew (moves back to Current Brew Schedule when `new_date >= local_date`) |
| | `DELETE /api/v1/schedule/past/{batch_id}` | Permanently delete a Past Brew item |
| **Batches** | `GET /api/v1/batches` | List batches (filter by status or date range) |
| | `POST /api/v1/batches` | Create/snapshot a single batch from Recipe + Equipment Profile |
| | `GET /api/v1/batches/{id}` | Full batch state, Brewing Recipe, allocations, BrewDayPlan, readings |
| | `PATCH /api/v1/batches/{id}` | Update schedule date, brew date (`brewed_at`), actual OG (`actual_og`), optional brew-day actuals & notes |
| | `PATCH /api/v1/batches/{id}/ingredients/{ing_id}/pull` | Mark ingredient weighed/pulled on Prep sheet |
| | `POST /api/v1/batches/{id}/commit-prep` | Atomically deduct pulled ingredients from inventory |
| | `POST /api/v1/batches/{id}/undo-prep` | Reverse batch pull ledger entries |
| | `POST /api/v1/batches/{id}/complete-brewday` | Atomically log Brew Date (`brewed_at`), Actual OG (`actual_og`), optional actuals/notes, assign Fermenter ID (`fermenter_vessel_id`), and transition to `fermenting` |
| | `POST /api/v1/batches/{id}/start-fermentation` | Assign or update Fermenter ID & fermentation start date from Stage 4 |
| | `POST /api/v1/batches/{id}/readings` | Log gravity/temp reading (manual or telemetry webhook) |
| | `POST /api/v1/batches/{id}/keg` | Assign Keg ID, kegged date, FG & release fermenter |
| | `POST /api/v1/batches/{id}/kick` | Record kicked date, release keg & complete batch |
| **Orders** | `GET /api/v1/orders` | Supplier-grouped order list (`SupplierOrderGroup[]`) with clickable `supplier_url` per ingredient |
| | `POST /api/v1/orders/{id}/receive` | Mark received & atomically add stock into Inventory |
| **Equipment** | `CRUD /api/v1/equipment-profiles` | Manage brewhouse profiles (BrewZilla 65L 10 gal default seeded) |
| | `CRUD /api/v1/vessels` | Manage Fermenters (`FV-*`) & Kegs (`KEG-*`) |
| | `CRUD /api/v1/vendors` & `POST /api/v1/vendors/reorder` | Manage dynamic Approved Vendor list & priority ranks |
| **Settings** | `GET/PUT /api/v1/settings` | Unit system (`imperial`/`metric`/`hybrid`), **Water Calculation Equations** (`water_equations`), Brewery metadata, Brewfather API config |
| | `GET /api/v1/backup/download` | Safe online SQLite backup download (`.db` snapshot) |
| **Ask Carson** | `GET /api/v1/chat/status` | Check Antigravity (`agy`) availability, configured model, and live brewery context counts (`recipes`, `inventory`, `library`, `active_batches`) |
| | `GET /api/v1/chat/sessions` | List saved Ask Carson chat sessions ordered by `updated_at DESC` |
| | `POST /api/v1/chat/sessions` | Create a new chat session (with optional `title`, `focus_source`, `focus_recipe_id`) |
| | `GET /api/v1/chat/sessions/{id}` | Fetch chat session metadata and full ordered message transcript |
| | `PATCH /api/v1/chat/sessions/{id}` | Update session `title` or optional focused recipe (`focus_source`, `focus_recipe_id`) |
| | `DELETE /api/v1/chat/sessions/{id}` | Delete a chat session and cascade-delete its messages |
| | `POST /api/v1/chat/sessions/{id}/messages` | Send a question to Antigravity (`agy`) with live brewery context and return persisted user + assistant messages |
| | `POST /api/v1/chat/sessions/{id}/messages/stream` | Send a question to Antigravity (`agy`) with live brewery context and stream SSE events (`start`, `delta`, `done`, `error`) |

---

## 9. Frontend Architecture (Laptop & Mobile Phone PWA)

### 9.1 Responsive Layout Strategy
* **Mobile-First Breakpoints (Tailwind CSS):**
  * `< 768px` (Phone): Single-column card stack, fixed bottom 5-tab navigation bar (`64px` + `env(safe-area-inset-bottom)`), sticky top header with compact stepper pills inside Batch Workspace.
  * `768px – 1023px` (Tablet — ideal for brewhouse Android tablets): Compact left icon rail (`64px`) + 2-column Brew Day / Prep layout.
  * `≥ 1024px` (Laptop/Desktop): Full left sidebar (`240px`), high-density sortable tables for Inventory/Library/Recipes, 2-panel **Multi-Batch Brew Schedule & Live Inventory Impact** workspace (ordered brew queue on left, aggregated ingredient table with red shortage highlighting on right, Save/Cancel toolbar, Past Brews tab, and Supplier Order List), and side-by-side Recipe + Spec Panel during editing.

### 9.2 Brew Day Mobile Experience (Instructions & Logging)
* **Static, Tab-Switch-Safe Instruction Sheet:** Stage 3 renders the frozen `BrewDayPlan` (Water/Strike/Mash, Ordered Boil/Hop/Misc Schedule, Chill/Pitch/Fermentation Targets) with large, wet-hand-friendly step checkoff boxes persisted in `localStorage` (`carson_brewday_checks_<batchId>`) purely for visual progress. Because timing is handled by the brewer's external kitchen timer, switching mobile apps, locking the phone, or reloading the tab has zero impact on brew day.
* **No Built-In Timers or Wake Lock (Phase 2):** Countdown timers, Web Audio chimes, browser Screen Wake Lock hooks, and push notification scheduling are intentionally omitted from Phase 2 to keep the client lean and reliable.
* **Primary Brew Day Log Card:** Anchored cleanly below the instructions with 48px+ inputs for **Brew Date** (`<input type="date">` defaulting to local today), **Actual OG** (numeric decimal keypad, showing Target OG inline), **Fermenter** selector (showing `Available` vs `In Use` badges from `/api/v1/vessels`), collapsible optional actuals/notes, and a single **"Save Brew Log & Start Fermentation"** action.

### 9.3 Frontend Module Structure
```text
frontend/
├── public/
│   ├── manifest.webmanifest       # PWA install metadata ("Carson — Big Trees Brewing")
│   └── icons/                     # 192x192, 512x512 maskable icons
└── src/
    ├── api/
    │   └── client.ts              # Typed REST client & domain interfaces (RecipeSpec, IngredientInventoryMeta, WaterEquationsSettings)
    ├── lib/
    │   └── units.ts               # Lossless canonical <-> Imperial/Metric/Hybrid formatters (with 16 oz -> 1 lb rollover)
    ├── components/
    │   ├── AppShell.tsx           # Responsive Desktop Sidebar + Mobile BottomNav
    │   ├── RecipeDetailContent.tsx # Shared Recipe Detail renderer (Style ranges, Ingredients w/ vendor links & locations & stock toggle, Mash, Fermentation, Water)
    │   ├── QrLabelModal.tsx       # Printable 1.5" x 1.5" QR label generator
    │   └── SrmSwatch.tsx          # SRM beer color swatch
    └── pages/
        ├── DashboardPage.tsx      # Cellar (Fermenters & Kegs) + Next Brews
        ├── LibraryPage.tsx        # A–Z Library Catalog, Import Modal, Detail Modal, AntigravityConvertModal (w/ Lovibond ratings)
        ├── RecipesPage.tsx        # A–Z Selected Brew List w/ BJCP & Stock Readiness badges
        ├── RecipeDetailPage.tsx   # Unified Library-style Detail (/recipes/:id): vendor links, locations, clickable stock toggle, Scale, editable Notes
        ├── RecipeEditorPage.tsx   # Column-titled Recipe Editor (/recipes/new & /recipes/:id/edit)
        ├── InventoryPage.tsx      # Category Tabs, Vendor Search/URL Add, EditStockModal (editable Name, locked °L & URL)
        ├── InventoryDetailPage.tsx # Ingredient Detail, Stock/Name/Location Edit, QR Label Print, Ledger
        ├── BatchesPlaceholderPage.tsx # Phase 2 Batches workspace preview (to be replaced by BrewSchedulePage, OrderListPage, BatchWorkspacePage)
        ├── BrewSchedulePage.tsx       # [Phase 2] Multi-batch schedule builder (Save/Cancel draft, reorder, live red-shortage impact, Past Brews)
        ├── OrderListPage.tsx          # [Phase 2] Supplier-grouped order list w/ clickable ingredient -> supplier page & Receive to Stock
        ├── EquipmentPage.tsx      # BrewZilla 65L Profile, Fermenters, Kegs, Dynamic Approved Vendors
        ├── SettingsPage.tsx       # Units, Water Calculation Equations (7 live formulas + editable defaults), Brewfather Sync, SQLite Backup
        └── AskCarsonPage.tsx      # Ask Carson — Antigravity streaming chat window w/ live brewery context & focus recipe selector
```

### 9.4 Visual Theme & Dark Beer Color System (`malt-*` & `ale-canvas` Tailwind v4 `@theme`)
Carson replaces cold blue-black/slate surfaces with a bespoke **Dark Beer** Tailwind CSS v4 `@theme` color scale (`ale-canvas`, `malt-*`, and `stout-veil`) defined in `frontend/src/index.css`. To give crisp visual separation between boxes and the workspace background without harsh brightness, the right-hand `<main>` workspace canvas uses a warmer, lighter **Nut Brown Ale (`ale-canvas` `#6E462B`)**, while cards, modals, sidebar, and recessed wells use deeper **Dark Lager (`#331D10`)** and **Roasted Stout (`#22130A`)** surfaces with subtle stout drop elevation:

| Token | Hex | Beer Style Inspiration | UI Role |
|---|---|---|---|
| `stout-veil` | `#180C05` | Imperial Stout Shadow | Modal backdrop scrim (`bg-stout-veil/80`) & card elevation shadows |
| `malt-950` | `#22130A` | Roasted Stout (`~39 SRM`) | Recessed input/table wells, dark CTA button text |
| `malt-900` | `#331D10` | Munich Dunkel / Dark Lager (`~28 SRM`) | Primary cards/boxes, sidebar, mobile header, bottom nav, modals, PWA `theme_color` |
| `malt-800` | `#492A17` | Deep English Brown Ale (`~22 SRM`) | Card borders, table dividers, secondary buttons, hover fills |
| `malt-700` | `#633B22` | Toasted Caramel Brown (`~17 SRM`) | Input borders, button hover fills, active neutral pills, unknown-SRM swatch fallback |
| `ale-canvas` | `#6E462B` | Warm Nut Brown Ale (`~14 SRM`) | Right-hand `<main>` workspace canvas — clearly lighter than `malt-900`/`malt-800` boxes (`1.94:1` surface separation) yet warm and glare-free |
| `malt-600` | `#845232` | Copper Amber Malt | Strong dividers & emphasis borders |
| `malt-500` | `#C19B74` | Biscuit Malt | Subtle captions, empty hints, placeholders |
| `malt-400` | `#E0C4A0` | Munich Malt | Secondary labels, subtitles, inactive navigation icons (`4.88:1` on `ale-canvas`, `9.50:1` on `malt-900`) |
| `malt-300` | `#EEDAC0` | Pale Malt | Standard body text |
| `malt-200` | `#F6EAD7` | Oat Cream | Emphasized body text |
| `malt-100` | `#FCF4E8` | Stout Head / Nitro Foam | Primary headings and foreground text (`7.48:1` on `ale-canvas`, `14.54:1` on `malt-900`) |
| `malt-50` | `#FFFBF4` | Crisp Beer Foam | Brightest highlight text |

* **Accents & Semantic Statuses:** Primary CTAs and active navigation states retain warm **amber/copper (`amber-500` / `amber-400`)**, while operational status chips keep high-contrast `emerald`, `sky`, `purple`, `rose`, and `red` tokens (all verified WCAG AA/AAA against `malt-950` and `malt-900`).
* **PWA & Brand Assets:** `frontend/index.html` (`theme-color: #331D10`), `frontend/public/manifest.webmanifest` (`background_color: #6E462B`, `theme_color: #331D10`), and `frontend/public/icon.svg` stay synchronized with the palette.
* **SVG & Print Exceptions:** Fermentation gravity chart gridlines/axes (`FermentationTab.tsx`) use `malt-800` / `malt-400` / `malt-900` hex tokens; printable thermal/paper QR labels (`QrLabelModal.tsx`) intentionally preserve `#000000` on `#ffffff` for reliable optical scanning.

---

## 10. Repository Structure, Deployment & Operations

### 10.1 Monorepo Directory Layout (`skullcreak/carson`)
```text
carson/
├── README.md
├── pyproject.toml                 # Python 3.12+, uv-managed dependencies
├── uv.lock
├── run.sh                         # Local launcher (--build, --dev, default port 8085)
├── Dockerfile                     # Multi-stage build (Node Vite build -> Python slim runtime)
├── docker-compose.yml             # Single-container deployment with persistent /data volume
├── scripts/
│   └── carson-update.sh           # Automated git pull, uv sync, PWA build, launchd restart & health check
├── docs/
│   ├── PRD.md
│   └── TECHNICAL_DESIGN.md
├── backend/
│   ├── carson/
│   │   ├── main.py                # FastAPI entrypoint + SPA static file mount
│   │   ├── config.py              # Environment / paths configuration
│   │   ├── db.py                  # SQLite WAL engine, defaults seeding & idempotent profile backfill
│   │   ├── schemas.py             # Pydantic v2 request/response, RecipeSpec, WaterEquationsSettings
│   │   ├── mcp_server.py          # Carson MCP server ('carson', read-only default, --allow-writes gate)
│   │   ├── engine/                # brewing.py (math + water/mash), converter.py (Antigravity + fallback), ask_carson.py (Ask Carson context + agy chat), units.py
│   │   ├── importers/             # brewfather.py, aha.py, morebeer_pdf.py, suppliers.py, vendor_search.py, malt_lookup.py
│   │   └── routers/               # dashboard.py, equipment.py, inventory.py, library.py, recipes.py, schedule.py, batches.py, orders.py, settings.py, chat.py
│   └── tests/                     # 27-test pytest unit & integration suite
└── frontend/                      # React + TypeScript + Vite + Tailwind PWA
```

### 10.2 Deployment, Operations & Backup
* **Live Service:** Runs natively via macOS `launchd` (`com.skullcreak.carson`) on port **`8085`** (`CARSON_PORT=8085`), reverse-proxied behind **Caddy** with Let's Encrypt HTTPS at **`https://carson.treehouse.gotabot.ai/`** (host `192.168.1.118`).
* **Auto-Updater:** `scripts/carson-update.sh` pulls `origin/main`, syncs Python dependencies with `uv`, rebuilds `frontend/dist`, restarts `com.skullcreak.carson`, and verifies `GET /api/v1/health`.
* **Persistence & Backups:** Single SQLite WAL database (`data/carson.db`) plus one-click online snapshot download (`GET /api/v1/backup/download`) in Settings.

### 10.3 MCP Server & Phase 3 Integration Hooks (Gotabot & Home Assistant)
* **Carson MCP Server (`backend/carson/mcp_server.py`, server name `carson`, entrypoint `carson-mcp`):** Implemented stdio/streamable-HTTP MCP server registered with Antigravity (`agy mcp add carson`) in least-privilege read-only default mode (`--allow-writes` / `CARSON_MCP_ALLOW_WRITES=1` gate for mutations), with flat schemas (zero `anyOf`/`oneOf`/`$ref`) and stderr-only logging. Exposes 13 workflow tools:
  * **Overview:** `brewery_overview` (counts across inventory, recipes, batches, vessels, low stock, and approved vendors).
  * **Inventory:** `search_inventory` (category, query, location, `in_stock_only`, `low_stock_only`, pagination) and `get_inventory_item` (full specs + recent ledger transactions).
  * **Recipes:** `list_my_recipes` (with live stock readiness), `search_recipe_library`, `get_recipe_details` (specs, ingredients, mash/fermentation steps, BrewZilla water plan, write-up, notes), and `check_recipe_inventory_conversion`.
  * **Brew Schedule:** `get_brew_schedule` (chronological current schedule, past unstarted brews, batch readiness, and live aggregated ingredient impacts & shortages via `schedule._load_persisted_schedule`).
  * **Kegs & Fermenters:** `get_vessels_status` (filterable by `vessel_type` and `status`, returning fermenters and kegs with tap slots, capacity, active `fermenting`/`serving` batches, days fermenting / days on tap, latest & recent `fermentation_readings` in °F/°C, and recipe matching for manually labeled vessels).
  * **Vendors & Gated Writes:** `search_approved_vendors`, `manage_approved_vendors` (`list` read-only; `add`/`delete`/`set_priority` gated), `add_inventory_from_vendor_url` (gated), and `update_inventory_stock_and_location` (gated; triggers live schedule readiness sync).
* **Telemetry Ingestion Endpoint (Phase 3):** Planned `POST /api/v1/telemetry/{vessel_code}` to accept `{ gravity_sg, temperature_c, source }` from Home Assistant automations, TiltBridge, or RAPT Pill webhooks.
