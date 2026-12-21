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

# 3. Start Carson (serves API + Web App on http://localhost:8080)
uv run uvicorn carson.main:app --host 0.0.0.0 --port 8080
```

For hot-reload frontend development, run FastAPI on `:8080` and `cd frontend && npm run dev` on `:5173` (proxied to `/api`).

## Mini PC Deployment (Docker Compose)

```bash
docker compose up -d --build
```
Carson persists all data in `./data/carson.db` and listens on port `8080`.
