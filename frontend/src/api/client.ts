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

export type RecipeYeast = RecipeSpec['yeasts'][number];
export type FermentationStep = RecipeSpec['fermentation_steps'][number];

export interface PublishedRecipeSpecs {
  og?: number | null;
  fg?: number | null;
  abv_pct?: number | null;
  ibu?: number | null;
  srm?: number | null;
  yield_text?: string;
  efficiency_pct?: number | null;
}

export interface ImportPreviewItem {
  recipe: Omit<LibraryRecipe, 'id' | 'imported_at' | 'updated_at'> & { raw_import_payload?: string | null };
  summary: RecipeCalculationResult;
  warnings: string[];
  duplicate_library_id?: string | null;
  published_specs?: PublishedRecipeSpecs | null;
  yeast_alternatives?: RecipeYeast[];
  fermentation_alternatives?: Record<string, FermentationStep[]>;
  paywall_detected?: boolean;
}

export interface LibraryRecipe {
  id: string;
  name: string;
  author: string;
  style_name: string;
  style_category: string;
  recipe_type: string;
  source_type: 'brewfather' | 'aha' | 'morebeer' | 'beerxml' | 'beerjson' | 'manual';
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
  write_up: string;
  notes: string;
  logo_url?: string | null;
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
  aha?: {
    username: string;
    password?: string;
    has_password?: boolean;
    clear_password?: boolean;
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


// --- Module 4: Batches, Multi-Batch Brew Schedule & Supplier Order Lists ---

export type BatchStatus =
  | 'scheduled'
  | 'ready_to_prep'
  | 'prepped'
  | 'brewing'
  | 'fermenting'
  | 'serving'
  | 'completed'
  | 'cancelled';

export type OrderItemStatus = 'needed' | 'ordered' | 'received' | 'cancelled';
export type ReadingSource = 'manual' | 'tilt' | 'rapt_pill' | 'ispindel' | 'home_assistant';

export interface BrewDayPlan {
  total_grain_mass_g: number;
  strike_water_ml: number;
  strike_water_temp_c: number;
  sparge_water_ml: number;
  sparge_water_temp_c: number;
  total_water_ml: number;
  pre_boil_volume_ml: number;
  pre_boil_gravity_sg: number;
  post_boil_volume_ml: number;
  fermenter_volume_ml: number;
  boil_time_min: number;
  no_sparge: boolean;
  mash_steps: Array<{
    name: string;
    target_temp_c: number;
    duration_min: number;
    is_mash_out: boolean;
  }>;
  boil_timeline: Array<{
    offset_from_end_min: number;
    stage: string;
    ingredient_name: string;
    amount: number;
    unit_kind: UnitKind;
    category: IngredientCategory;
    alpha_acid_pct?: number | null;
    temp_c?: number | null;
    notes: string;
  }>;
  pitch_temp_c: number;
  yeast_pitch: Array<{
    name: string;
    amount_count: number;
    lab: string;
    product_id: string;
    form: string;
  }>;
  fermentation_schedule: Array<{
    name: string;
    target_temp_c: number;
    duration_days: number;
  }>;
  dry_hop_additions: Array<{
    name: string;
    amount_g: number;
    day_offset?: number | null;
    alpha_acid_pct?: number | null;
  }>;
}

export interface ScheduledBatchEntry {
  id?: string | null;
  client_temp_id?: string | null;
  batch_number?: number | null;
  recipe_id?: string | null;
  recipe_name: string;
  style_name: string;
  equipment_profile_id?: string | null;
  scheduled_brew_date: string;
  schedule_order: number;
  status: BatchStatus;
  is_past: boolean;
  target_og?: number | null;
  target_abv_pct?: number | null;
  target_ibu?: number | null;
  target_color_srm?: number | null;
}

export interface ScheduleIngredientContribution {
  entry_key: string;
  recipe_id?: string | null;
  recipe_name: string;
  scheduled_brew_date: string;
  schedule_order: number;
  required_quantity: number;
  running_balance_after: number;
  causes_shortage: boolean;
}

export interface ScheduleIngredientImpact {
  key: string;
  inventory_item_id?: string | null;
  ingredient_name: string;
  category: IngredientCategory;
  unit_kind: UnitKind;
  total_required: number;
  on_hand_quantity: number;
  net_remaining: number;
  shortage_quantity: number;
  has_shortage: boolean;
  vendor_id?: string | null;
  supplier_name: string;
  supplier_url: string;
  fallback_search_url: string;
  location_text: string;
  color_lovibond?: number | null;
  alpha_acid_pct?: number | null;
  contributions: ScheduleIngredientContribution[];
}

export interface BrewScheduleResponse {
  today_local_date: string;
  current_schedule: ScheduledBatchEntry[];
  past_brews: ScheduledBatchEntry[];
  ingredient_impacts: ScheduleIngredientImpact[];
  shortage_count: number;
}

export interface BrewScheduleDraftEntry {
  id?: string | null;
  client_temp_id?: string | null;
  recipe_id: string;
  scheduled_brew_date: string;
  schedule_order: number;
  equipment_profile_id?: string | null;
}

export interface OrderSourceBatchRef {
  id: string;
  batch_number?: number | null;
  name: string;
  scheduled_brew_date?: string | null;
}

export interface OrderItem {
  id: string;
  batch_id?: string | null;
  inventory_item_id?: string | null;
  ingredient_name: string;
  category: IngredientCategory;
  quantity_needed: number;
  quantity_to_order: number;
  unit_kind: UnitKind;
  vendor_id?: string | null;
  supplier_name: string;
  supplier_url: string;
  fallback_search_url: string;
  source_batch_ids: string[];
  source_batches: OrderSourceBatchRef[];
  status: OrderItemStatus;
  ordered_at?: string | null;
  received_at?: string | null;
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface SupplierOrderGroup {
  vendor_id?: string | null;
  supplier_name: string;
  vendor_priority: number;
  website_url: string;
  items: OrderItem[];
}

export interface OrderListResponse {
  groups: SupplierOrderGroup[];
  total_items: number;
  needed_count: number;
  ordered_count: number;
  received_count: number;
}

export interface BatchIngredient {
  id: string;
  batch_id: string;
  category: IngredientCategory;
  recipe_ingredient_name: string;
  required_quantity: number;
  unit_kind: UnitKind;
  inventory_item_id?: string | null;
  inventory_item_name?: string | null;
  inventory_on_hand?: number | null;
  supplier_name: string;
  supplier_url: string;
  allocation_status: string;
  shortage_quantity: number;
  color_lovibond?: number | null;
  alpha_acid_pct?: number | null;
  stage: string;
  addition_time_min?: number | null;
  addition_temp_c?: number | null;
  location_snapshot: string;
  pulled: boolean;
  actual_pulled_quantity?: number | null;
  pulled_at?: string | null;
}

export interface FermentationReading {
  id: string;
  batch_id: string;
  recorded_at: string;
  gravity_sg?: number | null;
  temperature_c?: number | null;
  source: ReadingSource;
  notes: string;
  apparent_attenuation_pct?: number | null;
  abv_pct?: number | null;
}

export interface BatchSummary {
  id: string;
  batch_number: number;
  name: string;
  style_name: string;
  recipe_id?: string | null;
  equipment_profile_id: string;
  equipment_profile_name: string;
  status: BatchStatus;
  scheduled_brew_date?: string | null;
  schedule_order: number;
  prepped_at?: string | null;
  inventory_deducted_at?: string | null;
  brewed_at?: string | null;
  target_og?: number | null;
  target_fg?: number | null;
  target_ibu?: number | null;
  target_color_srm?: number | null;
  target_abv_pct?: number | null;
  actual_preboil_sg?: number | null;
  actual_preboil_vol_ml?: number | null;
  actual_og?: number | null;
  actual_fermenter_vol_ml?: number | null;
  actual_mash_temp_c?: number | null;
  actual_mash_ph?: number | null;
  fermenter_vessel_id?: string | null;
  fermenter_code_snapshot?: string | null;
  fermentation_started_at?: string | null;
  fermentation_ended_at?: string | null;
  target_ferm_temp_c?: number | null;
  keg_vessel_id?: string | null;
  keg_code_snapshot?: string | null;
  kegged_at?: string | null;
  actual_fg?: number | null;
  actual_abv_pct?: number | null;
  carbonation_vol_co2?: number | null;
  kicked_at?: string | null;
  brew_day_notes: string;
  tasting_notes: string;
  pulled_count: number;
  total_ingredients: number;
  created_at: string;
  updated_at: string;
}

export interface BatchDetail extends BatchSummary {
  brewing_spec: RecipeSpec;
  brew_day_plan: BrewDayPlan;
  ingredients: BatchIngredient[];
  readings: FermentationReading[];
  warnings: string[];
}

export function getLocalDateIso(d: Date = new Date()): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}


// --- Ask Carson (Antigravity Brewing Advisor Chat) ---

export type ChatFocusSource = 'recipe' | 'library';

export interface ChatContextCounts {
  recipes: number;
  inventory: number;
  library: number;
  active_batches: number;
}

export interface ChatStatus {
  available: boolean;
  binary?: string | null;
  model?: string | null;
  context_counts: ChatContextCounts;
  error?: string | null;
}

export interface ChatMessage {
  id: string;
  session_id: string;
  role: 'user' | 'assistant';
  content: string;
  context_summary?: Record<string, unknown> | null;
  created_at: string;
}

export interface ChatSessionSummary {
  id: string;
  title: string;
  agy_conversation_id?: string | null;
  focus_source?: ChatFocusSource | null;
  focus_recipe_id?: string | null;
  focus_recipe_name?: string | null;
  message_count: number;
  last_message_preview: string;
  created_at: string;
  updated_at: string;
}

export interface ChatSessionDetail extends ChatSessionSummary {
  messages: ChatMessage[];
}

export interface ChatTurnResponse {
  session: ChatSessionSummary;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
  duration_seconds?: number | null;
}

export interface ChatStreamCallbacks {
  onStart?: (data: {
    session_id: string;
    user_message: ChatMessage;
    context_summary?: Record<string, unknown>;
  }) => void;
  onDelta?: (text: string) => void;
  onDone?: (data: ChatTurnResponse) => void;
  onError?: (detail: string) => void;
}

export async function streamChatMessage(
  sessionId: string,
  payload: { content: string; focus_source?: ChatFocusSource | null; focus_recipe_id?: string | null },
  callbacks: ChatStreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`/api/v1/chat/sessions/${sessionId}/messages/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  });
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
  if (!res.body) {
    throw new Error('Streaming response body unavailable');
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const dispatchFrame = (frame: string) => {
    const lines = frame.split('\n');
    let eventName = 'message';
    const dataLines: string[] = [];
    for (const rawLine of lines) {
      const line = rawLine.replace(/\r$/, '');
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    let parsed: any;
    try {
      parsed = JSON.parse(dataLines.join('\n'));
    } catch {
      return;
    }
    if (eventName === 'start') {
      callbacks.onStart?.(parsed);
    } else if (eventName === 'delta' && typeof parsed?.text === 'string') {
      callbacks.onDelta?.(parsed.text);
    } else if (eventName === 'done') {
      callbacks.onDone?.(parsed);
    } else if (eventName === 'error') {
      callbacks.onError?.(parsed?.detail || 'Antigravity failed to respond.');
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundary = buffer.indexOf('\n\n');
    while (boundary !== -1) {
      const frame = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      if (frame.trim()) dispatchFrame(frame);
      boundary = buffer.indexOf('\n\n');
    }
  }
  if (buffer.trim()) {
    dispatchFrame(buffer);
  }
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
  convertLibraryRecipePreview: (id: string, opts?: { skipVendorSearch?: boolean }) => {
    const skip = opts?.skipVendorSearch ?? true;
    return request<RecipeConversionPreview>(
      `/api/v1/library/${id}/convert-preview?skip_vendor_search=${skip ? 'true' : 'false'}`,
      { method: 'POST' },
    );
  },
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
    request<ImportPreviewItem>('/api/v1/library/import/aha', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  importMoreBeerPdf: (payload: { url: string }) =>
    request<ImportPreviewItem>('/api/v1/library/import/morebeer-pdf', {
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
  patchRecipeMetadata: (id: string, payload: { write_up?: string; notes?: string }) =>
    request<Recipe>(`/api/v1/recipes/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  uploadRecipeLogo: (id: string, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<Recipe>(`/api/v1/recipes/${id}/logo`, {
      method: 'POST',
      body: fd,
    });
  },
  deleteRecipeLogo: (id: string) =>
    request<Recipe>(`/api/v1/recipes/${id}/logo`, {
      method: 'DELETE',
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

  // Module 4: Multi-Batch Brew Schedule
  getSchedule: (localDate: string = getLocalDateIso()) =>
    request<BrewScheduleResponse>(`/api/v1/schedule?local_date=${encodeURIComponent(localDate)}`),
  refreshSchedule: (localDate: string = getLocalDateIso()) =>
    request<BrewScheduleResponse>(`/api/v1/schedule/refresh?local_date=${encodeURIComponent(localDate)}`, {
      method: 'POST',
    }),
  previewSchedule: (payload: { local_date: string; entries: BrewScheduleDraftEntry[] }) =>
    request<BrewScheduleResponse>('/api/v1/schedule/preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  saveSchedule: (payload: { local_date: string; entries: BrewScheduleDraftEntry[] }) =>
    request<BrewScheduleResponse>('/api/v1/schedule', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  generateScheduleOrders: (localDate: string = getLocalDateIso()) =>
    request<OrderListResponse>(`/api/v1/schedule/generate-orders?local_date=${encodeURIComponent(localDate)}`, {
      method: 'POST',
    }),
  reschedulePastBrew: (batchId: string, payload: { scheduled_brew_date: string; local_date?: string }) =>
    request<BrewScheduleResponse>(`/api/v1/schedule/past/${batchId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ local_date: getLocalDateIso(), ...payload }),
    }),
  deletePastBrew: (batchId: string, localDate: string = getLocalDateIso()) =>
    request<BrewScheduleResponse>(`/api/v1/schedule/past/${batchId}?local_date=${encodeURIComponent(localDate)}`, {
      method: 'DELETE',
    }),

  // Module 4: Supplier Order List
  listOrders: (includeReceived = true) =>
    request<OrderListResponse>(`/api/v1/orders?include_received=${includeReceived}`),
  patchOrderItem: (orderId: string, payload: { quantity_to_order?: number; status?: OrderItemStatus; notes?: string; supplier_url?: string }) =>
    request<OrderListResponse>(`/api/v1/orders/${orderId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  receiveOrderItem: (orderId: string, payload: { quantity_received?: number; location_text?: string; notes?: string }) =>
    request<OrderListResponse>(`/api/v1/orders/${orderId}/receive`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteOrderItem: (orderId: string) =>
    request<OrderListResponse>(`/api/v1/orders/${orderId}`, { method: 'DELETE' }),

  // Module 4: Batches (Stages 2-5)
  listBatches: (params?: { status?: string; q?: string; include_completed?: boolean }) => {
    const sp = new URLSearchParams();
    if (params?.status && params.status !== 'all') sp.set('status', params.status);
    if (params?.q) sp.set('q', params.q);
    if (params?.include_completed !== undefined) sp.set('include_completed', String(params.include_completed));
    const qs = sp.toString() ? `?${sp.toString()}` : '';
    return request<BatchSummary[]>(`/api/v1/batches${qs}`);
  },
  createBatch: (payload: { recipe_id: string; equipment_profile_id?: string | null; scheduled_brew_date?: string; name?: string }) =>
    request<BatchDetail>('/api/v1/batches', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getBatch: (id: string) => request<BatchDetail>(`/api/v1/batches/${id}`),
  patchBatch: (id: string, payload: Record<string, any>) =>
    request<BatchDetail>(`/api/v1/batches/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteBatch: (id: string) =>
    request<void>(`/api/v1/batches/${id}`, { method: 'DELETE' }),
  pullBatchIngredient: (batchId: string, ingId: string, payload: { pulled: boolean; actual_pulled_quantity?: number | null }) =>
    request<BatchDetail>(`/api/v1/batches/${batchId}/ingredients/${ingId}/pull`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  substituteBatchIngredient: (
    batchId: string,
    ingId: string,
    payload: { inventory_item_id: string | null; actual_pulled_quantity?: number | null },
  ) =>
    request<BatchDetail>(`/api/v1/batches/${batchId}/ingredients/${ingId}/substitute`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  commitPrep: (batchId: string) =>
    request<BatchDetail>(`/api/v1/batches/${batchId}/commit-prep`, { method: 'POST' }),
  undoPrep: (batchId: string) =>
    request<BatchDetail>(`/api/v1/batches/${batchId}/undo-prep`, { method: 'POST' }),
  completeBrewDay: (
    batchId: string,
    payload: {
      brewed_at?: string;
      actual_og?: number | null;
      fermenter_vessel_id?: string | null;
      actual_preboil_sg?: number | null;
      actual_preboil_vol_ml?: number | null;
      actual_fermenter_vol_ml?: number | null;
      actual_mash_temp_c?: number | null;
      actual_mash_ph?: number | null;
      brew_day_notes?: string;
    },
  ) =>
    request<BatchDetail>(`/api/v1/batches/${batchId}/complete-brewday`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  startFermentation: (
    batchId: string,
    payload: {
      fermenter_vessel_id: string;
      fermentation_started_at?: string;
      target_ferm_temp_c?: number | null;
      actual_og?: number | null;
      actual_fermenter_vol_ml?: number | null;
      notes?: string;
    },
  ) =>
    request<BatchDetail>(`/api/v1/batches/${batchId}/start-fermentation`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  addFermentationReading: (
    batchId: string,
    payload: { recorded_at?: string; gravity_sg?: number | null; temperature_c?: number | null; source?: ReadingSource; notes?: string },
  ) =>
    request<BatchDetail>(`/api/v1/batches/${batchId}/readings`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteFermentationReading: (batchId: string, readingId: string) =>
    request<BatchDetail>(`/api/v1/batches/${batchId}/readings/${readingId}`, { method: 'DELETE' }),
  kegBatch: (
    batchId: string,
    payload: {
      keg_vessel_id: string;
      kegged_at?: string;
      actual_fg?: number | null;
      carbonation_vol_co2?: number | null;
      release_fermenter_status?: 'available' | 'cleaning';
      tap_slot?: string;
      notes?: string;
    },
  ) =>
    request<BatchDetail>(`/api/v1/batches/${batchId}/keg`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  kickBatch: (
    batchId: string,
    payload: { kicked_at?: string; release_keg_status?: 'available' | 'cleaning'; tasting_notes?: string },
  ) =>
    request<BatchDetail>(`/api/v1/batches/${batchId}/kick`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  // Ask Carson (Antigravity Brewing Advisor Chat)
  getChatStatus: () => request<ChatStatus>('/api/v1/chat/status'),
  listChatSessions: () => request<ChatSessionSummary[]>('/api/v1/chat/sessions'),
  createChatSession: (payload?: {
    title?: string;
    focus_source?: ChatFocusSource | null;
    focus_recipe_id?: string | null;
  }) =>
    request<ChatSessionDetail>('/api/v1/chat/sessions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload ?? {}),
    }),
  getChatSession: (sessionId: string) => request<ChatSessionDetail>(`/api/v1/chat/sessions/${sessionId}`),
  updateChatSession: (
    sessionId: string,
    payload: {
      title?: string;
      focus_source?: ChatFocusSource | null;
      focus_recipe_id?: string | null;
      clear_focus?: boolean;
    },
  ) =>
    request<ChatSessionSummary>(`/api/v1/chat/sessions/${sessionId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteChatSession: (sessionId: string) =>
    request<void>(`/api/v1/chat/sessions/${sessionId}`, { method: 'DELETE' }),
  sendChatMessage: (
    sessionId: string,
    payload: { content: string; focus_source?: ChatFocusSource | null; focus_recipe_id?: string | null },
  ) =>
    request<ChatTurnResponse>(`/api/v1/chat/sessions/${sessionId}/messages`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
};
