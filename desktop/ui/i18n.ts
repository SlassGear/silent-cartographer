import type { StudioTab } from './types';

export type Lang = 'zh-CN' | 'en';

export const TAB_LABELS: Record<StudioTab, { 'zh-CN': string; en: string }> = {
  concept: { 'zh-CN': '概念 / 文生圖', en: 'Concept & T2I' },
  style: { 'zh-CN': '畫風遷移', en: 'Style Transfer' },
  sheet: { 'zh-CN': '角色四視圖', en: 'Character Sheet' },
  edit: { 'zh-CN': '編輯 / 重繪', en: 'Edit & Inpaint' },
  pose: { 'zh-CN': '動作遷移', en: 'Pose Transfer' },
  pixel: { 'zh-CN': '像素精靈', en: 'Pixel Art' },
  upscale: { 'zh-CN': '4K / 6K 放大', en: '4K / 6K Upscale' },
  loras: { 'zh-CN': 'LoRA & 模型庫', en: 'LoRA & Model Lab' },
};

export const PIPELINE_LABELS: Record<string, { 'zh-CN': string; en: string }> = {
  'moss+krea2': { 'zh-CN': 'MOSS 一採構圖 + Krea 2 二採風格（推薦）', en: 'MOSS Pass 1 + Krea 2 Style Pass 2 (Recommended)' },
  krea2: { 'zh-CN': 'Krea 2 Turbo 單採直出（8步極速）', en: 'Krea 2 Turbo Single-Pass (8 steps)' },
  moss: { 'zh-CN': 'MOSS-Image-SFT 單採（高遵循/長文）', en: 'MOSS-Image-SFT Single-Pass (High Adherence)' },
  zimage: { 'zh-CN': 'Z-Image-Base 單採（中文/亞洲寫實臉）', en: 'Z-Image-Base Single-Pass (East-Asian Realism)' },
  'zimage+krea2': { 'zh-CN': 'Z-Image 一採 + Krea 2 4K 精修', en: 'Z-Image Pass 1 + Krea 2 4K Refine' },
  'krea2+zimage': { 'zh-CN': 'Krea 2（強風格/NSFW）+ Z-Image 臉部重繪', en: 'Krea 2 (Style/NSFW) + Z-Image Face Refine' },
  krea2_style_ref: { 'zh-CN': 'Krea 2 官方零樣本風格參考（Style Ref）', en: 'Krea 2 Official Style Reference' },
  krea2_quadview: { 'zh-CN': 'QuadView 四視圖角色設定表（2000×1200）', en: 'QuadView 4-View Character Sheet (2000x1200)' },
  krea2_identity_sheet: { 'zh-CN': 'Krea 2 Identity Edit V2 轉身設定表', en: 'Krea 2 Identity Edit V2 Sheet' },
  krea2_edit_v2: { 'zh-CN': 'Krea 2 Edit V2（單/雙圖/遮罩 · 個人非商用）', en: 'Krea 2 Edit V2 (Single/Dual/Mask · Non-Commercial)' },
  moss_edit: { 'zh-CN': 'MOSS-Image-Edit（Apache-2.0 可商用）', en: 'MOSS-Image-Edit (Apache-2.0 Commercial)' },
  krea2_inpaint: { 'zh-CN': 'Krea 2 專屬局部遮罩重繪（Inpaint V2）', en: 'Krea 2 Dedicated Mask Inpaint V2' },
  zimage_pose: { 'zh-CN': 'Z-Image Fun ControlNet 2.1 動作控制', en: 'Z-Image Fun ControlNet 2.1 Pose' },
  'zimage_pose+krea2': { 'zh-CN': 'Z-Image 動作控制 + Krea 2 二採風格化', en: 'Z-Image Pose + Krea 2 Style Pass' },
  moss_depth: { 'zh-CN': 'MOSS Color/Depth Control 結構控制', en: 'MOSS Color/Depth Control' },
  krea2_pixel: { 'zh-CN': 'Krea 2 像素 LoRA + 確定性色板量化', en: 'Krea 2 Pixel LoRA + Deterministic Quantize' },
  sr4x_krea2_4k: { 'zh-CN': '4x SR + 分塊 VAE + Krea 2 三步 4K 精修', en: '4x SR + Tiled VAE + Krea 2 3-Step 4K' },
  krea2_dual_15x: { 'zh-CN': 'Krea 2 雙採 bislerp 1.5x + MKL 校色', en: 'Krea 2 Dual-Pass bislerp 1.5x + MKL ColorMatch' },
  usdu_4k: { 'zh-CN': 'Ultimate SD Upscale 低顯存分塊 4K', en: 'Ultimate SD Upscale Low-VRAM Tiled 4K' },
};

const STRINGS: Record<string, { 'zh-CN': string; en: string }> = {
  newProject: { 'zh-CN': '新建專案', en: 'New Project' },
  trySamples: { 'zh-CN': '零 GPU 體驗示例', en: 'Zero-GPU Samples' },
  generate: { 'zh-CN': '執行生成', en: 'Generate' },
  running: { 'zh-CN': '推論處理中...', en: 'Running...' },
  dryCompile: { 'zh-CN': '乾跑編譯檢查', en: 'Dry-Run Compile' },
  promptEn: { 'zh-CN': '英文提示詞（Krea 2 軌）', en: 'English Prompt (Krea 2 Track)' },
  promptZh: { 'zh-CN': '中文提示詞（MOSS / Z-Image 軌，可選）', en: 'Chinese Prompt (MOSS / Z-Image Track)' },
  stylePicker: { 'zh-CN': '瀏覽 397 種風格庫', en: 'Browse 397 Styles' },
  clearStyle: { 'zh-CN': '清除風格', en: 'Clear' },
  pipeline: { 'zh-CN': '執行管線', en: 'Pipeline' },
  aspect: { 'zh-CN': '畫幅比例', en: 'Aspect' },
  seed: { 'zh-CN': '隨機種子', en: 'Seed' },
  nsfwToggle: { 'zh-CN': 'NSFW / Heretic 解鎖模式', en: 'NSFW / Heretic Mode' },
  chainTitle: { 'zh-CN': '一鍵送往下一站（記錄血緣）', en: 'One-Click Pipeline Chain' },
  exportPng: { 'zh-CN': '匯出 PNG', en: 'Export PNG' },
  history: { 'zh-CN': '生成歷史與血緣', en: 'Artifact Lineage' },
  noProjectHint: { 'zh-CN': '請先選擇左側零 GPU 示例或新建專案開始創作', en: 'Pick a Zero-GPU Sample or create a New Project to begin' },
  importImage: { 'zh-CN': '匯入參考圖', en: 'Import Image' },
  importImageB: { 'zh-CN': '匯入第二張圖（雙圖換裝）', en: 'Import Image B (Dual Edit)' },
  saveMask: { 'zh-CN': '套用遮罩', en: 'Apply Mask' },
  clearMask: { 'zh-CN': '清空遮罩', en: 'Clear Mask' },
  viewOutput: { 'zh-CN': '成品預覽', en: 'Preview' },
  viewCompare: { 'zh-CN': 'A/B 捲簾對比', en: 'A/B Compare' },
  viewMask: { 'zh-CN': '遮罩畫筆', en: 'Mask Brush' },
  viewPanels: { 'zh-CN': '四視圖切片', en: '4-View Panels' },
  viewGraph: { 'zh-CN': 'ComfyUI 圖檢查', en: 'Compiled Graph' },
  comfyStudio: { 'zh-CN': 'Studio 模式', en: 'Studio Mode' },
  comfyNative: { 'zh-CN': '原生 ComfyUI', en: 'Native ComfyUI' },
};

export function t(key: string, lang: Lang): string {
  return STRINGS[key]?.[lang] ?? key;
}
