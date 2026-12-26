from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

IngredientCategory = Literal["fermentable", "hop", "yeast", "misc"]
UnitKind = Literal["mass_g", "volume_ml", "count"]
VesselType = Literal["fermenter", "keg"]
VesselStatus = Literal["available", "in_use", "cleaning", "retired"]
PlatformType = Literal["shopify", "odoo", "custom"]
RecipeSourceType = Literal["brewfather", "aha", "morebeer", "beerxml", "beerjson", "manual"]
RecipeStatus = Literal["active", "house_regular", "seasonal", "archived"]
MilledState = Literal["unmilled", "milled", "na"]


# ---------------------------------------------------------------------------
# Equipment, Vessels, Locations & Vendors
# ---------------------------------------------------------------------------

class EquipmentProfileIn(BaseModel):
    name: str = Field(min_length=1)
    batch_size_ml: float = Field(gt=0)
    boil_time_min: int = Field(default=60, ge=0)
    boil_off_rate_ml_hr: float = Field(default=3785.41, ge=0)
    trub_chiller_loss_ml: float = Field(default=1892.71, ge=0)
    mash_tun_deadspace_ml: float = Field(default=3500.0, ge=0)
    grain_absorption_ml_g: float = Field(default=1.0, ge=0)
    water_to_grist_ml_g: float = Field(default=3.13, gt=0)
    no_sparge: bool = False
    mash_efficiency_pct: float = Field(default=85.0, gt=0, le=100)
    brewhouse_efficiency_pct: float = Field(default=77.0, gt=0, le=100)
    default_mash_out_temp_c: float = 75.56
    default_sparge_temp_c: float = 76.67
    is_default: bool = False
    notes: str = ""


class EquipmentProfileOut(EquipmentProfileIn):
    id: str
    created_at: str
    updated_at: str


class VesselIn(BaseModel):
    vessel_code: str = Field(min_length=1)
    name: str = ""
    vessel_type: VesselType
    capacity_ml: float = Field(gt=0)
    status: VesselStatus = "available"
    tap_slot: str | None = None
    notes: str = ""


class VesselOut(VesselIn):
    id: str
    created_at: str
    updated_at: str


class StorageLocationIn(BaseModel):
    name: str = Field(min_length=1)
    sort_order: int = 0
    zone: str = ""
    notes: str = ""


class StorageLocationOut(StorageLocationIn):
    id: str


class VendorIn(BaseModel):
    name: str = Field(min_length=1)
    priority_rank: int = Field(default=99, ge=1)
    website_url: str = ""
    search_url_template: str = ""
    platform_type: PlatformType = "custom"
    notes: str = ""


class VendorOut(VendorIn):
    id: str


# ---------------------------------------------------------------------------
# Inventory & Supplier Auto-Fill
# ---------------------------------------------------------------------------

class ProductVariant(BaseModel):
    title: str
    sku: str = ""
    price_usd: float | None = None
    quantity_canonical: float | None = None
    milled: bool | None = None


class InventoryItemIn(BaseModel):
    name: str = Field(min_length=1)
    category: IngredientCategory
    quantity: float = Field(default=0.0, ge=0)
    unit_kind: UnitKind = "mass_g"
    preferred_display_unit: str | None = None
    reorder_threshold: float | None = None

    manufacturer_brand: str = ""
    color_lovibond: float | None = None
    location_id: str | None = None
    location_text: str = ""
    vendor_id: str | None = None
    supplier_name: str = ""
    supplier_url: str = ""
    supplier_sku: str = ""
    unit_price_usd: float | None = None
    pack_variants: list[ProductVariant] = Field(default_factory=list)
    datasheet_url: str = ""
    flavor_notes: str = ""

    # Fermentables
    fermentable_type: str | None = None
    milled_state: MilledState = "unmilled"
    potential_sg: float | None = None
    yield_pct: float | None = None
    diastatic_power_lintner: float | None = None
    max_usage_pct: float | None = None
    maltster: str | None = None

    # Hops
    alpha_acid_pct: float | None = None
    alpha_acid_min_pct: float | None = None
    alpha_acid_max_pct: float | None = None
    beta_acid_min_pct: float | None = None
    beta_acid_max_pct: float | None = None
    alpha_beta_ratio: str = ""
    cohumulone_pct_range: str = ""
    total_oils_ml_100g: str = ""
    similar_varieties: list[str] = Field(default_factory=list)
    hop_form: str | None = None
    crop_year: int | None = None

    # Yeast
    yeast_form: str | None = None
    yeast_lab: str | None = None
    yeast_code: str | None = None
    pack_weight_g: float | None = None
    attenuation_pct: float | None = None
    attenuation_min_pct: float | None = None
    attenuation_max_pct: float | None = None
    sedimentation: str | None = None
    alcohol_tolerance_min_abv: float | None = None
    alcohol_tolerance_max_abv: float | None = None
    ferm_temp_min_c: float | None = None
    ferm_temp_max_c: float | None = None
    rehydration_notes: str = ""

    # Misc
    misc_type: str | None = None
    misc_use: str | None = None

    best_before_date: str | None = None
    brewfather_id: str | None = None
    notes: str = ""


class InventoryItemOut(InventoryItemIn):
    id: str
    normalized_name: str
    reserved_quantity: float = 0.0
    available_quantity: float = 0.0
    created_at: str
    updated_at: str


class InventoryAdjustIn(BaseModel):
    mode: Literal["delta", "set"] = "delta"
    amount: float
    notes: str = ""


class InventoryTransactionOut(BaseModel):
    id: str
    inventory_item_id: str
    batch_id: str | None = None
    transaction_type: str
    delta_quantity: float
    balance_after: float
    notes: str
    created_at: str


class SupplierFetchRequest(BaseModel):
    url: str = Field(min_length=5)


class SupplierProductPreview(BaseModel):
    canonical_url: str
    supplier_name: str
    vendor_id: str | None = None
    name: str
    category: IngredientCategory
    unit_kind: UnitKind
    manufacturer_brand: str = ""
    supplier_sku: str = ""
    unit_price_usd: float | None = None
    pack_variants: list[ProductVariant] = Field(default_factory=list)
    datasheet_url: str = ""
    flavor_notes: str = ""

    color_lovibond: float | None = None
    fermentable_type: str | None = None
    milled_state: MilledState = "unmilled"
    potential_sg: float | None = None
    maltster: str | None = None

    alpha_acid_pct: float | None = None
    alpha_acid_min_pct: float | None = None
    alpha_acid_max_pct: float | None = None
    beta_acid_min_pct: float | None = None
    beta_acid_max_pct: float | None = None
    alpha_beta_ratio: str = ""
    cohumulone_pct_range: str = ""
    total_oils_ml_100g: str = ""
    similar_varieties: list[str] = Field(default_factory=list)
    hop_form: str | None = None

    yeast_form: str | None = None
    yeast_lab: str | None = None
    yeast_code: str | None = None
    pack_weight_g: float | None = None
    attenuation_pct: float | None = None
    attenuation_min_pct: float | None = None
    attenuation_max_pct: float | None = None
    sedimentation: str | None = None
    alcohol_tolerance_min_abv: float | None = None
    alcohol_tolerance_max_abv: float | None = None
    ferm_temp_min_c: float | None = None
    ferm_temp_max_c: float | None = None
    rehydration_notes: str = ""

    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Recipe Spec, Library & Curated Recipes
# ---------------------------------------------------------------------------

class RecipeFermentable(BaseModel):
    inventory_item_id: str | None = None
    name: str
    amount_g: float = Field(ge=0)
    color_lovibond: float = Field(default=2.0, ge=0)
    potential_sg: float = Field(default=1.036, ge=1.0)
    type: str = "grain"
    add_after_boil: bool = False


class RecipeHop(BaseModel):
    inventory_item_id: str | None = None
    name: str
    amount_g: float = Field(ge=0)
    alpha_acid_pct: float = Field(default=5.0, ge=0)
    form: str = "pellet"
    use: str = "boil"  # first_wort, boil, flameout, hopstand, dry_hop
    time_min: float | None = 60.0
    temp_c: float | None = None
    dry_hop_day: int | None = None


class RecipeYeast(BaseModel):
    inventory_item_id: str | None = None
    name: str
    lab: str = ""
    code: str = ""
    amount_count: float = Field(default=1.0, ge=0)
    form: str = "dry"
    attenuation_pct: float = Field(default=75.0, ge=0, le=100)
    min_temp_c: float | None = None
    max_temp_c: float | None = None


class RecipeMisc(BaseModel):
    inventory_item_id: str | None = None
    name: str
    amount: float = Field(ge=0)
    unit_kind: UnitKind = "mass_g"
    unit: str = ""
    use: str = "boil"
    time_min: float | None = None
    time_is_days: bool = False
    type: str = "other"


class MashStep(BaseModel):
    name: str = "Saccharification"
    step_type: str = "temperature"
    target_temp_c: float = 66.7
    duration_min: int = 60


class FermentationStep(BaseModel):
    name: str = "Primary"
    target_temp_c: float = 20.0
    duration_days: int = 14


class WaterProfile(BaseModel):
    name: str = ""
    source_name: str = ""
    calcium_ppm: float | None = None
    magnesium_ppm: float | None = None
    sodium_ppm: float | None = None
    chloride_ppm: float | None = None
    sulfate_ppm: float | None = None
    bicarbonate_ppm: float | None = None
    ph: float | None = None
    mash_ph: float | None = None
    so4_cl_ratio: float | None = None


class BjcpStyle(BaseModel):
    code: str = ""
    guide: str = ""
    name: str = ""
    category: str = ""
    og_min: float | None = None
    og_max: float | None = None
    fg_min: float | None = None
    fg_max: float | None = None
    ibu_min: float | None = None
    ibu_max: float | None = None
    abv_min: float | None = None
    abv_max: float | None = None
    color_srm_min: float | None = None
    color_srm_max: float | None = None


class RecipeSpec(BaseModel):
    fermentables: list[RecipeFermentable] = Field(default_factory=list)
    hops: list[RecipeHop] = Field(default_factory=list)
    yeasts: list[RecipeYeast] = Field(default_factory=list)
    miscs: list[RecipeMisc] = Field(default_factory=list)
    mash_profile_name: str = ""
    mash_steps: list[MashStep] = Field(default_factory=list)
    fermentation_profile_name: str = ""
    fermentation_steps: list[FermentationStep] = Field(default_factory=list)
    water_profile: WaterProfile | None = None
    bjcp_style: BjcpStyle | None = None
    boil_time_min: int = 60
    carbonation_vol_co2: float = 2.4


class RecipeCalculationResult(BaseModel):
    og: float
    fg: float
    abv_pct: float
    ibu: float
    color_srm: float
    bu_gu_ratio: float
    pre_boil_gravity: float
    total_fermentables_g: float
    total_hops_g: float
    strike_water_ml: float | None = None
    strike_water_temp_c: float | None = None
    sparge_water_ml: float | None = None
    total_water_ml: float | None = None
    pre_boil_volume_ml: float | None = None


class LibraryRecipeIn(BaseModel):
    name: str = Field(min_length=1)
    author: str = ""
    style_name: str = ""
    style_category: str = ""
    recipe_type: str = "All Grain"
    source_type: RecipeSourceType = "manual"
    source_external_id: str | None = None
    source_url: str = ""
    batch_size_ml: float = Field(default=18927.06, gt=0)
    boil_time_min: int = 60
    efficiency_pct: float = 75.0
    recipe_spec: RecipeSpec
    tags: list[str] = Field(default_factory=list)
    notes: str = ""
    raw_import_payload: str | None = None


class LibraryRecipeOut(LibraryRecipeIn):
    id: str
    og: float | None = None
    fg: float | None = None
    abv_pct: float | None = None
    ibu: float | None = None
    color_srm: float | None = None
    in_my_recipes: bool = False
    imported_at: str
    updated_at: str


class PublishedRecipeSpecs(BaseModel):
    og: float | None = None
    fg: float | None = None
    abv_pct: float | None = None
    ibu: float | None = None
    srm: float | None = None
    yield_text: str = ""
    efficiency_pct: float | None = None


class ImportPreviewItem(BaseModel):
    recipe: LibraryRecipeIn
    summary: RecipeCalculationResult
    warnings: list[str] = Field(default_factory=list)
    duplicate_library_id: str | None = None
    published_specs: PublishedRecipeSpecs | None = None
    yeast_alternatives: list[RecipeYeast] = Field(default_factory=list)
    fermentation_alternatives: dict[str, list[FermentationStep]] = Field(default_factory=dict)
    paywall_detected: bool = False


class AhaImportRequest(BaseModel):
    url: str | None = None
    raw_text: str | None = None


class MoreBeerPdfImportRequest(BaseModel):
    url: str = Field(min_length=1)


class BrewfatherSyncRequest(BaseModel):
    user_id: str | None = None
    api_key: str | None = None
    commit: bool = False


class StockReadiness(BaseModel):
    status: Literal["in_stock", "partial", "missing", "empty"]
    matched_count: int
    total_count: int
    missing_items: list[str] = Field(default_factory=list)


class RecipeIn(BaseModel):
    source_library_id: str | None = None
    equipment_profile_id: str | None = None
    name: str = Field(min_length=1)
    author: str = "Big Trees Brewing"
    style_name: str = ""
    recipe_type: str = "All Grain"
    status: RecipeStatus = "active"
    batch_size_ml: float = Field(default=18927.06, gt=0)
    boil_time_min: int = 60
    efficiency_pct: float = 77.0
    recipe_spec: RecipeSpec
    tags: list[str] = Field(default_factory=list)
    rating: int | None = Field(default=None, ge=1, le=5)
    write_up: str = Field(default="", max_length=1000)
    notes: str = ""


class RecipeMetadataPatchIn(BaseModel):
    write_up: str | None = Field(default=None, max_length=1000)
    notes: str | None = None


class IngredientInventoryMeta(BaseModel):
    inventory_item_id: str
    supplier_name: str = ""
    supplier_url: str = ""
    location_text: str = ""
    quantity: float = 0.0
    unit_kind: UnitKind = "mass_g"


class RecipeOut(RecipeIn):
    id: str
    og: float
    fg: float
    abv_pct: float
    ibu: float
    color_srm: float
    logo_url: str | None = None
    stock_readiness: StockReadiness | None = None
    ingredient_links: dict[str, IngredientInventoryMeta] = Field(default_factory=dict)
    created_at: str
    updated_at: str


class RecipeCalculateRequest(BaseModel):
    recipe_spec: RecipeSpec
    batch_size_ml: float = Field(default=18927.06, gt=0)
    efficiency_pct: float = Field(default=77.0, gt=0, le=100)
    equipment_profile_id: str | None = None


class RecipeScaleRequest(BaseModel):
    target_batch_size_ml: float = Field(gt=0)
    target_efficiency_pct: float | None = Field(default=None, gt=0, le=100)
    equipment_profile_id: str | None = None


class WaterEquationsSettings(BaseModel):
    trub_chiller_loss_ml: float = Field(default=2839.06, ge=0)
    boil_off_rate_ml_hr: float = Field(default=4542.49, ge=0)
    mash_tun_deadspace_ml: float = Field(default=3500.0, ge=0)
    grain_absorption_ml_g: float = Field(default=1.0, ge=0)
    water_to_grist_ml_g: float = Field(default=2.8, gt=0)
    grain_temp_c: float = Field(default=20.0)
    strike_temp_constant: float = Field(default=0.2, ge=0)
    sparge_temp_c: float = Field(default=76.67)
    no_sparge: bool = False


class SettingsPayload(BaseModel):
    units: dict[str, Any] = Field(default_factory=dict)
    brewery: dict[str, Any] = Field(default_factory=dict)
    brewfather: dict[str, Any] = Field(default_factory=dict)
    aha: dict[str, Any] = Field(default_factory=dict)
    water_equations: WaterEquationsSettings | None = None

class InventoryFromUrlIn(BaseModel):
    url: str = Field(min_length=8)
    quantity: float = Field(default=0.0, ge=0)
    location_text: str = ""


class InventoryUserPatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    category: IngredientCategory | None = None
    quantity: float | None = Field(default=None, ge=0)
    location_text: str | None = None
    reorder_threshold: float | None = None
    best_before_date: str | None = None
    notes: str | None = None


class IngredientMappingChoice(BaseModel):
    category: IngredientCategory
    index: int = Field(ge=0)
    inventory_item_id: str | None = None


class PromoteRecipeRequest(BaseModel):
    equipment_profile_id: str | None = None
    mappings: list[IngredientMappingChoice] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Module 4: Batches, Multi-Batch Brew Schedule & Supplier Order Lists
# ---------------------------------------------------------------------------

BatchStatus = Literal[
    "scheduled",
    "ready_to_prep",
    "prepped",
    "brewing",
    "fermenting",
    "serving",
    "completed",
    "cancelled",
]
OrderItemStatus = Literal["needed", "ordered", "received", "cancelled"]
ReadingSource = Literal["manual", "tilt", "rapt_pill", "ispindel", "home_assistant"]


class BrewDayMashStep(BaseModel):
    name: str
    target_temp_c: float
    duration_min: float
    is_mash_out: bool = False


class BrewDayTimelineItem(BaseModel):
    offset_from_end_min: float = 0.0
    stage: str
    ingredient_name: str
    amount: float
    unit_kind: UnitKind = "mass_g"
    category: IngredientCategory = "hop"
    alpha_acid_pct: float | None = None
    temp_c: float | None = None
    notes: str = ""


class BrewDayYeastPitch(BaseModel):
    name: str
    amount_count: float = 1.0
    lab: str = ""
    product_id: str = ""
    form: str = "dry"


class BrewDayFermStep(BaseModel):
    name: str
    target_temp_c: float
    duration_days: float


class BrewDayDryHop(BaseModel):
    name: str
    amount_g: float
    day_offset: float | None = None
    alpha_acid_pct: float | None = None


class BrewDayPlan(BaseModel):
    total_grain_mass_g: float = 0.0
    strike_water_ml: float = 0.0
    strike_water_temp_c: float = 68.0
    sparge_water_ml: float = 0.0
    sparge_water_temp_c: float = 76.67
    total_water_ml: float = 0.0
    pre_boil_volume_ml: float = 0.0
    pre_boil_gravity_sg: float = 1.000
    post_boil_volume_ml: float = 0.0
    fermenter_volume_ml: float = 0.0
    boil_time_min: int = 60
    no_sparge: bool = False
    mash_steps: list[BrewDayMashStep] = Field(default_factory=list)
    boil_timeline: list[BrewDayTimelineItem] = Field(default_factory=list)
    pitch_temp_c: float = 19.0
    yeast_pitch: list[BrewDayYeastPitch] = Field(default_factory=list)
    fermentation_schedule: list[BrewDayFermStep] = Field(default_factory=list)
    dry_hop_additions: list[BrewDayDryHop] = Field(default_factory=list)


class ScheduledBatchEntry(BaseModel):
    id: str | None = None
    client_temp_id: str | None = None
    batch_number: int | None = None
    recipe_id: str | None = None
    recipe_name: str
    style_name: str = ""
    equipment_profile_id: str | None = None
    scheduled_brew_date: str
    schedule_order: int = 0
    status: BatchStatus = "scheduled"
    is_past: bool = False
    target_og: float | None = None
    target_abv_pct: float | None = None
    target_ibu: float | None = None
    target_color_srm: float | None = None


class ScheduleIngredientContribution(BaseModel):
    entry_key: str
    recipe_id: str | None = None
    recipe_name: str
    scheduled_brew_date: str
    schedule_order: int
    required_quantity: float
    running_balance_after: float
    causes_shortage: bool


class ScheduleIngredientImpact(BaseModel):
    key: str
    inventory_item_id: str | None = None
    ingredient_name: str
    category: IngredientCategory
    unit_kind: UnitKind
    total_required: float
    on_hand_quantity: float
    net_remaining: float
    shortage_quantity: float
    has_shortage: bool
    vendor_id: str | None = None
    supplier_name: str = "Unassigned Vendor"
    supplier_url: str = ""
    fallback_search_url: str = ""
    location_text: str = ""
    color_lovibond: float | None = None
    alpha_acid_pct: float | None = None
    contributions: list[ScheduleIngredientContribution] = Field(default_factory=list)


class BrewScheduleResponse(BaseModel):
    today_local_date: str
    current_schedule: list[ScheduledBatchEntry] = Field(default_factory=list)
    past_brews: list[ScheduledBatchEntry] = Field(default_factory=list)
    ingredient_impacts: list[ScheduleIngredientImpact] = Field(default_factory=list)
    shortage_count: int = 0


class BrewScheduleDraftEntry(BaseModel):
    id: str | None = None
    client_temp_id: str | None = None
    recipe_id: str
    scheduled_brew_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    schedule_order: int = 0
    equipment_profile_id: str | None = None


class BrewScheduleDraftPayload(BaseModel):
    local_date: str | None = None
    entries: list[BrewScheduleDraftEntry] = Field(default_factory=list)


class PastBrewDatePatchIn(BaseModel):
    scheduled_brew_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    local_date: str | None = None


class OrderSourceBatchRef(BaseModel):
    id: str
    batch_number: int | None = None
    name: str
    scheduled_brew_date: str | None = None


class OrderItemOut(BaseModel):
    id: str
    batch_id: str | None = None
    inventory_item_id: str | None = None
    ingredient_name: str
    category: IngredientCategory
    quantity_needed: float
    quantity_to_order: float
    unit_kind: UnitKind
    vendor_id: str | None = None
    supplier_name: str = "Unassigned Vendor"
    supplier_url: str = ""
    fallback_search_url: str = ""
    source_batch_ids: list[str] = Field(default_factory=list)
    source_batches: list[OrderSourceBatchRef] = Field(default_factory=list)
    status: OrderItemStatus = "needed"
    ordered_at: str | None = None
    received_at: str | None = None
    notes: str = ""
    created_at: str
    updated_at: str


class SupplierOrderGroup(BaseModel):
    vendor_id: str | None = None
    supplier_name: str
    vendor_priority: int = 999
    website_url: str = ""
    items: list[OrderItemOut] = Field(default_factory=list)


class OrderListResponse(BaseModel):
    groups: list[SupplierOrderGroup] = Field(default_factory=list)
    total_items: int = 0
    needed_count: int = 0
    ordered_count: int = 0
    received_count: int = 0


class OrderItemPatchIn(BaseModel):
    quantity_to_order: float | None = Field(default=None, gt=0)
    status: OrderItemStatus | None = None
    notes: str | None = None
    supplier_url: str | None = None


class OrderReceiveIn(BaseModel):
    quantity_received: float | None = Field(default=None, gt=0)
    location_text: str = ""
    notes: str = ""


class BatchCreateIn(BaseModel):
    recipe_id: str
    equipment_profile_id: str | None = None
    scheduled_brew_date: str | None = None
    name: str | None = None


class BatchPatchIn(BaseModel):
    name: str | None = None
    scheduled_brew_date: str | None = None
    brewed_at: str | None = None
    status: BatchStatus | None = None
    actual_preboil_sg: float | None = None
    actual_preboil_vol_ml: float | None = None
    actual_og: float | None = None
    actual_fermenter_vol_ml: float | None = None
    actual_mash_temp_c: float | None = None
    actual_mash_ph: float | None = None
    actual_fg: float | None = None
    carbonation_vol_co2: float | None = None
    target_ferm_temp_c: float | None = None
    brew_day_notes: str | None = None
    tasting_notes: str | None = None


class BatchIngredientOut(BaseModel):
    id: str
    batch_id: str
    category: IngredientCategory
    recipe_ingredient_name: str
    required_quantity: float
    unit_kind: UnitKind
    inventory_item_id: str | None = None
    inventory_item_name: str | None = None
    inventory_on_hand: float | None = None
    supplier_name: str = ""
    supplier_url: str = ""
    allocation_status: str = "unmatched"
    shortage_quantity: float = 0.0
    color_lovibond: float | None = None
    alpha_acid_pct: float | None = None
    stage: str = ""
    addition_time_min: float | None = None
    addition_temp_c: float | None = None
    location_snapshot: str = ""
    pulled: bool = False
    actual_pulled_quantity: float | None = None
    pulled_at: str | None = None


class BatchIngredientPullIn(BaseModel):
    pulled: bool
    actual_pulled_quantity: float | None = Field(default=None, ge=0)


class BatchIngredientSubstituteIn(BaseModel):
    inventory_item_id: str | None = None
    actual_pulled_quantity: float | None = Field(default=None, ge=0)


class FermentationReadingIn(BaseModel):
    recorded_at: str | None = None
    gravity_sg: float | None = Field(default=None, gt=0.95, lt=1.25)
    temperature_c: float | None = None
    source: ReadingSource = "manual"
    notes: str = ""


class FermentationReadingOut(BaseModel):
    id: str
    batch_id: str
    recorded_at: str
    gravity_sg: float | None = None
    temperature_c: float | None = None
    source: ReadingSource = "manual"
    notes: str = ""
    apparent_attenuation_pct: float | None = None
    abv_pct: float | None = None


class CompleteBrewDayIn(BaseModel):
    brewed_at: str | None = None
    actual_og: float | None = Field(default=None, ge=0.990, le=1.200)
    fermenter_vessel_id: str | None = None
    actual_preboil_sg: float | None = None
    actual_preboil_vol_ml: float | None = None
    actual_fermenter_vol_ml: float | None = None
    actual_mash_temp_c: float | None = None
    actual_mash_ph: float | None = None
    brew_day_notes: str | None = None


class StartFermentationIn(BaseModel):
    fermenter_vessel_id: str
    fermentation_started_at: str | None = None
    brewed_at: str | None = None
    target_ferm_temp_c: float | None = None
    actual_og: float | None = None
    actual_fermenter_vol_ml: float | None = None
    notes: str | None = None


class KegBatchIn(BaseModel):
    keg_vessel_id: str
    kegged_at: str | None = None
    actual_fg: float | None = Field(default=None, gt=0.95, lt=1.25)
    carbonation_vol_co2: float | None = Field(default=None, ge=0, le=6)
    release_fermenter_status: Literal["available", "cleaning"] = "cleaning"
    tap_slot: str | None = None
    notes: str | None = None


class KickBatchIn(BaseModel):
    kicked_at: str | None = None
    release_keg_status: Literal["available", "cleaning"] = "cleaning"
    tasting_notes: str | None = None


class BatchSummaryOut(BaseModel):
    id: str
    batch_number: int
    name: str
    style_name: str = ""
    recipe_id: str | None = None
    equipment_profile_id: str
    equipment_profile_name: str = ""
    status: BatchStatus
    scheduled_brew_date: str | None = None
    schedule_order: int = 0
    prepped_at: str | None = None
    inventory_deducted_at: str | None = None
    brewed_at: str | None = None
    target_og: float | None = None
    target_fg: float | None = None
    target_ibu: float | None = None
    target_color_srm: float | None = None
    target_abv_pct: float | None = None
    actual_preboil_sg: float | None = None
    actual_preboil_vol_ml: float | None = None
    actual_og: float | None = None
    actual_fermenter_vol_ml: float | None = None
    actual_mash_temp_c: float | None = None
    actual_mash_ph: float | None = None
    fermenter_vessel_id: str | None = None
    fermenter_code_snapshot: str | None = None
    fermentation_started_at: str | None = None
    fermentation_ended_at: str | None = None
    target_ferm_temp_c: float | None = None
    keg_vessel_id: str | None = None
    keg_code_snapshot: str | None = None
    kegged_at: str | None = None
    actual_fg: float | None = None
    actual_abv_pct: float | None = None
    carbonation_vol_co2: float | None = None
    kicked_at: str | None = None
    brew_day_notes: str = ""
    tasting_notes: str = ""
    pulled_count: int = 0
    total_ingredients: int = 0
    created_at: str
    updated_at: str


class BatchDetailOut(BatchSummaryOut):
    brewing_spec: RecipeSpec
    brew_day_plan: BrewDayPlan
    ingredients: list[BatchIngredientOut] = Field(default_factory=list)
    readings: list[FermentationReadingOut] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
# ---------------------------------------------------------------------------
# Ask Carson (Antigravity Brewing Advisor Chat)
# ---------------------------------------------------------------------------

ChatFocusSource = Literal["recipe", "library"]
ChatRole = Literal["user", "assistant"]


class ChatContextCounts(BaseModel):
    recipes: int = 0
    inventory: int = 0
    library: int = 0
    active_batches: int = 0


class ChatStatusOut(BaseModel):
    available: bool
    binary: str | None = None
    model: str | None = None
    context_counts: ChatContextCounts
    error: str | None = None


class ChatSessionCreate(BaseModel):
    title: str | None = None
    focus_source: ChatFocusSource | None = None
    focus_recipe_id: str | None = None


class ChatSessionUpdate(BaseModel):
    title: str | None = None
    focus_source: ChatFocusSource | None = None
    focus_recipe_id: str | None = None
    clear_focus: bool = False


class ChatMessageOut(BaseModel):
    id: str
    session_id: str
    role: ChatRole
    content: str
    context_summary: dict[str, Any] | None = None
    created_at: str


class ChatSessionSummaryOut(BaseModel):
    id: str
    title: str
    agy_conversation_id: str | None = None
    focus_source: ChatFocusSource | None = None
    focus_recipe_id: str | None = None
    focus_recipe_name: str | None = None
    message_count: int = 0
    last_message_preview: str = ""
    created_at: str
    updated_at: str


class ChatSessionDetailOut(ChatSessionSummaryOut):
    messages: list[ChatMessageOut] = Field(default_factory=list)


class ChatMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    focus_source: ChatFocusSource | None = None
    focus_recipe_id: str | None = None


class ChatTurnOut(BaseModel):
    session: ChatSessionSummaryOut
    user_message: ChatMessageOut
    assistant_message: ChatMessageOut
    duration_seconds: float | None = None
