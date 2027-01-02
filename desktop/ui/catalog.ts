import type { Impact, SettingSpec } from '@/components/advanced-settings';
import type { ArtifactRecord, SelectedLoraEntry, StudioTab, StyleItem } from './types';

export type Mode = Exclude<StudioTab, 'loras' | 'reverse'>;

export const MODE_GROUPS: Array<{ id: 'create' | 'refine'; modes: Mode[] }> = [
  // Pixel art draws from the description alone (the backend never reads a picture for it), so it is a way to create.
  { id: 'create', modes: ['concept', 'style', 'sheet', 'pose', 'pixel', 'ui'] },
  { id: 'refine', modes: ['edit', 'upscale'] },
];
export const MODES: Mode[] = MODE_GROUPS.flatMap(group => group.modes);
export const isMode = (value: string): value is Mode => (MODES as string[]).includes(value);

/** 'required': cannot run without a picture. 'optional': uses one when given. */
export function sourceUse(mode: Mode, pipeline: string): 'required' | 'optional' | 'none' {
  if (mode === 'concept' || mode === 'pixel' || (mode === 'style' && pipeline !== 'krea2_style_ref')) return 'none';
  if (mode === 'ui') return pipeline === 'ui_icons' ? 'none' : 'optional';
  return pipeline === 'krea2_dual_15x' ? 'optional' : 'required';
}
/** Modes where a picture dropped on the tab becomes the picture to work on. */
export const TAKES_IMAGE: Mode[] = ['style', 'sheet', 'pose', 'ui', 'edit', 'upscale'];
export const usesSecondSource = (mode: Mode, pipeline: string) => mode === 'edit' && pipeline !== 'krea2_inpaint' && pipeline !== 'anima_inpaint';
export const usesChineseTrack = (pipeline: string) => /moss|zimage/.test(pipeline);
export const usesEnglishTrack = (pipeline: string) => !['moss', 'zimage', 'moss_edit', 'moss_depth', 'zimage_pose', 'ui_screen', 'ui_kit'].includes(pipeline);
/** The backend writes a fixed instruction for sheets, and an upscale can follow the picture alone. */
export const needsPrompt = (mode: Mode) => mode !== 'sheet' && mode !== 'upscale';

export const KIT_PARTS = ['panel', 'title', 'button', 'tab', 'slot', 'close', 'bar'];
/** One icon per line; the other UI products are described in one text. */
export const iconLines = (form: Form) => textLines(String(form.values['ui.ui_items'] ?? ''));

const FAMILIES = ['krea2', 'moss', 'zimage', 'anima'];
/** A file whose keys were not recognised is tried as Krea 2, as the A/B test does. */
export const familyOf = (lora: { family?: string }) => (FAMILIES.includes(lora.family ?? '') ? lora.family! : 'krea2');

/** Model families whose LoRAs the chosen pipeline really loads. */
export function loraFamilies(mode: Mode, pipeline: string): string[] {
  if (pipeline === 'moss_edit' || pipeline === 'moss_depth') return ['moss'];
  if (pipeline === 'anima' || pipeline === 'anima_pose' || pipeline === 'anima_inpaint') return ['anima'];
  if (mode === 'ui') return pipeline === 'ui_icons' ? ['krea2', 'moss'] : ['moss'];
  if (mode === 'concept' || mode === 'pose') return ['krea2', 'moss', 'zimage', 'anima'].filter(family => pipeline.includes(family));
  return ['krea2'];
}

interface SettingDef {
  scope: Mode | 'shared';
  param: string;
  group?: string;
  impacts: Impact[];
  keywords: string;
  /** One default, or one per pipeline when the backend's differs; then only those pipelines use the setting. */
  value?: unknown;
  perPipeline?: Record<string, unknown>;
  appliesTo?: (mode: Mode, pipeline: string) => boolean;
}

const DEFS: SettingDef[] = [
  ...MODES.map((scope): SettingDef => ({
    scope, param: 'pipeline', impacts: ['style', 'speed'], keywords: 'model 模型 管线 方式 method license 许可 商用 commercial moss krea z-image',
  })),
  { scope: 'concept', param: 'aspect', value: '1:1', impacts: ['framing'], keywords: 'ratio size 比例 尺寸 横版 竖版' },
  { scope: 'style', param: 'aspect', value: '1:1', impacts: ['framing'], keywords: 'ratio size 比例 尺寸 横版 竖版' },
  { scope: 'pose', param: 'aspect', value: '1:1', impacts: ['framing'], keywords: 'ratio size 比例 尺寸 横版 竖版' },
  { scope: 'concept', param: 'fast_8step', perPipeline: { 'moss+krea2': false, moss: false, zimage: false, 'zimage+krea2': false, anima: false }, impacts: ['speed', 'quality'], keywords: 'steps dmd turbo 加速 步数 快 anima' },
  { scope: 'concept', param: 'full_image_polish', group: 'style', perPipeline: { 'krea2+zimage': false }, impacts: ['quality', 'style'], keywords: 'anti plastic skin polish zimage 去塑料感 全图 低重绘 精修' },
  { scope: 'pose', param: 'fast_8step', perPipeline: { moss_depth: false, anima_pose: false }, impacts: ['speed', 'quality'], keywords: 'steps dmd turbo 加速 步数 快' },
  { scope: 'edit', param: 'fast_8step', perPipeline: { moss_edit: false, anima_inpaint: false }, impacts: ['speed', 'quality'], keywords: 'steps dmd turbo 加速 步数 快' },
  { scope: 'pixel', param: 'pixel_grid', value: 64, impacts: ['size'], keywords: 'sprite resolution 分辨率 网格 格数' },
  { scope: 'pixel', param: 'remove_bg', value: true, impacts: ['edges'], keywords: 'transparent alpha cutout 透明 抠图 去背景' },
  { scope: 'ui', param: 'ui_items', value: '', appliesTo: (_mode, pipeline) => pipeline === 'ui_icons', impacts: ['text'], keywords: 'icon item list 图标 物品 清单 道具' },
  { scope: 'ui', param: 'ui_look', value: 'painted', appliesTo: (_mode, pipeline) => pipeline !== 'ui_icons', impacts: ['style'], keywords: 'pixel painted retro 像素 手绘 复古 画风' },
  { scope: 'ui', param: 'aspect', perPipeline: { ui_screen: '3:2' }, impacts: ['framing'], keywords: 'ratio size 比例 尺寸 横版 竖版' },
  { scope: 'ui', param: 'pixel_grid', perPipeline: { ui_icons: 64 }, impacts: ['size'], keywords: 'sprite resolution 分辨率 网格 格数' },
  { scope: 'upscale', param: 'scale_by', perPipeline: { krea2_dual_15x: 1.5, usdu_4k: 2 }, impacts: ['size', 'speed'], keywords: 'resolution 4k 6k 分辨率 倍数' },
  { scope: 'upscale', param: 'target_mp', perPipeline: { sr4x_krea2_4k: 12 }, impacts: ['size', 'speed'], keywords: 'megapixels resolution 4k 6k 分辨率 像素' },

  { scope: 'edit', param: 'edit_kind', group: 'reference', perPipeline: { krea2_edit_v2: 'identity' }, impacts: ['likeness'], keywords: 'identity general face 人脸 身份 通用' },
  { scope: 'edit', param: 'ref_boost', group: 'reference', perPipeline: { krea2_edit_v2: 4, krea2_inpaint: 1.2 }, impacts: ['likeness'], keywords: 'reference strength 参考 相似 强度' },
  { scope: 'edit', param: 'ref_boost_a', group: 'reference', perPipeline: { krea2_edit_v2: 1 }, impacts: ['likeness'], keywords: 'reference strength first image 参考 图A 强度' },
  { scope: 'edit', param: 'grounding_px', group: 'reference', perPipeline: { krea2_edit_v2: 1024, krea2_inpaint: 1024 }, impacts: ['likeness'], keywords: 'reference detail 参考 细节 理解' },
  { scope: 'sheet', param: 'ref_boost', group: 'reference', value: 1.2, impacts: ['likeness'], keywords: 'reference strength 参考 相似 强度' },
  { scope: 'sheet', param: 'grounding_px', group: 'reference', value: 0, impacts: ['likeness', 'framing'], keywords: 'reference background 参考 背景' },
  { scope: 'pose', param: 'control_strength', group: 'control', perPipeline: { zimage_pose: 0.75, 'zimage_pose+krea2': 0.75, moss_depth: 0.85, anima_pose: 0.85 }, impacts: ['framing'], keywords: 'controlnet pose depth lllite 动作 骨架 深度 控制' },
  { scope: 'pixel', param: 'max_colors', group: 'palette', value: 32, impacts: ['color'], keywords: 'palette quantize 调色板 颜色 色数' },
  { scope: 'ui', param: 'ui_parts', group: 'parts', perPipeline: { ui_kit: KIT_PARTS }, impacts: ['speed'], keywords: 'panel button tab slot frame 面板 按钮 页签 物品格 部件 切件 边框' },
  { scope: 'ui', param: 'max_colors', group: 'palette', perPipeline: { ui_icons: 32 }, impacts: ['color'], keywords: 'palette quantize 调色板 颜色 色数' },
  { scope: 'concept', param: 'scale_by', group: 'size', perPipeline: { 'moss+krea2': 2 }, impacts: ['size', 'speed'], keywords: 'resolution upscale 分辨率 放大 倍数' },
  { scope: 'concept', param: 'target_mp', group: 'size', perPipeline: { 'zimage+krea2': 12 }, impacts: ['size', 'speed'], keywords: 'megapixels resolution 4k 分辨率 像素' },
  { scope: 'style', param: 'scale_by', group: 'size', perPipeline: { 'moss+krea2': 1.5 }, impacts: ['size', 'speed'], keywords: 'resolution upscale 分辨率 放大 倍数' },
  { scope: 'sheet', param: 'aspect', group: 'size', value: 'sheet', impacts: ['framing'], keywords: 'ratio size 比例 尺寸' },
  { scope: 'edit', param: 'aspect', group: 'size', value: '1:1', impacts: ['framing'], keywords: 'ratio size 比例 尺寸' },
  { scope: 'upscale', param: 'aspect', group: 'size', value: '1:1', appliesTo: (_mode, pipeline) => pipeline === 'krea2_dual_15x', impacts: ['framing'], keywords: 'ratio size 比例 尺寸' },

  ...(['concept', 'style', 'pose'] as const).map((scope): SettingDef => ({
    scope, param: 'prompt_zh', group: 'text', value: '', appliesTo: (_mode, pipeline) => usesChineseTrack(pipeline) && usesEnglishTrack(pipeline), impacts: ['text'], keywords: 'chinese english bilingual prompt 中文 英文 双语 提示词',
  })),
  { scope: 'shared', param: 'loras', group: 'lora', value: [], appliesTo: (mode, pipeline) => loraFamilies(mode, pipeline).length > 0, impacts: ['style'], keywords: 'lora style weight stack 画风 叠加 强度 触发词' },
  { scope: 'shared', param: 'seed', group: 'repeat', value: 42, impacts: ['repeat'], keywords: 'random 随机 种子' },
  { scope: 'shared', param: 'nsfw', group: 'content', value: false, appliesTo: (_mode, pipeline) => /krea2|moss|usdu/.test(pipeline) && pipeline !== 'moss_edit', impacts: ['content'], keywords: 'heretic uncensored adult 成人 解锁' },
  { scope: 'shared', param: 'compile', group: 'debug', impacts: [], keywords: 'graph json comfyui dry run 流程图 编译 检查 调试 节点' },
];

export interface Setting extends SettingSpec {
  param: string;
  applies: boolean;
  /** Where the value is kept. Settings with a default per pipeline remember one value per pipeline. */
  key: string;
  /** Pipelines of the mode that do use it, when the chosen one does not. */
  usedBy: string[];
}

function build(def: SettingDef, mode: Mode, pipeline: string, pipelines: string[]): Setting {
  const appliesWith = (name: string) => (def.perPipeline ? name in def.perPipeline : def.appliesTo ? def.appliesTo(mode, name) : true);
  const applies = appliesWith(pipeline);
  const id = `${def.scope}.${def.param}`;
  return {
    id,
    scope: def.scope,
    param: def.param,
    raw: def.param,
    group: def.group,
    labelKey: `set.${def.param}`,
    hintKey: def.scope === 'sheet' && def.param === 'grounding_px' ? 'set.grounding_px.sheetHint' : `set.${def.param}.hint`,
    impacts: def.impacts,
    keywords: def.keywords,
    defaultValue: def.param === 'pipeline' ? pipelines[0] : def.perPipeline ? def.perPipeline[pipeline] : def.value,
    applies,
    key: def.perPipeline ? `${id}@${pipeline}` : id,
    usedBy: applies ? [] : pipelines.filter(appliesWith),
  };
}

/** Everything a mode shows with this pipeline, shared settings included. */
export function settingsFor(mode: Mode, pipeline: string, pipelines: string[]): Setting[] {
  return DEFS.filter(def => def.scope === mode || def.scope === 'shared')
    .map(def => build(def, mode, pipeline, pipelines))
    .filter(setting => setting.applies);
}

/** Every setting of every mode, for the finder. Shared ones are judged by the mode on screen. */
export function allSettings(current: Mode, pipelineOf: (mode: Mode) => string, pipelines: Record<string, string[]>): Setting[] {
  return DEFS.map(def => {
    const mode = def.scope === 'shared' ? current : def.scope;
    return build(def, mode, pipelineOf(mode), pipelines[mode] ?? []);
  });
}

export interface PictureRef {
  path: string;
  /** The picture's record in this project. */
  id?: string;
}

type PromptKey = Mode | 'ui_icons';
/** Icons keep their own words: the description of a screen would draw its frame around every icon. */
export const promptKey = (mode: Mode, pipeline: string): PromptKey => (pipeline === 'ui_icons' ? 'ui_icons' : mode);

/** What the person has chosen in one project. A setting that is absent stands at its default. */
export interface Form {
  values: Record<string, unknown>;
  prompts: Partial<Record<PromptKey, string>>;
  style: StyleItem | null;
  presetId?: string | null;
  visualBlocks?: string[];
  autoRoute?: boolean;
  sourceB: PictureRef | null;
  /** The brushed area belongs to one picture; it never applies to another. */
  mask: { sourceId: string; path: string; dataUrl: string } | null;
  /** Descriptions that came along with a picture, not typed by the person. */
  filled: Partial<Record<PromptKey, string>>;
  batch: boolean;
  batchText: string;
}

export const EMPTY_FORM: Form = { values: {}, prompts: {}, style: null, presetId: null, visualBlocks: [], autoRoute: false, sourceB: null, mask: null, filled: {}, batch: false, batchText: '' };

export const pipelineIn = (form: Form, mode: Mode, pipelines: Record<string, string[]>) => {
  const chosen = form.values[`${mode}.pipeline`] as string | undefined;
  const available = pipelines[mode] ?? [];
  return chosen && available.includes(chosen) ? chosen : (available[0] ?? '');
};

export const valueOf = <T = unknown>(form: Form, setting: Setting): T => (setting.key in form.values ? form.values[setting.key] : setting.defaultValue) as T;

const textLines = (text: string) => text.split('\n').map(line => line.trim()).filter(Boolean);
export const batchLines = (form: Form) => textLines(form.batchText);

/** Only what this mode and pipeline use goes into the recipe; the backend's defaults cover the rest. */
export function buildRecipe(form: Form, mode: Mode, pipelines: Record<string, string[]>, source: ArtifactRecord | null): Record<string, unknown> {
  const pipeline = pipelineIn(form, mode, pipelines);
  const words = promptKey(mode, pipeline);
  const recipe: Record<string, unknown> = { mode, pipeline, prompt: form.prompts[words] ?? '', style_id: form.style?.id ?? null };
  if (form.presetId) recipe.preset_id = form.presetId;
  if (form.visualBlocks && form.visualBlocks.length > 0) recipe.visual_blocks = form.visualBlocks;
  if (form.autoRoute) recipe.auto_route = true;
  for (const setting of settingsFor(mode, pipeline, pipelines[mode] ?? [])) {
    if (setting.param !== 'compile' && setting.param !== 'pipeline') recipe[setting.param] = valueOf(form, setting);
  }
  for (const extra of ['steps', 'cfg'] as const) {
    const val = form.values[`${mode}.${extra}`];
    if (typeof val === 'number' && Number.isFinite(val)) recipe[extra] = val;
  }
  const artists = (form.values['shared.artists'] as string[] | undefined) ?? [];
  if (artists.length > 0) recipe.artists = artists;
  // What another family's LoRA would add is only its trigger words, so it stays out unless auto-routing.
  const families = loraFamilies(mode, pipeline);
  const stack = (form.values['shared.loras'] as SelectedLoraEntry[] | undefined) ?? [];
  if (recipe.loras) recipe.loras = form.autoRoute ? stack : stack.filter(lora => families.includes(lora.family));
  // Two notes for `formFromRecipe`; the backend ignores them.
  if (stack.some(lora => !families.includes(lora.family))) recipe.lora_stack = stack;
  if (recipe.prompt && recipe.prompt === form.filled[words]) recipe.prompt_from_picture = true;
  if (mode === 'sheet') {
    // A prompt would replace the backend's sheet instruction; notes are added to it.
    recipe.sheet_notes = recipe.prompt;
    recipe.prompt = '';
  }
  // One separate Chinese text would override every line of a batch.
  if (mode === 'concept' && form.batch) delete recipe.prompt_zh;
  // Empty rather than absent: the backend would fill in the project's picture.
  recipe.source_image = source && sourceUse(mode, pipeline) !== 'none' ? source.image_path : '';
  if (form.sourceB && usesSecondSource(mode, pipeline)) recipe.source_image_b = form.sourceB.path;
  if (mode === 'edit' && source && form.mask?.sourceId === source.id) recipe.mask_image = form.mask.path;
  return recipe;
}

/** The size an upscale to `target_mp` really reaches: at most 4 times the sides, and never smaller. */
export function reachableMp(target: number, source: ArtifactRecord | null): number {
  if (!source) return target;
  const now = (source.width * source.height) / 1_000_000;
  if (target <= 4) return Math.max(now, target);
  return Math.max(now, Math.min(target, now * 16));
}

/** Brings back the choices of a finished run when its project opens again. */
export function formFromRecipe(recipe: Record<string, any>, pipelines: Record<string, string[]>, artifacts: ArtifactRecord[]): Form {
  const mode = String(recipe.mode ?? '');
  if (!isMode(mode)) return EMPTY_FORM;
  const values: Record<string, unknown> = {};
  const available = pipelines[mode] ?? [];
  const pipeline = available.includes(recipe.pipeline) ? (recipe.pipeline as string) : (available[0] ?? '');
  for (const setting of settingsFor(mode, pipeline, available)) {
    const saved = setting.param === 'pipeline' ? pipeline : recipe[setting.param];
    if (saved !== undefined && saved !== null && JSON.stringify(saved) !== JSON.stringify(setting.defaultValue)) values[setting.key] = saved;
  }
  for (const extra of ['steps', 'cfg'] as const) {
    if (typeof recipe[extra] === 'number' && Number.isFinite(recipe[extra])) values[`${mode}.${extra}`] = recipe[extra];
  }
  if (Array.isArray(recipe.artists) && recipe.artists.length > 0) {
    values['shared.artists'] = recipe.artists.map(String).filter(Boolean);
  }
  const stack = (recipe.lora_stack ?? recipe.loras ?? []) as SelectedLoraEntry[];
  if (stack.length > 0) values['shared.loras'] = stack.map(lora => ({ ...lora, family: familyOf(lora) }));
  const styled = recipe.style_id && artifacts.find(a => a.compiled?.compiled_prompt?.style?.id === recipe.style_id);
  // A pipeline with only the Chinese track ran on the separate Chinese text when there was one.
  // A sheet's own prompt is a whole instruction, not notes; the app adds the standard one itself.
  const prompt = mode === 'sheet' ? (recipe.sheet_notes ?? '') : (!usesEnglishTrack(pipeline) && recipe.prompt_zh) || recipe.prompt || '';
  const secondPath = recipe.source_image_b as string | undefined;
  return {
    ...EMPTY_FORM,
    values,
    prompts: { [promptKey(mode, pipeline)]: String(prompt) },
    filled: recipe.prompt_from_picture ? { [promptKey(mode, pipeline)]: String(prompt) } : {},
    batch: Array.isArray(recipe.batch_prompts),
    batchText: Array.isArray(recipe.batch_prompts) ? recipe.batch_prompts.join('\n') : '',
    style: styled ? styled.compiled.compiled_prompt.style : null,
    presetId: recipe.preset_id ? String(recipe.preset_id) : null,
    visualBlocks: Array.isArray(recipe.visual_blocks) ? recipe.visual_blocks.map(String) : [],
    autoRoute: Boolean(recipe.auto_route),
    sourceB: secondPath ? { path: secondPath, id: artifacts.find(a => a.image_path === secondPath)?.id } : null,
  };
}

export function loraEntry(lora: { filename: string; display_name?: string; recommended_strength?: number; trigger_word?: string; family?: string; base_variant?: string }): SelectedLoraEntry {
  return {
    filename: lora.filename,
    display_name: lora.display_name || lora.filename,
    strength: lora.recommended_strength ?? 0.85,
    trigger_word: lora.trigger_word || '',
    family: familyOf(lora),
    base_variant: lora.base_variant || 'default',
  };
}
