import type { StudioTab } from './types';

export type Lang = 'zh-CN' | 'en';

export function detectSystemLang(): Lang {
  if (typeof navigator !== 'undefined') {
    const langs = navigator.languages?.length ? navigator.languages : [navigator.language];
    for (const l of langs) {
      if (!l) continue;
      const low = l.toLowerCase();
      if (low.startsWith('zh')) return 'zh-CN';
      if (low.startsWith('en')) return 'en';
    }
  }
  return 'en';
}

export const TAB_LABELS: Record<StudioTab, { 'zh-CN': string; en: string }> = {
  concept: { 'zh-CN': '概念 / 文生图', en: 'Concept & T2I' },
  style: { 'zh-CN': '画风迁移', en: 'Style Transfer' },
  sheet: { 'zh-CN': '角色四视图', en: 'Character Sheet' },
  edit: { 'zh-CN': '编辑 / 重绘', en: 'Edit & Inpaint' },
  pose: { 'zh-CN': '动作迁移', en: 'Pose Transfer' },
  pixel: { 'zh-CN': '像素精灵', en: 'Pixel Art' },
  upscale: { 'zh-CN': '4K / 6K 放大', en: '4K / 6K Upscale' },
  loras: { 'zh-CN': 'LoRA & 模型库', en: 'LoRA & Model Lab' },
};

export const PIPELINE_LABELS: Record<string, { 'zh-CN': string; en: string }> = {
  'moss+krea2': { 'zh-CN': 'MOSS 一采构图 + Krea 2 二采风格（推荐）', en: 'MOSS Pass 1 + Krea 2 Style Pass 2 (Recommended)' },
  krea2: { 'zh-CN': 'Krea 2 Turbo 单采直出（8步极速）', en: 'Krea 2 Turbo Single-Pass (8 steps)' },
  moss: { 'zh-CN': 'MOSS-Image-SFT 单采（高遵循/长文）', en: 'MOSS-Image-SFT Single-Pass (High Adherence)' },
  zimage: { 'zh-CN': 'Z-Image-Base 单采（中文/亚洲写实脸）', en: 'Z-Image-Base Single-Pass (East-Asian Realism)' },
  'zimage+krea2': { 'zh-CN': 'Z-Image 一采 + Krea 2 4K 精修', en: 'Z-Image Pass 1 + Krea 2 4K Refine' },
  'krea2+zimage': { 'zh-CN': 'Krea 2（强风格/NSFW）+ Z-Image 脸部重绘', en: 'Krea 2 (Style/NSFW) + Z-Image Face Refine' },
  krea2_style_ref: { 'zh-CN': 'Krea 2 官方零样本风格参考（Style Ref）', en: 'Krea 2 Official Style Reference' },
  krea2_quadview: { 'zh-CN': 'QuadView 四视图角色设定表（2000×1200）', en: 'QuadView 4-View Character Sheet (2000x1200)' },
  krea2_identity_sheet: { 'zh-CN': 'Krea 2 Identity Edit V2 转身设定表', en: 'Krea 2 Identity Edit V2 Sheet' },
  krea2_edit_v2: { 'zh-CN': 'Krea 2 Edit V2（单/双图/遮罩 · 个人非商用）', en: 'Krea 2 Edit V2 (Single/Dual/Mask · Non-Commercial)' },
  moss_edit: { 'zh-CN': 'MOSS-Image-Edit（Apache-2.0 可商用）', en: 'MOSS-Image-Edit (Apache-2.0 Commercial)' },
  krea2_inpaint: { 'zh-CN': 'Krea 2 专属局部遮罩重绘（Inpaint V2）', en: 'Krea 2 Dedicated Mask Inpaint V2' },
  zimage_pose: { 'zh-CN': 'Z-Image Fun ControlNet 2.1 动作控制', en: 'Z-Image Fun ControlNet 2.1 Pose' },
  'zimage_pose+krea2': { 'zh-CN': 'Z-Image 动作控制 + Krea 2 二采风格化', en: 'Z-Image Pose + Krea 2 Style Pass' },
  moss_depth: { 'zh-CN': 'MOSS Color/Depth Control 结构控制', en: 'MOSS Color/Depth Control' },
  krea2_pixel: { 'zh-CN': 'Krea 2 像素 LoRA + 确定性色板量化', en: 'Krea 2 Pixel LoRA + Deterministic Quantize' },
  sr4x_krea2_4k: { 'zh-CN': '4x SR + 分块 VAE + Krea 2 三步 4K 精修', en: '4x SR + Tiled VAE + Krea 2 3-Step 4K' },
  krea2_dual_15x: { 'zh-CN': 'Krea 2 双采 bislerp 1.5x + MKL 校色', en: 'Krea 2 Dual-Pass bislerp 1.5x + MKL ColorMatch' },
  usdu_4k: { 'zh-CN': 'Ultimate SD Upscale 低显存分块 4K', en: 'Ultimate SD Upscale Low-VRAM Tiled 4K' },
};

const STRINGS: Record<string, { 'zh-CN': string; en: string }> = {
  newProject: { 'zh-CN': '新建项目', en: 'New Project' },
  trySamples: { 'zh-CN': '零 GPU 体验示例', en: 'Zero-GPU Samples' },
  generate: { 'zh-CN': '执行生成', en: 'Generate' },
  running: { 'zh-CN': '推理处理中...', en: 'Running...' },
  dryCompile: { 'zh-CN': '干跑编译检查', en: 'Dry-Run Compile' },
  promptEn: { 'zh-CN': '英文提示词（Krea 2 轨）', en: 'English Prompt (Krea 2 Track)' },
  promptZh: { 'zh-CN': '中文提示词（MOSS / Z-Image 轨，可选）', en: 'Chinese Prompt (MOSS / Z-Image Track)' },
  stylePicker: { 'zh-CN': '浏览 397 种风格库', en: 'Browse 397 Styles' },
  clearStyle: { 'zh-CN': '清除风格', en: 'Clear' },
  pipeline: { 'zh-CN': '执行管线', en: 'Pipeline' },
  aspect: { 'zh-CN': '画幅比例', en: 'Aspect' },
  seed: { 'zh-CN': '随机种子', en: 'Seed' },
  nsfwToggle: { 'zh-CN': 'NSFW / Heretic 解锁模式', en: 'NSFW / Heretic Mode' },
  chainTitle: { 'zh-CN': '一键送往下一站（记录血缘）', en: 'One-Click Pipeline Chain' },
  exportPng: { 'zh-CN': '导出 PNG', en: 'Export PNG' },
  history: { 'zh-CN': '生成历史与血缘', en: 'Artifact Lineage' },
  noProjectHint: { 'zh-CN': '请先选择左侧零 GPU 示例或新建项目开始创作', en: 'Pick a Zero-GPU Sample or create a New Project to begin' },
  importImage: { 'zh-CN': '导入参考图', en: 'Import Image' },
  importImageB: { 'zh-CN': '导入第二张图（双图换装）', en: 'Import Image B (Dual Edit)' },
  saveMask: { 'zh-CN': '应用遮罩', en: 'Apply Mask' },
  clearMask: { 'zh-CN': '清空遮罩', en: 'Clear Mask' },
  viewOutput: { 'zh-CN': '成品预览', en: 'Preview' },
  viewCompare: { 'zh-CN': 'A/B 卷帘对比', en: 'A/B Compare' },
  viewMask: { 'zh-CN': '遮罩画笔', en: 'Mask Brush' },
  viewPanels: { 'zh-CN': '四视图切片', en: '4-View Panels' },
  viewGraph: { 'zh-CN': 'ComfyUI 图检查', en: 'Compiled Graph' },
  comfyStudio: { 'zh-CN': 'Studio 模式', en: 'Studio Mode' },
  comfyNative: { 'zh-CN': '原生 ComfyUI', en: 'Native ComfyUI' },
  appSubtitle: { 'zh-CN': '安静制图机', en: 'Image & style workshop' },
  close: { 'zh-CN': '关闭', en: 'Close' },
  aboutOpen: { 'zh-CN': '关于 The Silent Cartographer', en: 'About The Silent Cartographer' },
  aboutSubtitle: { 'zh-CN': 'SG-05 安静制图机 · 本地图像与风格逆向工坊', en: 'SG-05 local image and style-reverse workshop for games and concept art' },
  aboutEngine: { 'zh-CN': '底层为本地图像模型：Krea 2、MOSS-Image、Z-Image，可两段联合渲染', en: 'Runs local image models: Krea 2, MOSS-Image and Z-Image, alone or in two-pass renders' },
  aboutArchive: {
    'zh-CN': '从黑玻璃废墟里放飞的倾转涵道侦察机，没有屏幕，也不出声。机鼻下的球形云台向地面投出钴蓝扇形激光，把地形一条条画成等高线；机背三枚引擎核心筒轮流供能，换一种画风也不用换一台机器。',
    en: 'A tilt-duct scout launched from the black-glass ruins, with no screen and no sound. The ball turret under its nose fans cobalt laser across the ground and draws the terrain as contour lines; three engine cores along its back take turns, so a new style needs no new machine.',
  },
  aboutSuite: { 'zh-CN': 'SlassGear 六机', en: 'The six SlassGear units' },
  loadingTitle: { 'zh-CN': '正在插入卡带…', en: 'Inserting the cartridge…' },
  loadingDetail: { 'zh-CN': '启动本地后台服务', en: 'Starting the local background service' },
  failedTitle: { 'zh-CN': '后台服务没有启动', en: 'The background service did not start' },
  retry: { 'zh-CN': '重试', en: 'Retry' },
  themeLight: { 'zh-CN': '浅色主题', en: 'Light theme' },
  themeDark: { 'zh-CN': '深色主题', en: 'Dark theme' },
  themeSlassgear: { 'zh-CN': 'SlassGear 暗色主题', en: 'SlassGear dark theme' },
};

export function t(key: string, lang: Lang): string {
  return STRINGS[key]?.[lang] ?? key;
}
