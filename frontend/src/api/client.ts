export type IngredientCategory = 'fermentable' | 'hop' | 'yeast' | 'misc';
export type UnitKind = 'mass_g' | 'volume_ml' | 'count';

export interface ProductVariant {
  title: string;
  sku: string;
  price_usd?: number | null;
  quantity_canonical?: number | null;
  milled?: boolean | null;
}

export interface InventoryItem {
  id: string;
  name: string;
  normalized_name: string;
  category: IngredientCategory;
  quantity: number;
  reserved_quantity: number;
  available_quantity: number;
  unit_kind: UnitKind;
  preferred_display_unit?: string | null;
  reorder_threshold?: number | null;
  manufacturer_brand: string;
  color_lovibond?: number | null;
  location_id?: string | null;
  location_text: string;
  vendor_id?: string | null;
  supplier_name: string;
  supplier_url: string;
  supplier_sku: string;
  unit_price_usd?: number | null;
  pack_variants: ProductVariant[];
  datasheet_url: string;
  flavor_notes: string;
  fermentable_type?: string | null;
  milled_state: 'unmilled' | 'milled' | 'na';
  potential_sg?: number | null;
  yield_pct?: number | null;
  diastatic_power_lintner?: number | null;
  max_usage_pct?: number | null;
  maltster?: string | null;
  alpha_acid_pct?: number | null;
  alpha_acid_min_pct?: number | null;
  alpha_acid_max_pct?: number | null;
  beta_acid_min_pct?: number | null;
  beta_acid_max_pct?: number | null;
  alpha_beta_ratio: string;
  cohumulone_pct_range: string;
  total_oils_ml_100g: string;
  similar_varieties: string[];
  hop_form?: string | null;
  crop_year?: number | null;
  yeast_form?: string | null;
  yeast_lab?: string | null;
  yeast_code?: string | null;
  pack_weight_g?: number | null;
  attenuation_pct?: number | null;
  attenuation_min_pct?: number | null;
  attenuation_max_pct?: number | null;
  sedimentation?: string | null;
  alcohol_tolerance_min_abv?: number | null;
  alcohol_tolerance_max_abv?: number | null;
  ferm_temp_min_c?: number | null;
  ferm_temp_max_c?: number | null;
  rehydration_notes: string;
  misc_type?: string | null;
  misc_use?: string | null;
  best_before_date?: string | null;
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface InventoryTransaction {
  id: string;
  inventory_item_id: string;
  batch_id?: string | null;
  transaction_type: string;
  delta_quantity: number;
  balance_after: number;
  notes: string;
  created_at: string;
}

export interface SupplierProductPreview {
  canonical_url: string;
  supplier_name: string;
  vendor_id?: string | null;
  name: string;
  category: IngredientCategory;
  unit_kind: UnitKind;
  manufacturer_brand: string;
  supplier_sku: string;
  unit_price_usd?: number | null;
  pack_variants: ProductVariant[];
  datasheet_url: string;
  flavor_notes: string;
  color_lovibond?: number | null;
  fermentable_type?: string | null;
  milled_state: 'unmilled' | 'milled' | 'na';
  potential_sg?: number | null;
  maltster?: string | null;
  alpha_acid_pct?: number | null;
  alpha_acid_min_pct?: number | null;
  alpha_acid_max_pct?: number | null;
  beta_acid_min_pct?: number | null;
  beta_acid_max_pct?: number | null;
  alpha_beta_ratio: string;
  cohumulone_pct_range: string;
  total_oils_ml_100g: string;
  similar_varieties: string[];
  hop_form?: string | null;
  yeast_form?: string | null;
  yeast_lab?: string | null;
  yeast_code?: string | null;
  pack_weight_g?: number | null;
  attenuation_pct?: number | null;
  attenuation_min_pct?: number | null;
  attenuation_max_pct?: number | null;
  sedimentation?: string | null;
  alcohol_tolerance_min_abv?: number | null;
  alcohol_tolerance_max_abv?: number | null;
  ferm_temp_min_c?: number | null;
  ferm_temp_max_c?: number | null;
  rehydration_notes: string;
  warnings: string[];
}

export interface RecipeSpec {
  fermentables: Array<{
    inventory_item_id?: string | null;
    name: string;
    amount_g: number;
    color_lovibond: number;
    potential_sg: number;
    type: string;
    add_after_boil?: boolean;
  }>;
  hops: Array<{
    inventory_item_id?: string | null;
    name: string;
    amount_g: number;
    alpha_acid_pct: number;
    form: string;
    use: string;
    time_min?: number | null;
    temp_c?: number | null;
    dry_hop_day?: number | null;
  }>;
  yeasts: Array<{
    inventory_item_id?: string | null;
    name: string;
    lab?: string;
    code?: string;
    amount_count: number;
    form: string;
    attenuation_pct: number;
    min_temp_c?: number | null;
    max_temp_c?: number | null;
  }>;
  miscs: Array<{
    inventory_item_id?: string | null;
    name: string;
    amount: number;
    unit_kind: UnitKind;
    unit?: string;
    use: string;
    time_min?: number | null;
    time_is_days?: boolean;
    type: string;
  }>;
  mash_profile_name?: string;
  mash_steps: Array<{
    name: string;
    step_type: string;
    target_temp_c: number;
    duration_min: number;
  }>;
  fermentation_profile_name?: string;
  fermentation_steps: Array<{
    name: string;
    target_temp_c: number;
    duration_days: number;
  }>;
  water_profile?: {
    name?: string;
    source_name?: string;
    calcium_ppm?: number | null;
    magnesium_ppm?: number | null;
    sodium_ppm?: number | null;
    chloride_ppm?: number | null;
    sulfate_ppm?: number | null;
    bicarbonate_ppm?: number | null;
    ph?: number | null;
    mash_ph?: number | null;
    so4_cl_ratio?: number | null;
  } | null;
  bjcp_style?: {
    code?: string;
    guide?: string;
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
  } | null;
  boil_time_min: number;
  carbonation_vol_co2: number;
}

export interface RecipeCalculationResult {
  og: number;
  fg: number;
  abv_pct: number;
  ibu: number;
  color_srm: number;
  bu_gu_ratio: number;
  pre_boil_gravity: number;
  total_fermentables_g: number;
  total_hops_g: number;
  strike_water_ml?: number | null;
  strike_water_temp_c?: number | null;
  sparge_water_ml?: number | null;
  total_water_ml?: number | null;
  pre_boil_volume_ml?: number | null;
}

export interface LibraryRecipe {
  id: string;
  name: string;
  author: string;
  style_name: string;
  style_category: string;
  recipe_type: string;
  source_type: 'brewfather' | 'aha' | 'beerxml' | 'beerjson' | 'manual';
  source_external_id?: string | null;
  source_url: string;
  batch_size_ml: number;
  boil_time_min: number;
  efficiency_pct: number;
  og?: number | null;
  fg?: number | null;
  abv_pct?: number | null;
  ibu?: number | null;
  color_srm?: number | null;
  recipe_spec: RecipeSpec;
  tags: string[];
  notes: string;
  in_my_recipes: boolean;
  imported_at: string;
  updated_at: string;
}

export interface StockReadiness {
  status: 'in_stock' | 'partial' | 'missing' | 'empty';
  matched_count: number;
  total_count: number;
  missing_items: string[];
}

export interface IngredientInventoryMeta {
  inventory_item_id: string;
  supplier_name: string;
  supplier_url: string;
  location_text: string;
  quantity: number;
  unit_kind: UnitKind;
}

export interface Recipe {
  id: string;
  source_library_id?: string | null;
  equipment_profile_id?: string | null;
  name: string;
  author: string;
  style_name: string;
  recipe_type: string;
  status: 'active' | 'house_regular' | 'seasonal' | 'archived';
  batch_size_ml: number;
  boil_time_min: number;
  efficiency_pct: number;
  og: number;
  fg: number;
  abv_pct: number;
  ibu: number;
  color_srm: number;
  recipe_spec: RecipeSpec;
  tags: string[];
  rating?: number | null;
  notes: string;
  stock_readiness?: StockReadiness | null;
  ingredient_links?: Record<string, IngredientInventoryMeta>;
  created_at: string;
  updated_at: string;
}

export interface EquipmentProfile {
  id: string;
  name: string;
  batch_size_ml: number;
  boil_time_min: number;
  boil_off_rate_ml_hr: number;
  trub_chiller_loss_ml: number;
  mash_tun_deadspace_ml: number;
  grain_absorption_ml_g: number;
  water_to_grist_ml_g: number;
  no_sparge: boolean;
  mash_efficiency_pct: number;
  brewhouse_efficiency_pct: number;
  default_mash_out_temp_c: number;
  default_sparge_temp_c: number;
  is_default: boolean;
  notes: string;
}

export interface Vessel {
  id: string;
  vessel_code: string;
  name: string;
  vessel_type: 'fermenter' | 'keg';
  capacity_ml: number;
  status: 'available' | 'in_use' | 'cleaning' | 'retired';
  tap_slot?: string | null;
  notes: string;
}

export interface StorageLocation {
  id: string;
  name: string;
  sort_order: number;
  zone: string;
  notes: string;
}

export interface Vendor {
  id: string;
  name: string;
  priority_rank: number;
  website_url: string;
  search_url_template: string;
  platform_type: 'shopify' | 'odoo' | 'custom';
  notes: string;
}

export interface WaterEquationsSettings {
  trub_chiller_loss_ml: number;
  boil_off_rate_ml_hr: number;
  mash_tun_deadspace_ml: number;
  grain_absorption_ml_g: number;
  water_to_grist_ml_g: number;
  grain_temp_c: number;
  strike_temp_constant: number;
  sparge_temp_c: number;
  no_sparge: boolean;
}

export interface AppSettings {
  units: {
    unit_system: 'imperial' | 'metric' | 'hybrid';
    hop_unit: 'oz' | 'g';
    color_unit: 'lovibond' | 'ebc';
    gravity_unit: 'sg' | 'plato';
  };
  brewery: {
    name: string;
    default_author: string;
  };
  brewfather: {
    user_id: string;
    api_key?: string;
    has_api_key?: boolean;
  };
  water_equations?: WaterEquationsSettings;
}


export interface VendorSearchHit {
  vendor_name: string;
  priority_rank: number;
  title: string;
  url: string;
  price_usd?: number | null;
  color_lovibond?: number | null;
}

export interface IngredientConversionItem {
  index: number;
  category: IngredientCategory;
  recipe_name: string;
  recipe_color_lovibond?: number | null;
  amount_display: string;
  match_status: 'exact_inventory' | 'close_inventory_match' | 'no_inventory_match';
  matched_inventory_id?: string | null;
  matched_inventory_name?: string | null;
  matched_inventory_color_lovibond?: number | null;
  recommended_inventory_id?: string | null;
  recommended_inventory_name?: string | null;
  recommended_inventory_color_lovibond?: number | null;
  recommended_vendor_url?: string | null;
  recommended_vendor_name?: string | null;
  recommended_vendor_title?: string | null;
  recommended_vendor_color_lovibond?: number | null;
  vendor_candidates: VendorSearchHit[];
  reasoning: string;
}

export interface RecipeConversionPreview {
  library_recipe_id: string;
  recipe_name: string;
  conversion_engine: 'antigravity' | 'heuristic_fallback';
  engine_note: string;
  items: IngredientConversionItem[];
}

export interface IngredientMappingChoice {
  category: IngredientCategory;
  index: number;
  inventory_item_id: string | null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  getDashboard: () => request<any>('/api/v1/dashboard'),

  // Settings
  getSettings: () => request<AppSettings>('/api/v1/settings'),
  updateSettings: (payload: AppSettings) =>
    request<AppSettings>('/api/v1/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // Equipment, Vessels, Locations, Vendors
  listEquipment: () => request<EquipmentProfile[]>('/api/v1/equipment-profiles'),
  createEquipment: (payload: Omit<EquipmentProfile, 'id'>) =>
    request<EquipmentProfile>('/api/v1/equipment-profiles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateEquipment: (id: string, payload: Omit<EquipmentProfile, 'id'>) =>
    request<EquipmentProfile>(`/api/v1/equipment-profiles/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteEquipment: (id: string) =>
    request<void>(`/api/v1/equipment-profiles/${id}`, { method: 'DELETE' }),

  listVessels: () => request<Vessel[]>('/api/v1/vessels'),
  createVessel: (payload: Omit<Vessel, 'id'>) =>
    request<Vessel>('/api/v1/vessels', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateVessel: (id: string, payload: Omit<Vessel, 'id'>) =>
    request<Vessel>(`/api/v1/vessels/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteVessel: (id: string) =>
    request<void>(`/api/v1/vessels/${id}`, { method: 'DELETE' }),

  listLocations: () => request<StorageLocation[]>('/api/v1/locations'),
  createLocation: (payload: Omit<StorageLocation, 'id'>) =>
    request<StorageLocation>('/api/v1/locations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteLocation: (id: string) =>
    request<void>(`/api/v1/locations/${id}`, { method: 'DELETE' }),

  listVendors: () => request<Vendor[]>('/api/v1/vendors'),
  createVendor: (payload: Omit<Vendor, 'id'>) =>
    request<Vendor>('/api/v1/vendors', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateVendor: (id: string, payload: Omit<Vendor, 'id'>) =>
    request<Vendor>(`/api/v1/vendors/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  reorderVendors: (vendorIds: string[]) =>
    request<Vendor[]>('/api/v1/vendors/reorder', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(vendorIds),
    }),
  deleteVendor: (id: string) =>
    request<void>(`/api/v1/vendors/${id}`, { method: 'DELETE' }),

  // Inventory
  getInventoryItem: (id: string) => request<InventoryItem>(`/api/v1/inventory/${id}`),
  listInventory: (params?: { category?: string; q?: string; location?: string }) => {
    const sp = new URLSearchParams();
    if (params?.category && params.category !== 'all') sp.set('category', params.category);
    if (params?.q) sp.set('q', params.q);
    if (params?.location) sp.set('location', params.location);
    const qs = sp.toString() ? `?${sp.toString()}` : '';
    return request<InventoryItem[]>(`/api/v1/inventory${qs}`);
  },
  createInventory: (payload: any) =>
    request<InventoryItem>('/api/v1/inventory', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  vendorSearch: (q: string, category?: string) => {
    const sp = new URLSearchParams({ q });
    if (category) sp.set('category', category);
    return request<VendorSearchHit[]>(`/api/v1/inventory/vendor-search?${sp.toString()}`);
  },
  createInventoryFromUrl: (payload: { url: string; quantity?: number; location_text?: string }) =>
    request<InventoryItem>('/api/v1/inventory/from-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  patchInventoryUserFields: (
    id: string,
    payload: {
      name?: string;
      category?: IngredientCategory;
      quantity?: number;
      location_text?: string;
      reorder_threshold?: number | null;
      best_before_date?: string | null;
      notes?: string;
    },
  ) =>
    request<InventoryItem>(`/api/v1/inventory/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  refreshInventoryFromVendor: (id: string) =>
    request<InventoryItem>(`/api/v1/inventory/${id}/refresh`, { method: 'POST' }),
  adjustInventory: (id: string, payload: { mode: 'delta' | 'set'; amount: number; notes?: string }) =>
    request<InventoryItem>(`/api/v1/inventory/${id}/adjust`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  listTransactions: (id: string) =>
    request<InventoryTransaction[]>(`/api/v1/inventory/${id}/transactions`),
  deleteInventory: (id: string) =>
    request<void>(`/api/v1/inventory/${id}`, { method: 'DELETE' }),
  fetchSupplierUrl: (url: string) =>
    request<SupplierProductPreview>('/api/v1/inventory/fetch-supplier-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    }),
  importInventoryBrewfatherApi: (payload: { user_id?: string; api_key?: string }) =>
    request<{ created: number; updated: number; total: number }>('/api/v1/inventory/import/brewfather-api', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  importInventoryFile: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{ created: number; updated: number; total: number }>('/api/v1/inventory/import/file', {
      method: 'POST',
      body: fd,
    });
  },

  // Library
  listLibrary: (params?: { q?: string; source_type?: string }) => {
    const sp = new URLSearchParams();
    if (params?.q) sp.set('q', params.q);
    if (params?.source_type && params.source_type !== 'all') sp.set('source_type', params.source_type);
    const qs = sp.toString() ? `?${sp.toString()}` : '';
    return request<LibraryRecipe[]>(`/api/v1/library${qs}`);
  },
  commitLibraryRecipe: (payload: any) =>
    request<LibraryRecipe>('/api/v1/library', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteLibraryRecipe: (id: string) =>
    request<void>(`/api/v1/library/${id}`, { method: 'DELETE' }),
  convertLibraryRecipePreview: (id: string) =>
    request<RecipeConversionPreview>(`/api/v1/library/${id}/convert-preview`, { method: 'POST' }),
  promoteLibraryRecipe: (id: string, payload?: { equipment_profile_id?: string | null; mappings?: IngredientMappingChoice[] }) =>
    request<Recipe>(`/api/v1/library/${id}/promote`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload ?? {}),
    }),
  importBrewfatherRecipesApi: (payload: { user_id?: string; api_key?: string; commit?: boolean }) =>
    request<any>('/api/v1/library/import/brewfather-api', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  importAhaRecipe: (payload: { url?: string; raw_text?: string }) =>
    request<any>('/api/v1/library/import/aha', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  importRecipeFile: (file: File, commit = false) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<any>(`/api/v1/library/import/file?commit=${commit}`, {
      method: 'POST',
      body: fd,
    });
  },

  // Recipes
  listRecipes: (params?: { q?: string; status?: string }) => {
    const sp = new URLSearchParams();
    if (params?.q) sp.set('q', params.q);
    if (params?.status && params.status !== 'all') sp.set('status', params.status);
    const qs = sp.toString() ? `?${sp.toString()}` : '';
    return request<Recipe[]>(`/api/v1/recipes${qs}`);
  },
  getRecipe: (id: string) => request<Recipe>(`/api/v1/recipes/${id}`),
  createRecipe: (payload: any) =>
    request<Recipe>('/api/v1/recipes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  updateRecipe: (id: string, payload: any) =>
    request<Recipe>(`/api/v1/recipes/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  calculateRecipe: (payload: {
    recipe_spec: RecipeSpec;
    batch_size_ml: number;
    efficiency_pct: number;
    equipment_profile_id?: string | null;
  }) =>
    request<RecipeCalculationResult>('/api/v1/recipes/calculate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  scaleRecipe: (id: string, payload: { target_batch_size_ml: number; target_efficiency_pct?: number; equipment_profile_id?: string }) =>
    request<Recipe>(`/api/v1/recipes/${id}/scale`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteRecipe: (id: string) =>
    request<void>(`/api/v1/recipes/${id}`, { method: 'DELETE' }),
};
