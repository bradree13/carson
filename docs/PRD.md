# Carson — Product Requirements Document (PRD)

**Project:** Carson (Big Trees Brewing Management System)  
**Repository:** `skullcreak/carson`  
**Version:** 1.11  
**Date:** December 26, 2026  
**Status:** Active — Phase 1 & Phase 2 Implemented & Live (`https://carson.treehouse.gotabot.ai/`); Carson MCP Server Expanded for Inventory, Recipes, Brew Schedule, and Kegs/Fermenters Status

---

## 1. Executive Summary & Strategic Vision

**Carson** is a self-hosted, subscription-free brewing operations web application built specifically for **Big Trees Brewing**. It replaces commercial SaaS tools like Brewfather with a streamlined, inventory-driven, end-to-end brewing workflow tailored to how homebrewing actually happens—from discovering and curating recipes, to reconciling ingredients against physical garage/freezer stock, generating vendor order lists, pulling ingredients by storage location, executing brew day on an All-in-One electric system (e.g., BrewZilla 65L), and tracking active fermenters and kegs.

### Core Objectives
1. **Total Data Sovereignty & Zero Subscription Lock-In:** Permanently own all recipes (including the existing 31+ Brewfather recipes), inventory records, and brew history locally on self-hosted hardware (dedicated mini PC alongside Home Assistant and Gotabot).
2. **Inventory-First Brewing:** Close the gap between theoretical recipes and physical stock—automatically mapping recipes to on-hand ingredients, recalculating specs on substitution, and producing direct-link vendor order lists for shortages.
3. **Frictionless Mobile + Laptop Execution:** Provide an analytical desktop experience for recipe design, scheduling, and bulk inventory management, paired with a thumb-friendly, wet-hands-resilient mobile phone interface for ingredient prep, brew-day instructions & logging, and cellar tracking.
4. **End-to-End Vessel Tracking:** Maintain real-time visibility into what is scheduled, what is actively fermenting (by Fermenter ID and start date), and what is packaged/on tap (by Keg ID and kegging date).

---

## 2. Target User & Operating Context

* **Primary User:** Solo head brewer at Big Trees Brewing.
* **Brewhouse Hardware:** All-in-One electric brewing system (e.g., BrewZilla / RoboBrew 65L), multiple numbered fermenters, and a fleet of numbered kegs.
* **Storage Footprint:** Bulk grain sacks and specialty malts stored in numbered bins/shelves, hops in freezer drawers, yeast in a refrigerator, and miscellaneous brewing supplies across distinct storage locations.
* **Device Usage Patterns:**
  * **Laptop / Desktop:** Importing recipes from Brewfather/AHA, building the multi-week brew schedule, ordering ingredients from suppliers (MoreBeer, Yakima Valley Hops, etc.), and adjusting equipment profiles.
  * **Mobile Phone / Tablet:** Walking the storage area to weigh and pull ingredients ("Prep Mode"), following mash/boil/hop-addition instructions and logging brew date, OG, and fermenter assignment next to the kettle ("Brew Day Mode"), and tracking fermenter/keg transitions in the cellar.
* **Measurement Conventions:** Primary display in **US Imperial** (`lb`/`oz`, `gal`, `°F`, **Lovibond `°L`** for malt color, `SG`), with full support for lossless **Metric** (`kg`/`g`, `L`, `°C`, `EBC`) toggling and exact conversion from Brewfather's metric exports.

---

## 3. Core Product Domains & Functional Requirements

Carson is organized around **four core operational modules** plus supporting **Equipment & Settings**:

1. **Library** (Recipe Discovery & Import Archive)
2. **Recipes** (Active Brewing Lineup)
3. **Inventory** (Stock, Locations, Lovibond Color & Supplier Links)
4. **Batches** (Schedule, Conversion/Ordering, Prep/Pull, Brew Day, Fermentation & Serving)

---

### 3.1 Module 1: Recipe Library (`Library`)

The Library is the immutable/archival catalog of candidate recipes imported from external sources. It separates "recipes I found and want to keep for reference" from "recipes I have actively selected and dialed in to brew."

| ID | Requirement | Priority |
|---|---|---|
| **LIB-01** | **Brewfather Import (API & File):** Support importing recipes directly via Brewfather API credentials (bulk sync of all existing recipes) AND via uploaded Brewfather `.json`, BeerXML (`.xml`), or BeerJSON (`.json`) files. | P0 |
| **LIB-02** | **American Homebrewers Association (AHA) Deterministic Single-URL Import:** Support importing individual AHA recipes directly into the **Recipe Library** (`library_recipes` only—never directly into My Recipes) by pasting a public AHA recipe URL (`homebrewersassociation.org/homebrew-recipe/...`) or pasting/uploading saved AHA HTML/text/BeerXML for member-gated recipes. Use a **100% deterministic, section-aware parser** (no LLM calls during import) with **zero scaling on import**—preserving AHA's exact published Yield (batch size), Efficiency, OG/FG/ABV/IBU/SRM specs, and original ingredient quantities verbatim. Extract Title, Author attribution, Style, Fermentables (with inline Lovibond `°L` & type), Hops (all addition types & timings), Water (6-ion target `WaterProfile` + water salt misc additions), Yeast (primary + selectable strain alternatives when AHA lists multiple options), Additional Items (including quantity-less finings/miscs), multi-step Mash & Fermentation schedules from Brewing Notes, and clean Notes (isolating Partial Mash / Extract variants so they never mix into All-Grain fermentables). Detect member-only pages and—when AHA member username/password credentials are saved server-side in **Settings**—automatically authenticate via AHA's official MemberClicks OAuth login flow (falling back to paste-text/HTML if no credentials are configured, never bypassing paywalls), and display side-by-side **Published vs. Calculated** reconciliation warnings inside the Library Import Preview Modal before saving. | P0 |
| **LIB-03** | **Alphabetical Sorting, Search & Filtering:** Sort Library recipes case-insensitively alphabetically by name (`A–Z`). Search by title, author, BJCP style, source (`Brewfather`, `AHA`, `MoreBeer`, `BeerXML`, `BeerJSON`, `Manual`), tags, or ingredient name; display BJCP style code badges on library cards. | P0 |
| **LIB-04** | **Complete Read-Only Reference View:** Display full recipe specs cleanly without accidental edits: **BJCP Style** (style code, name, category, and recipe-vs-target range checks for OG, FG, ABV, IBU, SRM—without redundant BJCP header/guide chrome), **Fermentables** (with Lovibond `°L`), **Hops**, **Yeast**, **Misc Ingredients** (preserving display units such as `g`, `ml`, `oz`, `tsp`, `items`, `pkg` plus minute/day timing), **Mash Profile** (profile name + each step's temperature & minutes), **Fermentation Profile** (profile name + each step's temperature & days), **Water Profile** (target/source name, 6-ion ppm grid `Ca²⁺/Mg²⁺/Na⁺/Cl⁻/SO₄²⁻/HCO₃⁻`, mash pH, water pH, `SO₄:Cl` ratio), Source URL, and Notes. Existing imported recipes are automatically hydrated from stored `raw_import_payload`. | P0 |
| **LIB-05** | **Antigravity-Powered Promote to Recipes ("Select to Brew"):** Library recipes retain freeform text descriptions for malt names, hop varieties, and yeast names. When selecting a Library recipe to add to **My Recipes**, Carson invokes **Antigravity (`agy`)** to convert each ingredient into a matching item from your vendor-backed **Inventory**. For grains/fermentables, the conversion prompt, API payload, and review UI surface **Lovibond (`°L`) ratings for both the recipe grain and every suggested grain** (matched inventory item, recommended inventory substitute, inventory dropdown options, and live vendor search candidates). When missing from Inventory, the agent recommends a close substitute AND searches the priority-ranked Approved Vendors to recommend verified vendor product links addable in one click (`Qty = 0`, blank location). | P0 |
| **LIB-06** | **Deduplication & Re-Import:** Detect duplicate Brewfather IDs, AHA URLs, or MoreBeer PDF URLs during import and let the user skip, overwrite, or save as a new revision. | P1 |
| **LIB-07** | **MoreBeer All-Grain Kit PDF Import:** Support importing MoreBeer recipe kits directly into the **Recipe Library** (`library_recipes` only, `source_type = 'morebeer'`) by pasting a direct MoreBeer recipe PDF URL (e.g., `morebeer.com/cdn/shop/files/KIT*.pdf` or `cdn.shopify.com/...pdf`), a MoreBeer All-Grain kit product URL (auto-resolving its linked recipe sheet PDF), or uploading a `.pdf` file. Use a **100% deterministic, coordinate-aware PDF parser** (no LLM calls) that strictly isolates the **All-Grain Kit** column (ignoring `LME KIT`, `DME KIT`, `Mini Mash`, and `(Extract Only)` additions) and extracts **only the Dry Yeast** recommendations (filtering out liquid yeasts, with selectable dry yeast pills in the Preview Modal when multiple dry strains are listed). Also extract Hops (single- and multi-column boil/flameout/whirlpool/mash/dry-hop schedules), All-Grain Other Additions (sugars and finings/clarifiers), Page 2 **Recipe Tips** (mash temp, fermentation temp, boil duration, and mash-hop instructions), and Page 2 **Beer Stats** (`EST. Original Gravity`, `SRM`, `IBU's`, `EST. ABV %`) with side-by-side **Published vs. Calculated** reconciliation warnings before saving. | P0 |

---

### 3.2 Module 2: Recipes (`Recipes`)

**Recipes** represents the curated, editable list of beers Brad has actively selected to brew (e.g., Big Trees Brewing's house lineup and upcoming seasonal picks).

| ID | Requirement | Priority |
|---|---|---|
| **REC-01** | **Curated Alphabetical Brew List:** Maintain a clean list of selected recipes sorted case-insensitively alphabetically by name (`A–Z`) with BJCP style code badges, status tags (`Active`, `House Regular`, `Seasonal`, `Archived`), and stock readiness summaries. | P0 |
| **REC-01b** | **Unified Recipe Detail View (`/recipes/:id`):** Clicking a recipe opens a clean detail view matching the exact format and styling of the Recipe Library (Style & target ranges, Fermentables, Hops, Yeast, Misc Ingredients, Mash Profile, Fermentation Profile, Water Profile), enhanced for brew-day operations with:<br>• **Clickable Vendor Links:** Every ingredient linked to Inventory renders as a clickable external link straight to the vendor's product page.<br>• **Storage Locations:** Every ingredient displays its live Inventory storage location badge (`MapPin`) or `No location`.<br>• **Interactive Stock Quantity Toggle:** Clicking the `X/Y in stock` badge reveals each ingredient's current inventory quantity in parentheses to the right of the recipe quantity—**green** when stock covers total recipe demand (summing repeated additions) or **red** when short; clicking again hides stock quantities.<br>• **Editable Notes Section:** Always-visible **Notes** box at the end of the recipe with inline save. | P0 |
| **REC-02** | **Full Recipe Editor (`/recipes/:id/edit` & `/recipes/new`):** Allow editing name, style, target batch size, equipment profile, status, fermentables, hop schedule, yeast, mash steps, and notes, with explicit **column titles** above every input column (Fermentables, Hop Schedule, Yeast, Mash Targets) and a clean full-width metadata section (no redundant volume-scaling card inside the editor). | P0 |
| **REC-03** | **Real-Time Brewing Calculations:** Automatically calculate and update **OG**, **FG**, **ABV**, **IBU** (Tinseth default), **Color (SRM)** from ingredient **Lovibond (`°L`)**, **BU:GU Ratio**, **Pre-Boil Gravity**, and **Strike/Sparge Water & Strike Temp** (driven by Settings water equations) as ingredients or batch sizes change. | P0 |
| **REC-04** | **Equipment Scaling:** Scale a recipe to a different target batch volume or equipment efficiency directly from the Recipe Detail header bar or API. | P0 |
| **REC-05** | **Quick Stock Readiness Indicator:** Display a visual badge on each recipe card and a clickable toggle badge on the Recipe Detail page showing current inventory readiness (`X/Y in stock`). | P1 |
| **REC-06** | **Schedule as Batch:** One-click action from any Recipe to schedule a new Batch on the Brew Schedule. | P0 |
| **REC-07** | **Export:** Export any recipe back to BeerXML or BeerJSON for portability. | P2 |

---

### 3.3 Module 3: Inventory (`Inventory`)

Inventory tracks physical stock across four distinct categories: **Fermentables**, **Hops**, **Yeast**, and **Miscellaneous**.

| ID | Requirement | Priority |
|---|---|---|
| **INV-01** | **Four Ingredient Categories:** Manage inventory with dedicated views/tabs for `Fermentables`, `Hops`, `Yeast`, and `Miscellaneous`, plus an `All` unified search view. | P0 |
| **INV-01b** | **Dynamic Approved Vendor Source of Truth & Editable Display Name:** Inventory items may ONLY be sourced from vendors in the user's configurable **Approved Vendors** list (preloaded with **1. MoreBeer**, **2. Williams Brewing**, **3. Great Fermentations**; users can add, delete, and set vendor priority at any time). Technical specs (**Lovibond `°L`**, AA%, attenuation) and the **Vendor Website Link** remain locked to the vendor website (refreshable on demand). In **Edit Stock**, users can edit **Ingredient Name**, **Quantity on Hand**, freeform **Storage Location**, and **Notes**. Renaming an ingredient automatically propagates the updated name across all matching ingredients in **My Recipes** (and preserves the prior normalized name as an alias). Adding a new ingredient can be **link-only** (`quantity = 0`, blank location). | P0 |
| **INV-02** | **Mandatory Core & Supplier Fields:** Every inventory item MUST store: **Ingredient Name**, **Manufacturer / Brand** (e.g., `Briess`, `Artisan Hops`, `Fermentis`), **Quantity on Hand + Unit**, **Color in Lovibond (`°L`)** (for fermentables; optional/N/A for other categories), **Storage Location** (free text with autocomplete from managed location presets, e.g., `Grain Bin 1`, `Freezer Shelf B`, `Fridge Door`), **Preferred Vendor / Supplier Name**, **Canonical Supplier Product URL** (auto-stripped of search tracking params, clickable to open vendor page directly), **Supplier SKU**, available **Pack Sizes & Pricing** (e.g., `1 lb / 3 lb / 5 lb / 10 lb / 50 lb`), **Technical Data Sheet URL** (optional PDF link), and **Flavor / Usage Notes**. | P0 |
| **INV-03** | **Rich Category-Specific Brewing Specs (Supplier-Aligned):**<br>• **Fermentables / Malts:** Color in **Lovibond (`°L`)** (e.g., `1.8°L`), Maltster/Brand, Type (`Base`, `Crystal/Caramel`, `Roasted`, `Adjunct`, `Sugar`, `Extract`), **Milled vs. Unmilled** status, Yield/Potential (`PPG`/`%`), Diastatic Power, Max Usage %.<br>• **Hops:** Form (`Pellet`, `Whole`, `Cryo`), **Alpha Acid (`AA%`)** (both lot actual `AA%` for IBU math AND typical cultivar range, e.g., `2.0–5.5%`), **Beta Acid (`%`)**, **Alpha-Beta Ratio**, **Cohumulone (`% of AA`)**, **Total Oils (`mL/100g`)**, **Similar Hop Varieties / Substitutes** (e.g., `Liberty, German Tradition, Ultra` — powers automatic batch substitution!), Crop Year.<br>• **Yeast:** Brand/Lab (`Fermentis`), Strain Code (`US-05`), Form (`Dry`, `Liquid`, `Slurry`), Pack Weight (e.g., `11.5 g`), **Attenuation Range & Typical (`78–82%`)**, **Sedimentation / Flocculation (`Low`/`Medium`/`High`)**, **Alcohol Tolerance (`9–11% ABV`)**, **Optimum Fermentation Temp Range (`64–78°F`)**, and Rehydration/Pitching Notes.<br>• **Miscellaneous:** Type (`Water Agent`, `Fining`, `Spice`, `Flavor`, `Other`) and default use stage (`Mash`, `Boil`, `Primary`, `Secondary`, `Kegging`). | P0 |
| **INV-04** | **Brewfather Inventory Import:** Support one-time or periodic import of existing inventory from Brewfather API/JSON, mapping metric stock quantities into Carson and prompting the user to enrich items with Location and Supplier URL. | P0 |
| **INV-05** | **Paste-URL Auto-Fill (Supplier Scraper):** When adding or editing an inventory item, allow pasting a product URL (starting with **MoreBeer**, **Williams Brewing**, and **Great Fermentations**) and clicking **"Fetch Specs"** to automatically populate Name, Brand, Lovibond `°L`, Hop Statistics & Similar Varieties, Yeast Attenuation/Temp/Alcohol Tolerance/Sedimentation, SKU, Pack Sizes/Pricing, and Data Sheet links. | P0 |
| **INV-06** | **Location-Grouped View & Quick Adjust:** Allow grouping or filtering inventory by **Location** for fast physical stocktakes on a mobile phone, with quick `+/-` or direct-entry quantity adjustments. | P0 |
| **INV-07** | **Inventory Ledger (Audit Trail):** Record every stock change (initial stock, manual adjustment, order receipt, batch prep deduction, reversal) with timestamp, delta, and linked Batch ID so stock discrepancies are always traceable. | P0 |
| **INV-08** | **Reserved vs. Available Stock:** Track `On Hand`, `Reserved` (allocated to upcoming scheduled batches not yet pulled), and `Available` (`On Hand - Reserved`) so scheduling multiple consecutive batches accurately surfaces total reorder quantities. | P1 |
| **INV-09** | **Low-Stock & Expiration Alerts:** Optional reorder threshold and best-before date per item with visual warnings on the Dashboard and Inventory screen. | P2 |
| **INV-10** | **Printable 1.5" × 1.5" Ingredient QR Labels:** Every inventory item provides an offline QR code generator encoding the ingredient's webpage (Carson `/inventory/:id` page or vendor product URL) with true-to-scale **1.5 in × 1.5 in** print output (standard paper cut-out OR thermal 1.5"×1.5" label printer mode) plus 300-DPI PNG / SVG export. | P0 |

---

### 3.4 Module 4: Batches (`Batches`)

The **Batches** module manages the complete lifecycle of every brew across **five distinct workflow stages**:

```
[1. Scheduled] ──▶ [2. Prepped (Pulled)] ──▶ [3. Brew Day] ──▶ [4. Fermenting] ──▶ [5. Serving] ──▶ [Completed / Kicked]
```

#### Stage 1: Multi-Batch Brew Schedule & Inventory Impact Planning
| ID | Requirement | Priority |
|---|---|---|
| **BAT-01** | **Multi-Batch Schedule Builder (Recipe + Brew Date):** Allow planning **several batches at a time** in an interactive Brew Schedule workspace. For each planned batch, pick a recipe from **My Recipes** (A–Z sorted; the same recipe may be added multiple times) and select a target **Brew Date** (`YYYY-MM-DD`). **Explicit Non-Goal / Scope Boundary:** Brew dates exist strictly for internal planning inside Carson—**no calendar reminders, notifications, ICS/iCal feeds, or external calendar integrations** (Google Calendar, Apple Calendar, etc.) are required or built for brew schedule dates. | P0 |
| **BAT-01b** | **Live Aggregated Ingredient Rollup & Inventory Impact (Red Shortages):** As each beer is added to, removed from, or reordered in the Brew Schedule, dynamically generate a combined ingredient list showing the **total amount needed across all recipes currently in the schedule** (with an expandable per-batch contribution breakdown). For each ingredient, display live **Inventory Impact**: **Current On-Hand Stock**, **Total Scheduled Need**, and **Projected Net Remaining (`On-Hand − Total Needed`)**. Any ingredient with a shortage (`Total Needed > On-Hand`, negative remaining balance, or unstocked/unmatched) MUST be prominently highlighted in **red** (red shortage amount/badge, red negative remaining delta, and red row emphasis), with order-aware sequential balance indicating which batch in the queue exhausts stock. Include a dedicated **Refresh** button in the Aggregated Ingredients & Inventory Impact header to immediately re-query live inventory and recalculate shortages (preserving unsaved draft edits if present). | P0 |
| **BAT-01c** | **Remove & Reorder Scheduled Batches:** Provide one-click **Remove** controls on every scheduled recipe and allow **reordering** the brew sequence via both drag-and-drop handles and explicit **Move Up / Move Down** buttons (touch-friendly on mobile/tablet). Reordering immediately updates the displayed sequence and sequential inventory impact, and persists on save. | P0 |
| **BAT-01d** | **Explicit Save & Cancel Draft Editing:** Stage all Brew Schedule edits (adding recipes, changing dates, removing recipes, reordering) in an explicit draft session with an **Unsaved Changes** banner and dedicated **`Save Schedule`** and **`Cancel`** buttons. **Save Schedule** atomically commits all staged changes to the database; **Cancel** discards all unsaved edits and restores the last saved schedule without modifying persisted data. Navigating away with unsaved edits prompts confirmation. | P0 |
| **BAT-01e** | **Supplier-Grouped Order List from Saved Schedule:** Once the Brew Schedule is saved/set (prompting to save first if edits are unsaved), provide a **"Generate Order List"** action that aggregates all net shortages across the current Brew Schedule and produces a dedicated **Order List grouped by Supplier / Vendor** (ordered by Approved Vendor priority, with an `Unassigned Supplier` section if any ingredient lacks a vendor link). Each ingredient in a supplier's order list is **directly clickable**, opening that ingredient's canonical **Supplier Product Page** in a new tab (falling back to a supplier search link if no product URL is saved yet). | P0 |
| **BAT-01f** | **Automatic Past Brews List (Prior-Date Cutoff, Delete & Reschedule):** Any scheduled beer whose **Brew Date is prior to the current local date (`scheduled_brew_date < today`)** is automatically moved out of the **Current Brew Schedule** into a separate **Past Brews** list and excluded from the Current Brew Schedule's aggregated ingredient totals, inventory impact, and new order generation. Within **Past Brews**, the brewer can: (1) **Delete** any entry permanently (with confirmation), or (2) **Change the Brew Date**—setting a date on or after today (`>= today`) automatically moves the beer out of **Past Brews** and back into the **Current Brew Schedule** (immediately recalculating ingredient totals and inventory impact). | P0 |
| **BAT-02** | **Batch Numbering & Snapshot:** Automatically assign a sequential Batch Number (e.g., `BTB-042`) and snapshot the selected Recipe into a batch-specific **Brewing Recipe** when scheduled batches are saved so later edits to the master Recipe never corrupt historical batches. | P0 |

#### Stage 2: Prepare Ingredients ("Prep / Pull Sheet")
| ID | Requirement | Priority |
|---|---|---|
| **BAT-07** | **Location-Sorted Pull Sheet:** Present a clean mobile-optimized checklist of all ingredients required for the batch, grouped/sorted by **Storage Location** (e.g., Grain Bins → Hop Freezer → Yeast Fridge → Dry Goods). Each row shows **Ingredient Name**, **Required Amount** (with Lovibond `°L` or `AA%` badge for visual verification), and **Location**. | P0 |
| **BAT-08** | **Interactive Weigh & Pull Checkoff:** Let the brewer check off each ingredient as it is weighed and optionally override the actual pulled amount (e.g., pulled `1.52 oz` instead of `1.50 oz`). | P0 |
| **BAT-09** | **Atomic Inventory Deduction:** Once ingredients are checked off, provide a prominent **"Deduct Pulled Ingredients from Inventory"** action that atomically decrements each linked inventory item in a single transaction, marks the batch as `Prepped`, and prevents accidental double-deduction. Support a controlled **"Undo / Re-open Prep"** action that cleanly reverses ledger entries if needed. | P0 |

#### Stage 3: Brew Day Instructions & Brew Log
> **Scope Boundary (No Built-In Timers for Now):** Stage 3 is intentionally designed as a clean, scannable **brew-day instruction sheet and brew-log form**—the brewer runs brew day using an external kitchen timer. Built-in countdown timers, audio chimes, push/phone alarms, and Screen Wake Lock orchestration are **not** built in Phase 2 (deferred to a future phase if ever desired).

| ID | Requirement | Priority |
|---|---|---|
| **BAT-10** | **Calculated Water & Mash Plan:** Display clear, calculated brew-day numbers derived from the batch grain bill and Equipment Profile: **Strike Water Volume**, **Strike Water Temperature**, **Target Mash Temperature(s)** & duration, **Mash-Out Temperature** & duration, and **Sparge Water Volume & Temperature** (or full-volume No-Sparge/BIAB mode). | P0 |
| **BAT-11** | **Ordered Boil, Hop & Misc Instructions:** Display the boil duration, target **Pre-Boil Volume & Gravity**, and chronological additions (First Wort, Boil `60m`/`15m`/`1m`, Flameout, Hopstand/Whirlpool with target temp) with lightweight tap-to-checkoff step boxes for visual reference alongside an external kitchen timer. | P0 |
| **BAT-12** | **Brew Day Log (Brew Date, Actual OG & Fermenter Assignment):** Provide a prominent, thumb-friendly **Log Brew Day** form directly on the Stage 3 screen to record: (1) **Actual Brew Date** (`YYYY-MM-DD`, defaulting to today and tracked separately from the planned `scheduled_brew_date`), (2) **Actual Original Gravity (`OG`)** alongside the recipe's Target OG, and (3) **Fermenter Assignment** (selected from the managed Fermenter Registry such as `FV-1`, `FV-2`, clearly indicating `Available` vs `In Use`). Submitting this log atomically marks the chosen fermenter `In Use`, sets `fermentation_started_at` to the logged brew date (unless overridden), and transitions the batch into `Fermenting`. | P0 |
| **BAT-13** | **Pitch & Fermentation Target Handoff:** Display target chill/pitch temperature, yeast to pitch, and target **Fermentation Temperature** schedule directly at the end of the Brew Day instructions above the Brew Day Log form. | P0 |
| **BAT-14** | **Optional Additional Brew Day Actuals & Notes:** Provide lightweight optional fields alongside the primary Brew Date / OG / Fermenter inputs for actual Pre-Boil Gravity, Volume into Fermenter, Mash Temp/pH, and freeform brew-day notes—all editable after saving. | P1 |

#### Stage 4: Fermentation Tracking
| ID | Requirement | Priority |
|---|---|---|
| **BAT-15** | **Active Fermentation & Fermenter Management:** Display batches transitioned into `Fermenting` from Stage 3 (carrying forward the logged **Brew Date**, **Actual OG**, and assigned **Fermenter ID**), and allow starting fermentation directly from Stage 4 or updating the **Fermenter ID** / **Fermentation Start Date** if needed (showing which fermenters are currently free or occupied). | P0 |
| **BAT-16** | **Fermentation Schedule & Temperature Targets:** Display active fermentation days elapsed (`Day 6 of 14`), current target temperature step (e.g., Primary `68°F` → Diacetyl Rest `72°F` → Cold Crash `36°F`), and upcoming dry-hop/addition dates. | P0 |
| **BAT-17** | **Gravity & Temperature Log:** Allow logging manual gravity (`SG` or `°P`) and temperature readings with auto-calculated current ABV and apparent attenuation %, plus a clean time-series chart. | P1 |
| **BAT-18** | **Telemetry Webhook Ready (Future-Proofing):** Expose a simple batch telemetry endpoint so future Tilt / RAPT Pill / iSpindel / Home Assistant integrations can stream live gravity & temperature directly into the active fermenter. | P2 |

#### Stage 5: Serving / Packaging Tracking
| ID | Requirement | Priority |
|---|---|---|
| **BAT-19** | **Package to Keg:** Transition a fermenting batch into `Serving` (automatically releasing the assigned **Fermenter ID**) by recording the **Keg ID** (selected from a managed list of kegs such as `KEG-01`..`KEG-08`), **Date Kegged**, **Final Gravity (FG)** (auto-computing final ABV & attenuation), carbonation target (`vol CO₂` / `PSI`), and optional tap/kegerator assignment. | P0 |
| **BAT-20** | **Active Taplist / Cellar View:** Provide a clean summary card on the Dashboard showing every occupied Fermenter (beer name, days fermenting, target temp) and every occupied Keg (beer name, style, ABV, Keg ID, date kegged, days on tap). | P0 |
| **BAT-21** | **Mark Keg Kicked / Complete Batch:** One-tap action to record `Kicked Date`, release the **Keg ID** back to available status, and archive the batch into brew history. | P0 |

---

### 3.5 Supporting Module: Equipment, Vessels & Settings

| ID | Requirement | Priority |
|---|---|---|
| **EQP-01** | **Equipment Profiles:** Manage brewhouse profiles (single pre-seeded default for **BrewZilla / RoboBrew 65L (10 gal)**: boil-off rate, trub/chiller loss, mash tun deadspace, grain absorption rate, water-to-grist ratio, brewhouse efficiency, mash efficiency). | P0 |
| **EQP-02** | **Vessel Registry (Fermenters & Kegs):** Manage named/ID'd Fermenters (e.g., `FV-1`, `FV-2`, capacity, type) and Kegs (e.g., `KEG-01`..`KEG-08`, capacity e.g. `5 gal Corny`) with live availability status (`Available`, `In Use`, `Cleaning/Maintenance`). | P0 |
| **EQP-03** | **Preferred Vendors:** Manage a configurable, priority-ranked **Approved Vendor List** (add, delete, and reorder priority `#1..#N`). Preloaded with **1. MoreBeer** (`https://morebeer.com`), **2. Williams Brewing** (`https://www.williamsbrewing.com`), and **3. Great Fermentations** (`https://www.greatfermentations.com/`). This dynamic list governs Inventory URL validation, live vendor search, and Antigravity recipe conversion. Storage locations are entered as flexible freeform strings per inventory item. | P0 |
| **EQP-04** | **Display Unit Preferences:** Global toggle between US Imperial (`lb/oz` with exact 16 oz → 1 lb rollover, `gal`, `°F`, `°L`) and Metric (`kg/g`, `L`, `°C`, `EBC`), with per-category overrides (e.g., weigh hops in grams while weighing grain in pounds). | P0 |
| **EQP-05** | **Configurable Water Calculation Equations:** Display the 7 live brewing water equations (Post-Boil, Pre-Boil, Grain Absorption, Total Water, Strike Water, Sparge Water, and Palmer Strike Temp) in **Settings** with unit-aware editable inputs (Trub/Chiller Loss, Boil-Off Rate, Grain Absorption, Water-to-Grist, Mash Tun Deadspace, Room Grain Temp, Default Sparge Temp, Palmer Strike Constant, No-Sparge toggle) and a **Reset Defaults** action. Saved adjustments immediately govern recipe water calculations across the web app and MCP server. | P0 |

---

### 3.6 Supporting Module: Ask Carson (Antigravity Brewing Advisor Chat)

**Ask Carson** gives the brewer an in-app conversational assistant powered by local **Antigravity (`agy`)** with real-time, read-only visibility into the brewery's **My Recipes**, **Inventory**, and **Recipe Library** (plus active batches, equipment profile, approved vendors, and unit preferences).

| ID | Requirement | Priority |
|---|---|---|
| **ASK-01** | **Navigation Placement Under Settings:** Add an **"Ask Carson"** navigation menu entry directly below **Settings** in the Desktop/Tablet left sidebar (`SECONDARY_NAV`, routing to `/ask-carson`) and an accessible **"Ask Carson"** icon button in the Mobile top header alongside Equipment & Settings. | P0 |
| **ASK-02** | **Interactive Streaming Chat Window & Persisted Sessions:** Provide a responsive chat workspace supporting multi-turn conversations, live streamed responses from Antigravity (`agy`), explicit request cancellation ("Stop"), New Chat creation, conversation history switching, and deletion—persisted locally in Carson's SQLite database (`chat_sessions` & `chat_messages`). | P0 |
| **ASK-03** | **Live Brewery Data Context (Recipes, Inventory & Recipe Library):** On every turn, supply Antigravity with a fresh, read-only snapshot of Carson's live brewery state so it can answer grounded questions accurately without stale data: (1) all **My Recipes** with full ingredient bills, targets (OG/FG/ABV/IBU/SRM), mash/ferm targets, and notes; (2) all **Inventory** items with exact on-hand quantities in the brewer's preferred units, Lovibond (`°L`), AA%, yeast lab/code/attenuation/ferm temp, flavor notes, storage locations, and suppliers; (3) **Recipe Library** entries (Brewfather & AHA) with style, specs, and ingredient lists; and (4) active/scheduled **Batches**, **Equipment Profile** (BrewZilla 65L), **Vessels**, and priority-ranked **Approved Vendors**. | P0 |
| **ASK-04** | **Ingredient Substitution & Recipe Advisory Workflows:** Support practical brewer questions such as recommending alternate grains (respecting Lovibond `°L` and diastatic/flavor balance), hop swaps (accounting for AA% & oil/aroma profile), yeast alternatives, inventory-first brew recommendations ("What can I brew right now?"), and recipe comparisons across My Recipes and the Recipe Library. Include an optional **Focus Recipe** selector (pin any recipe from My Recipes or Recipe Library, or query across All Brewery Data) and one-tap starter prompt chips. | P0 |
| **ASK-05** | **Read-Only Safety & Graceful Degradation:** Ask Carson operates strictly in read-only advisory mode—it never mutates Carson's SQLite database, inventory, or files during chat, and never requires destructive CLI permissions. Show live connection & context count badges (`X Recipes · Y Inventory · Z Library`) and clear, actionable error states if `agy` is unavailable or times out. | P0 |

---

## 4. User Interface & Menu Structure

Carson is designed as a **Responsive Progressive Web App (PWA)** with a single codebase that adapts cleanly across **Laptop/Desktop (`≥ 1024px`)**, **Tablet (`768px–1023px`)**, and **Mobile Phone (`< 768px`)**.

### 4.1 Navigation Architecture

#### Desktop / Laptop Navigation (`≥ 1024px`)
* **Persistent Left Sidebar (240px, collapsible to 64px icon rail):**
  1. **Dashboard** (`/`) — Active Cellar (Fermenters & Kegs), Upcoming Scheduled Batches, Pending Order Items, Low-Stock Warnings.
  2. **Batches** (`/batches`)
     * Sub-views (top tabs): `Brew Schedule` (Current Schedule + Past Brews) | `Order List` (By Supplier) | `Active Pipeline` | `Completed`
  3. **Recipes** (`/recipes`) — Active Big Trees Brewing lineup ready to brew.
  4. **Inventory** (`/inventory`)
     * Sub-views (top tabs): `Fermentables` | `Hops` | `Yeast` | `Misc` | `By Location` | `Ledger`
  5. **Library** (`/library`) — Imported Brewfather, AHA & MoreBeer reference catalog + `Import Recipe` action.
  6. *Divider*
  7. **Equipment & Vessels** (`/equipment`) — Brewhouse Profiles, Fermenters, Kegs, Locations, Vendors.
  8. **Settings** (`/settings`) — Units (US/Metric/Hybrid), Brewfather API Sync, Backup/Export.
  9. **Ask Carson** (`/ask-carson`) — Antigravity-powered brewing advisor chat with live visibility into My Recipes, Inventory, and Recipe Library.

#### Mobile Phone Navigation (`< 768px`)
* **Fixed Top App Bar (56px):** Carson branding on the left and quick icon buttons on the right for **Equipment & Vessels** (`/equipment`), **Settings** (`/settings`), and **Ask Carson** (`/ask-carson`).
* **Fixed Bottom Tab Bar (64px, safe-area aware, 5 thumb-zone items):**
  1. **Home** (`/`) — Cellar snapshot (Fermenters + Kegs) & "Resume Active Brew Day" banner.
  2. **Batches** (`/batches`) — Active Brew Day / Prep / Fermenting / Scheduled cards.
  3. **Recipes** (`/recipes`) — Selected brew list.
  4. **Inventory** (`/inventory`) — Quick search, category pills, Location view & fast stock adjustment.
  5. **Library** (`/library`) — Browse & import from Brewfather / AHA / MoreBeer PDF.

### 4.2 Sitemap & Screen Hierarchy

```text
/                                  Dashboard (Active Fermenters, Active Kegs, Next Brews, Order Summary)
├── /library                       Library Catalog (A–Z Sorted, Search, Source Filter, Detail Modal, Antigravity Convert)
├── /recipes                       My Selected Recipes (A–Z Sorted, BJCP Badges, Stock Readiness Badges)
│   ├── /recipes/new               Create Custom Recipe (Column-Titled Editor)
│   ├── /recipes/:id               Recipe Detail (Library-Style View + Vendor Links, Locations, Stock Toggle, Scale, Editable Notes)
│   └── /recipes/:id/edit          Recipe Editor (Column-Titled Fermentables, Hop Schedule, Yeast, Mash Targets)
├── /inventory                     Inventory Manager (Tabs: Fermentables | Hops | Yeast | Misc, Vendor Search/URL Add, Edit Stock + Name Rename)
│   └── /inventory/:id             Ingredient Detail (Locked Specs & Vendor Link, Editable Name/Stock/Location, 1.5" QR Print, Ledger)
├── /batches                       Batches Hub (Brew Schedule + Past Brews, Supplier Order List, Active Pipeline, Completed)
│   ├── /batches/schedule          Multi-Batch Brew Schedule (Draft Save/Cancel, Reorder, Live Inventory Impact, Past Brews)
│   ├── /batches/orders            Supplier-Grouped Order List (Clickable Ingredient -> Supplier Product Page, Receive to Stock)
│   └── /batches/:id               Batch Workspace (Sticky Stage Stepper):
│       ├── ?tab=recipe            1. Brewing Recipe Snapshot
│       ├── ?tab=prep              2. Ingredient Prep / Pull Sheet (By Location + Deduct Stock)
│       ├── ?tab=brewday           3. Brew Day Instructions & Log (Water, Mash, Boil/Hops, Brew Date, OG & Fermenter)
│       ├── ?tab=fermentation      4. Fermentation Tracker (Fermenter ID, Start Date, Temps, Readings)
│       └── ?tab=serving           5. Serving & Kegging (Keg ID, Kegged Date, FG/ABV, Mark Kicked)
├── /equipment                     Equipment Profiles (BrewZilla 65L), Fermenter Registry, Keg Registry & Approved Vendors
├── /settings                      Units (US/Metric/Hybrid), Water Calculation Equations, Brewfather Credentials, SQLite Backup/Export
└── /ask-carson                    Ask Carson — Antigravity Brewing Advisor Chat (Live Recipes, Inventory & Library Context)
```

### 4.3 Mobile & Laptop Ergonomic Layouts (Key Screens)

#### Desktop: Multi-Batch Brew Schedule & Inventory Impact (`/batches/schedule`)
```text
+------------------+--------------------------------------------------------------------------+
|  CARSON          |  BREW SCHEDULE   [*Current Schedule (3)*] [Past Brews (2)] [Order List] |
|  Big Trees Brew  |  [Unsaved changes]                    [ Cancel ]   [ Save Schedule ]   |
|------------------|--------------------------------------------------------------------------+
|  Dashboard       |  + Add Beer: [ Select from My Recipes v ] [ Date: 2026-12-27 ] [ + Add ] |
|  > Batches       |                                                                          |
|  Recipes         |  PLANNED BREWS (Ordered)           | AGGREGATED INGREDIENTS & IMPACT     |
|  Inventory       |  +-------------------------------+ | Ingredient     Need  Stock  Delta   |
|  Library         |  | :: 1. West Coast IPA          | | Pale 2-Row     32 lb 25 lb -7 lb *  | <-- RED
|  --------------  |  |    Date: [2026-12-27] [^][v]x | | Crystal 40L     2 lb  4 lb +2 lb    |
|  Equipment       |  | :: 2. Sunset Red Ale          | | Citra Hops      6 oz  2 oz -4 oz *  | <-- RED
|  Settings        |  |    Date: [2027-01-03] [^][v]x | | SafAle US-05    3 pk  4 pk +1 pk    |
|                  |  | :: 3. Big Trees Porter        | |                                     |
|                  |  |    Date: [2027-01-10] [^][v]x | | * 2 Shortages highlighted in RED    |
|                  |  +-------------------------------+ | [ Generate Supplier Order List -> ] |
|                  |                                    |                                     |
|                  |  (Beers dated < today auto-move to [Past Brews]: Change Date or Delete)  |
+------------------+--------------------------------------------------------------------------+
```

#### Desktop: Batch Workspace (`/batches/:id`)
```text
+------------------+------------------------------------------------------------------+
|  CARSON          |  BTB-042: Sunset Red Ale   [Status: PREPPED]   [Edit Schedule]   |
|  Big Trees Brew  |  (1) Recipe   (2) Prep   [3] Brew Day   (4) Ferm   (5) Keg       |
|------------------|------------------------------------------------------------------+
|  Dashboard       |  +-----------------------------+  +----------------------------+ |
|  > Batches       |  | WATER & MASH INSTRUCTIONS   |  | BOIL & HOP SCHEDULE (60m)  | |
|  Recipes         |  | Strike Water: 5.25 gal      |  | [x] 60m Northern Brewer    | |
|  Inventory       |  | Strike Temp:  164.5 °F      |  |     1.50 oz (8.0% AA)      | |
|  Library         |  | Mash Target:  153.0 °F (60m)|  | [ ] 1m  Willamette         | |
|  --------------  |  | Mash Out:     168.0 °F (10m)|  |     2.00 oz (5.5% AA)      | |
|  Equipment       |  | Sparge Water: 3.10 gal 170°F|  | [ ] Pitch: 68°F SafAle US  | |
|  Settings        |  +-----------------------------+  +----------------------------+ |
|                  |  +-------------------------------------------------------------+ |
|                  |  | LOG BREW DAY & SEND TO FERMENTER                            | |
|                  |  | Brew Date: [ 2026-12-27 ]   Actual OG: [ 1.068 ] (Tgt 1.065)| |
|                  |  | Fermenter: [ FV-1 (Available) v ]   Notes: [ ...          ] | |
|                  |  |                      [ Save Brew Log & Start Fermentation ] | |
|                  |  +-------------------------------------------------------------+ |
+------------------+------------------------------------------------------------------+
```

#### Mobile Phone: Prep / Pull Sheet (`/batches/:id?tab=prep`)
```text
+--------------------------------------+
| <- BTB-042: Sunset Red Ale     [?]   |
| [Recipe][Orders][*Prep*][Brew][Ferm] |
+--------------------------------------+
| Progress: 5 / 9 pulled               |
| [================------------]       |
|                                      |
| GRAIN BIN #1                         |
| [x] Pale Malt, 2-Row (2.0 °L)        |
|     10 lb 0 oz                       |
|                                      |
| GRAIN BIN #4                         |
| [ ] Caramel Malt 120L (120.0 °L)     |
|     1 lb 0 oz                        |
| [ ] Special B (140.0 °L)             |
|     2.0 oz                           |
|                                      |
| CHEST FREEZER - HOP DRAWER           |
| [ ] Northern Brewer (8.0% AA)        |
|     1.50 oz                          |
| [ ] Willamette (5.5% AA)             |
|     2.00 oz                          |
|                                      |
| +----------------------------------+ |
| | DEDUCT PULLED FROM INVENTORY (5) | |
| +----------------------------------+ |
+--------------------------------------+
| Home | *Batches* | Rec | Inv | Lib   |
+--------------------------------------+
```

### 4.4 Mobile UX Non-Negotiables
* **48px Minimum Touch Targets:** All checkboxes, stepper tabs, form inputs, action buttons, and quantity steppers sized for wet/sticky hands during brew day.
* **Tab-Switch & Reload Safe:** Because Stage 3 is an instruction checklist and brew-log form (paired with an external kitchen timer), switching phone apps, locking the screen, or reloading the page never disrupts brew day.
* **Dark Beer Visual Theme & Clear Card Separation:** Warm, authentic dark-beer color scheme pairing a lighter, glare-free **Warm Nut Brown Ale** main workspace canvas (`#6E462B`) with deeper **Dark Lager / Munich Dunkel** (`#331D10`) boxes, sidebar, navigation, and modals, **Roasted Stout** (`#22130A`) recessed wells/inputs, and **creamy stout-head foam** (`#FCF4E8`) typography — ensuring cards and panels stand out unmistakably against the main window background without feeling bright or harsh.
* **PWA Installable:** Manifest + icons so Carson launches full-screen from iOS/Android home screens without browser chrome.

---

## 5. Non-Functional Requirements

| Category | Requirement |
|---|---|
| **Deployment & Hosting** | Self-hosted single-node deployment on the user's local mini PC (Linux/macOS via Docker Compose or systemd). Accessible across the LAN (laptop + phone via local URL/mDNS or Tailscale). |
| **Performance** | Page transitions `< 150ms`; brewing math recalculation `< 50ms` client-side; instant full-text search across hundreds of recipes and inventory items. |
| **Data Integrity** | All inventory deductions, order receipts, and fermenter/keg handoffs execute inside ACID SQLite transactions with foreign-key enforcement and audit logging. |
| **Backup & Portability** | Single-file SQLite database (WAL mode) with automated daily backup script and one-click JSON/BeerXML export from Settings. |
| **Reliability on Brew Day** | Frozen brew-day instructions load from SQLite and step checkoffs persist locally in the browser; switching tabs, locking the phone, or refreshing never loses instructions or logged brew-day entries. |
| **Security** | Designed for trusted LAN/Tailscale access with optional lightweight single-user PIN/password session auth; Brewfather API keys encrypted or stored strictly server-side (never exposed to browser JS). |

---

## 6. Phased Delivery Roadmap

### Phase 1 — Core Foundation & Data Migration (MVP — Delivered)
* FastAPI + SQLite + React/Tailwind responsive PWA deployed on port `8085` via `launchd` behind Caddy HTTPS (`https://carson.treehouse.gotabot.ai/`).
* Equipment Profile (BrewZilla 65L 10 gal default), Fermenter Registry, Keg Registry, Dynamic Approved Vendors, Unit Preferences (US/Metric/Hybrid), and configurable **Water Calculation Equations** in Settings.
* **Inventory** vendor-sourced management (editable Name with recipe propagation, locked Lovibond `°L` & Vendor URL, freeform Location, Specs, Ledger, printable 1.5"×1.5" QR labels) + Brewfather Inventory import.
* **Library** (A–Z sorted, full BJCP Style / Mash / Fermentation / Misc / Water profiles + backfill) + Brewfather API/JSON/BeerXML/BeerJSON & **AHA** importers + **Antigravity (`agy`)** conversion with Lovibond ratings for recipe & suggested grains.
* **My Recipes** (A–Z sorted, unified Library-style detail view with clickable vendor links, locations, clickable stock quantity toggle, inline editable Notes, and column-titled Recipe Editor) + real-time brewing math engine.
* **Carson MCP Server (`carson`)** with read-only-default workflow tools covering Inventory (`search_inventory`, `get_inventory_item`), Recipes (`list_my_recipes`, `search_recipe_library`, `get_recipe_details`, `check_recipe_inventory_conversion`), Brew Schedule (`get_brew_schedule` with aggregated ingredient impacts & shortages), Kegs & Fermenters (`get_vessels_status` with active batches, tap slots, and fermentation readings), Brewery Overview (`brewery_overview`), and Approved Vendors (write tools gated behind `--allow-writes`), registered for Gotabot/Antigravity.

### Phase 2 — Full Batch Operations & Brew Day Execution
* **Multi-Batch Brew Schedule** (plan multiple batches from My Recipes with internal Carson brew dates and zero external calendar integration; reorder & remove batches; explicit **Save / Cancel** draft editing; live aggregated ingredient totals & **red-highlighted inventory shortages**; automatic **Past Brews** list for dates `< today` with Delete & Change Brew Date to move back into Current Schedule) & Batch numbering/snapshotting.
* **Supplier-Grouped Order List** generated from the saved Brew Schedule (each ingredient directly clickable to open the supplier's product page) and "Receive to Inventory" workflow.
* **Prep / Pull Sheet** grouped by storage location with atomic inventory deduction & undo.
* **Brew Day Instructions & Brew Log** (calculated strike/sparge water, mash/mash-out temps, ordered boil/hop/misc instructions with step checkoffs, plus Brew Date, Actual OG, Fermenter assignment, and optional notes/actuals; no built-in timers).
* **Fermentation** (linked Fermenter ID, brew/start date, temp profile, readings) & **Serving** (Keg ID, kegged date, FG/ABV, mark kicked) + Active Cellar Dashboard.
* **Ask Carson (`/ask-carson`)** — Menu item directly below Settings opening an Antigravity (`agy`)-backed streaming chat window with live, read-only visibility into My Recipes, Inventory, and Recipe Library for ingredient substitutions, scaling advice, and recipe Q&A.

### Phase 3 — Automation & Ecosystem Integration
* Home Assistant / Tilt / RAPT Pill / iSpindel webhook ingestion for live fermentation gravity & temperature graphs.
* Optional MCP Server or API hooks so **Gotabot** can answer questions like *"What's on tap?"*, *"What do I need to order for next weekend's brew?"*, or *"Send me a Signal reminder when dry hop day arrives."*
* Water chemistry salt calculator & yeast starter calculator.
* Optional server-backed brew-day timers & critical push alerts (Home Assistant / Web Push) or dedicated mobile companion app if automated phone alarms are desired later.

---

## 7. Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| **AHA Website Structure Changes / Paywall** | Direct URL fetching of `homebrewersassociation.org` could break if AHA changes HTML markup or gates recipes behind member login. | Implement a deterministic, section-aware AHA DOM parser with: (1) explicit paywall detection + paste-text / uploaded `.html` / BeerXML fallback (never bypassing paywalls), (2) automatic Published-vs-Calculated spec reconciliation warnings (`OG`, `FG`, `ABV`, `IBU`, `SRM`) to flag markup drift immediately, and (3) mandatory interactive Library Import Preview Modal before saving to `library_recipes`. |
| **Ingredient Name Mismatches (Recipe vs. Inventory)** | Recipes call for `"Pale Malt, 2-Row"` while inventory has `"Rahr 2-Row"` or `"Maris Otter"`. | Normalize names + maintain a reusable `ingredient_aliases` mapping table that learns from the brewer's previous substitutions, plus fallback matching by category & Lovibond proximity. |
| **Double-Deduction of Inventory During Prep** | Tapping "Deduct Inventory" twice could corrupt stock balances. | Enforce idempotent `inventory_deducted_at` state + unique constraint per `(batch_ingredient_id, transaction_type='batch_pull')` in the ledger, with an explicit audited Undo/Re-pull action. |
| **Unit Drift (Metric API vs. Imperial Brewer)** | Rounding errors when converting Brewfather `kg`/`L`/`°C` to `lb`/`oz`/`gal`/`°F`. | Store all quantities in canonical base units (`grams`, `milliliters`, `°C`, `°L`, `SG`) using high-precision floats/decimals and format cleanly only at the UI boundary. |
