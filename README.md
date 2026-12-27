# Carson — Big Trees Brewing

**Carson** is a self-hosted, subscription-free brewery management web application designed for both laptop and mobile phone (PWA).

## Documentation
* [Product Requirements Document (PRD)](docs/PRD.md)
* [Technical Design Document](docs/TECHNICAL_DESIGN.md)

## Phase 1 Implemented Features
* **Recipe Library:** Import from Brewfather (API v2, JSON), American Homebrewers Association (AHA URL or pasted text), BeerXML, and BeerJSON; search, filter, inspect, and promote to your active brew list.
* **My Recipes:** Curated active brew lineup with live brewing math (OG, FG, ABV, Tinseth IBU, Morey SRM from Lovibond `°L`, BU:GU, Strike/Sparge Water & Strike Temp), one-click volume scaling, and live inventory readiness badges.
* **Inventory:** Full CRUD for Fermentables (`°L`, milled/unmilled, PPG), Hops (`AA%`, Beta, Ratio, Cohumulone, Total Oils, Similar Varieties), Yeast (`Attenuation`, Sedimentation, Alcohol Tolerance, Optimum Temp), and Misc—with **Storage Locations**, **Preferred Vendors** (`1. MoreBeer`, `2. Williams Brewing`, `3. Great Fermentations`), **Paste-URL Auto-Fill**, `+/-` quick adjustments, and an immutable stock ledger.
* **Equipment, Vessels & Settings:** Pre-seeded BrewZilla 65L profiles, Fermenter (`FV-*`) & Keg (`KEG-*`) registries, storage locations, US Imperial / Metric / Hybrid unit preferences, server-side Brewfather credential storage, and one-click SQLite backup download.

## Quick Start

```bash
./run.sh            # Start Carson (builds frontend automatically if needed)
./run.sh --build    # Force rebuild frontend PWA before starting
./run.sh --dev      # Run FastAPI (--reload) + Vite dev server
```

## Local Development

```bash
# 1. Install backend dependencies & run tests
uv sync
uv run pytest

# 2. Build frontend PWA (served automatically by FastAPI)
cd frontend && npm install && npm run build && cd ..

# 3. Start Carson (serves API + Web App on http://localhost:8085)
uv run uvicorn carson.main:app --host 0.0.0.0 --port 8085
```

For hot-reload frontend development, run FastAPI on `:8085` and `cd frontend && npm run dev` on `:5173` (proxied to `/api`).

## Mini PC Deployment (Docker Compose)

```bash
docker compose up -d --build
```
Carson persists all data in `./data/carson.db` and listens on port `8085`.

## MCP Server (`carson`)

Carson ships with an official MCP v2 server named **`carson`** (`carson-mcp` entrypoint) designed with workflow-oriented tools, paginated payloads, flat schemas (zero `anyOf`/`$ref`), stderr-only logging, and least-privilege **read-only default** access.

```bash
# Run in default read-only stdio mode
uv run carson-mcp

# Run with write tools enabled (add inventory by vendor URL, update stock/location, manage approved vendors)
uv run carson-mcp --allow-writes
```

### Available Tools
* **Overview:** `brewery_overview`
* **Inventory:** `search_inventory` (supports `category`, `query`, `location`, `in_stock_only`, `low_stock_only`), `get_inventory_item`
* **Recipes:** `list_my_recipes` (with live stock readiness), `search_recipe_library`, `get_recipe_details` (specs, ingredients, BrewZilla water plan, write-up), `check_recipe_inventory_conversion`
* **Brew Schedule:** `get_brew_schedule` (chronological upcoming brews, past brews, readiness, aggregated ingredient impacts & shortages)
* **Kegs & Fermenters:** `get_vessels_status` (tap slots, active batches, days fermenting/on tap, latest gravity & temp readings, manually labeled vessels)
* **Vendors & Gated Writes (`--allow-writes`):** `search_approved_vendors`, `manage_approved_vendors`, `add_inventory_from_vendor_url`, `update_inventory_stock_and_location`

### Register with Antigravity (`agy`)
```bash
# Read-only (recommended default)
agy mcp add carson -- /Users/brad/.local/bin/uv --directory /Users/brad/dev/skullcreak/carson run carson-mcp

# Or with write tools enabled
agy mcp add carson -- /Users/brad/.local/bin/uv --directory /Users/brad/dev/skullcreak/carson run carson-mcp --allow-writes
```
