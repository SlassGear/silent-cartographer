export type StudioTab =
  | 'concept'
  | 'style'
  | 'sheet'
  | 'edit'
  | 'pose'
  | 'pixel'
  | 'upscale'
  | 'loras';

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
    total_score?: number;
    passed?: boolean;
    issues?: string[];
    metrics?: Record<string, any>;
  };
  extras: Record<string, any>;
  created_at: number;
}

export interface LoraRecord {
  id: string;
  filename: string;
  path: string;
  family: string;
  category: string;
  trigger_word: string;
  recommended_strength: number;
  tags: string[];
  license: string;
  nsfw: boolean;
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
  reused_count: number;
  total_bytes: number;
  models: Array<{
    id: string;
    filename: string;
    subdir: string;
    license: string;
    commercial_ok: boolean;
    nsfw: boolean;
    present: boolean;
    source: string;
    size_bytes: number;
  }>;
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
  recommended_pipeline: string;
}

export interface StudioState {
  backend_effective: string;
  comfy_alive: boolean;
  comfy_url: string;
  comfy_mode: 'studio' | 'native';
  modes: string[];
  pipelines: Record<string, string[]>;
  style_categories: Array<{ id: string; label_zh: string; label_en: string; count: number }>;
  style_count: number;
  samples: Array<{ id: string; name: string; mode: string }>;
  projects: ProjectSummary[];
  active_project: ProjectSummary | null;
  artifacts: ArtifactRecord[];
  loras: LoraRecord[];
  models: {
    primary_dir: string;
    search_dirs: string[];
    mirrors?: string[];
    not_found_on_hf?: Array<{ name: string; video_ref: string; status: string; alternative: string }>;
    groups: ModelGroupInfo[];
    hardware: { gpu_name: string; vram_mib: number; ram_gib: number; recommended_profile: string };
  };
}

export interface StudioBridge {
  call: <T = any>(method: string, params?: Record<string, any>) => Promise<T>;
  choose: (kind: 'image' | 'lora' | 'directory') => Promise<string | null>;
  saveAs: (options?: { defaultPath?: string }) => Promise<string | null>;
  reveal: (target: string) => Promise<void>;
  openExternal: (url: string) => Promise<void>;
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
