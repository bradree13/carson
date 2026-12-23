from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

IngredientCategory = Literal["fermentable", "hop", "yeast", "misc"]
UnitKind = Literal["mass_g", "volume_ml", "count"]
VesselType = Literal["fermenter", "keg"]
VesselStatus = Literal["available", "in_use", "cleaning", "retired"]
PlatformType = Literal["shopify", "odoo", "custom"]
RecipeSourceType = Literal["brewfather", "aha", "beerxml", "beerjson", "manual"]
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


class ImportPreviewItem(BaseModel):
    recipe: LibraryRecipeIn
    summary: RecipeCalculationResult
    warnings: list[str] = Field(default_factory=list)
    duplicate_library_id: str | None = None


class AhaImportRequest(BaseModel):
    url: str | None = None
    raw_text: str | None = None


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
    notes: str = ""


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
