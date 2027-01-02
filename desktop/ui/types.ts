import type { Problem, Progress } from '@slassgear/libkakunouko-react';
export type StudioTab =
  | 'concept'
  | 'style'
  | 'sheet'
  | 'edit'
  | 'pose'
  | 'pixel'
  | 'ui'
  | 'upscale'
  | 'reverse'
  | 'loras';

export type LoraHubSubtab = 'library' | 'store' | 'url' | 'models';

export interface QaFixAction {
  op: string;
  params: Record<string, any>;
}

export interface QaRemediation {
  id: string;
  severity?: 'fatal' | 'warning' | 'info' | string;
  title_zh: string;
  title_en: string;
  detail_zh?: string;
  detail_en?: string;
  fix_action?: QaFixAction;
}

export interface StreamProgress {
  stage_index?: number;
  stage_total?: number;
  stage_label?: string;
  step?: number;
  max_steps?: number;
  percent?: number;
  elapsed_s?: number;
  bytes_done?: number;
  bytes_total?: number;
  stage?: string;
}

export interface ProjectSummary {
  id: string;
  name: string;
  active_mode: string;
  workspace_dir: string;
  config: Record<string, any>;
  active_source_artifact_id: string | null;
  created_at: number;
  updated_at: number;
}

export interface ArtifactRecord {
  id: string;
  project_id: string;
  parent_artifact_id: string | null;
  mode: string;
  pipeline: string;
  image_path: string;
  width: number;
  height: number;
  sha256: string;
  recipe: Record<string, any>;
  compiled: Record<string, any>;
  qa: {
    analyzer_domain?: string;
    total_score?: number;
    grade?: 'S' | 'A' | 'B' | 'C' | string;
    passed?: boolean;
    issues?: string[];
    warnings?: string[];
    fatal_issues?: string[];
    breakdown?: Record<string, number>;
    scores?: Record<string, number>;
    metrics?: Record<string, any>;
    remediations?: QaRemediation[];
  };
  extras: Record<string, any>;
  starred?: boolean;
  preset_id?: string;
  created_at: number;
}

export interface KitPart {
  file: string;
  states: Record<string, string>;
  size: [number, number];
  /** Axes it may be stretched along: 'xy', 'x', 'y' or '' for a fixed size. */
  stretch: string;
  margins: { left: number; right: number; top: number; bottom: number };
  drawn_size: [number, number];
  warnings: string[];
}

/** What a UI run made, in `extras.ui`. */
export interface UiResult {
  make: 'screen' | 'kit' | 'icons';
  look: 'painted' | 'pixel';
  /** Where the files lie that belong together; a painted screen is one picture and has none. */
  folder?: string;
  manifest?: { parts?: Record<string, KitPart>; icons?: Array<{ item: string; file: string }> };
}

export interface LoraRecord {
  id: string;
  filename: string;
  display_name?: string;
  path: string;
  family: string;
  base_variant?: string;
  category: string;
  trigger_word: string;
  recommended_strength: number;
  tags: string[];
  license: string;
  nsfw: boolean;
  favorite?: boolean;
  source_url?: string;
  repo?: string;
  compat_status?: 'ok' | 'warning' | 'unknown' | string;
  compat_note?: string;
  size_mb?: number;
  rank_hint?: string;
}

export interface SelectedLoraEntry {
  filename: string;
  display_name?: string;
  strength: number;
  trigger_word: string;
  family: string;
  base_variant?: string;
}

export interface RegistryCategory {
  id: string;
  label_zh: string;
  label_en: string;
}

export interface RegistryLoraItem {
  id: string;
  name?: string;
  name_zh?: string;
  name_en?: string;
  filename: string;
  family: string;
  base_variant?: string;
  category: string;
  source_platform: string;
  repo: string;
  file: string;
  source_url: string;
  download_url: string;
  trigger_word: string;
  recommended_strength: number;
  license: string;
  commercial_ok: boolean;
  nsfw: boolean;
  stars_hint?: string;
  size_mb?: number;
  rank_hint?: string;
  verified_delta_pct?: number;
  summary_zh?: string;
  summary_en?: string;
  tags?: string[];
  role_slot?: 'style' | 'format' | 'modifier' | string;
  pixel_grid_strict?: boolean;
  watermark_risk?: boolean | string;
  outputs_commercial_ok?: boolean;
  preview_url?: string;
  installed?: boolean;
  installed_lora_id?: string | null;
  favorite?: boolean;
}

export interface LoraRegistryPayload {
  registry_url: string;
  provider: string;
  updated_at?: string;
  source_state: 'live' | 'cached' | 'cached_offline' | 'local_seed_preview' | 'unavailable' | string;
  error?: string;
  categories: RegistryCategory[];
  count: number;
  installed_count: number;
  loras: RegistryLoraItem[];
}

export interface ResolvedLoraUrl {
  platform: string;
  repo: string;
  revision: string;
  source_url: string;
  original_url: string;
  resolved_via: string;
  files: string[];
  selected_file: string;
  filename: string;
  display_name: string;
  family: string;
  base_variant: string;
  category: string;
  trigger_word: string;
  recommended_strength: number;
  license: string;
  commercial_ok: boolean;
  nsfw: boolean;
  stars_hint: string;
  summary: string;
}

export interface QuickTestResult {
  lora: LoraRecord;
  baseline_artifact: ArtifactRecord;
  lora_artifact: ArtifactRecord;
  delta_pct: number;
  effective_shift: boolean;
  prompt_used: string;
  seed: number;
  state?: StudioState;
}

export interface ModelEntry {
  id: string;
  filename: string;
  subdir: string;
  license: string;
  commercial_ok: boolean;
  outputs_commercial_ok?: boolean;
  nsfw: boolean;
  present: boolean;
  state: string;
  size_bytes: number;
}

export interface ModelGroupInfo {
  id: string;
  label: string;
  label_zh: string;
  optional: boolean;
  nsfw: boolean;
  ready: boolean;
  installed_count: number;
  total_count: number;
  total_bytes: number;
  models: ModelEntry[];
}

export interface StrengthSweepResult {
  lora: LoraRecord;
  seed: number;
  prompt_used: string;
  items: Array<{ strength: number; artifact: ArtifactRecord }>;
}

export interface CivitaiTokenStatus {
  configured: boolean;
  source: string;
  masked: string;
}

export interface LoraBudgetReport {
  status: 'safe' | 'rich' | 'warning' | 'overbake' | string;
  family_totals: Record<string, number>;
  overbake_risk: boolean;
  balanced_loras: SelectedLoraEntry[];
}

export interface StyleItem {
  id: string;
  index: number;
  category: string;
  category_zh: string;
  category_en: string;
  label_zh: string;
  label_en: string;
  prompt_en: string;
  prompt_zh: string;
  negative_hint?: string;
  example_subject_en?: string;
  example_subject_zh?: string;
  mood_tags?: string[];
  compatible_engines?: string[];
  featured_rank?: number | null;
  paired_loras?: Array<string | { id: string; strength?: number }>;
  recommended_pipeline: string;
}

export interface PresetVariant {
  id: string;
  is_default?: boolean;
  tag: { 'zh-CN': string; en: string };
  overrides?: Record<string, any>;
}

export interface CuratedPreset {
  id: string;
  category: string;
  name: { 'zh-CN': string; en: string };
  summary: { 'zh-CN': string; en: string };
  thumbnail?: string;
  commercial_ok: boolean;
  outputs_commercial_ok?: boolean;
  weights_non_commercial?: boolean;
  nsfw: boolean;
  mode: string;
  pipeline: string;
  aspect?: string;
  style_id?: string | null;
  loras?: Array<{ slot?: string; registry_id?: string; id?: string; strength?: number }>;
  default_blocks?: string[];
  prompt_skeleton?: { en: string; 'zh-CN': string };
  example_subject?: { en: string; 'zh-CN': string };
  mood_tags?: string[];
  variants?: PresetVariant[];
}

export interface VisualBlockRail {
  id: string;
  label_zh: string;
  label_en: string;
  question_zh?: string;
  question_en?: string;
  color: string;
  max_active: number;
}

export interface VisualBlockItem {
  id: string;
  rail: string;
  track?: string;
  label_zh: string;
  label_en: string;
  hint_zh: string;
  hint_en: string;
  prompt_en: string;
  prompt_zh: string;
  anima_tags?: string[];
  swatch_colors?: string[];
  conflicts_with?: string[];
  incompatible_modes?: string[];
}

export interface CustomPresetRecord {
  id: string;
  name: string;
  category: string;
  recipe: Record<string, any>;
  created_at: number;
  updated_at: number;
}

export interface StyleReverseAnalysis {
  image_path: string;
  engine_used: string;
  vlm_available: boolean;
  vlm_profile?: string;
  width: number;
  height: number;
  aspect_ratio: string;
  palette: Array<{ hex: string; rgb: number[]; ratio: number; name_zh: string; name_en: string }>;
  color_harmony: string;
  tonal_key: string;
  mean_saturation: number;
  contrast_std: number;
  medium: string;
  is_pixel_art: boolean;
  is_anime_or_2d: boolean;
  edge_ratio: number;
  framing: string;
  style_dna: Record<string, any>;
  style_prompt_en: string;
  style_prompt_zh: string;
  subject_prompt_en: string;
  subject_prompt_zh: string;
  anima_tags: string[];
  anima_scene_en?: string;
  recommended_engine: string;
  recommended_blocks: string[];
  top_styles: Array<{ id: string; label_zh: string; label_en: string; category: string; score: number; recommended_pipeline?: string }>;
  top_presets: Array<{ id: string; name: { 'zh-CN': string; en: string }; pipeline: string; score: number }>;
  top_loras: Array<{ id: string; name_zh?: string; name_en?: string; family: string; category: string; score: number; commercial_ok?: boolean }>;
}

export interface StudioState {
  backend_effective: string;
  comfy_alive: boolean;
  comfy_url: string;
  remote_comfy_url?: string;
  runtime_ready: boolean;
  /** Files for the diagnostics. */
  logs: string[];
  comfy_mode: 'studio' | 'native';
  modes: string[];
  pipelines: Record<string, string[]>;
  style_categories: Array<{ id: string; label_zh: string; label_en: string; count: number }>;
  style_moods?: Array<{ id: string; label_zh: string; label_en: string; color?: string }>;
  style_count: number;
  preset_categories?: Array<{ id: string; label_zh: string; label_en: string; count: number }>;
  preset_moods?: Array<{ id: string; label_zh: string; label_en: string; color?: string }>;
  preset_count?: number;
  visual_blocks?: { rails: VisualBlockRail[]; blocks: VisualBlockItem[] };
  my_presets?: CustomPresetRecord[];
  civitai_token?: CivitaiTokenStatus;
  samples: Array<{ id: string; name: string; mode: string }>;
  projects: ProjectSummary[];
  active_project: ProjectSummary | null;
  artifacts: ArtifactRecord[];
  loras: LoraRecord[];
  models: {
    primary_dir: string;
    search_dirs: string[];
    not_found_on_hf: Array<{ name: string; video_ref: string; status: string; alternative: string }>;
    groups: ModelGroupInfo[];
    hardware: { gpu_name: string; vram_mib: number; ram_gib: number; recommended_profile: string };
  };
}

export interface StudioBridge {
  call: <T = any>(method: string, params?: Record<string, any>) => Promise<T>;
  kit: (call: number, method: string, params: object, onProgress: (step: Progress) => void) => Promise<{ result?: any; problem?: Problem }>;
  kitCancel: (call: number) => void;
  stream?: <T = any>(call: number, method: string, params: Record<string, any>, onProgress?: (step: StreamProgress) => void) => Promise<T>;
  streamCancel?: (call: number) => void;
  choose: (kind: 'image' | 'lora' | 'model' | 'directory') => Promise<string | null>;
  saveAs: (options?: { defaultPath?: string }) => Promise<string | null>;
  reveal: (target: string) => Promise<void>;
  openExternal: (url: string) => Promise<void>;
  openSlassgear: (pathSuffix: string) => Promise<void>;
  /** Path of a dropped file; empty when it has none (dragged out of a browser, for example). */
  getDroppedFilePath: (file: File) => string;
}

declare global {
  interface Window {
    studio: StudioBridge;
  }
}

export function assetUrl(filePath: string | null | undefined): string {
  if (!filePath) return '';
  return `studio-asset://local/?path=${encodeURIComponent(filePath)}`;
}
