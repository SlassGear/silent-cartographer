import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  CircleAlert,
  Sparkles,
  Wrench,
  X,
} from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import type { Lang } from './i18n';
import type { ArtifactRecord, QaFixAction, QaRemediation } from './types';

export interface QaDrawerProps {
  lang: Lang;
  qa: ArtifactRecord['qa'];
  open: boolean;
  onClose: () => void;
  onApplyFix?: (fix: QaFixAction) => void;
}

const DOMAIN_LABELS: Record<string, { 'zh-CN': string; en: string }> = {
  concept_style: { 'zh-CN': '概念图与风格', en: 'Concept & Style' },
  pixel_art: { 'zh-CN': '像素艺术', en: 'Pixel Art' },
  character_sheet: { 'zh-CN': '角色设定图', en: 'Character Sheet' },
  edit_inpaint: { 'zh-CN': '局部编辑与重绘', en: 'Edit & Inpaint' },
  ui_kit: { 'zh-CN': '游戏 UI 切件', en: 'Game UI Kit' },
  upscale: { 'zh-CN': '高清放大', en: 'Upscale' },
};

const BREAKDOWN_LABELS: Record<string, { 'zh-CN': string; en: string }> = {
  technical_hygiene: { 'zh-CN': '技术规范与清晰度', en: 'Technical Hygiene' },
  tonal_and_visual: { 'zh-CN': '影调与色彩表现', en: 'Tonal & Visual' },
  domain_structure: { 'zh-CN': '领域结构与规范', en: 'Domain Structure' },
  fidelity_and_consistency: { 'zh-CN': '一致性与保真度', en: 'Fidelity & Consistency' },
  resolution: { 'zh-CN': '分辨率与清晰度', en: 'Resolution & Clarity' },
  tonal_dynamics: { 'zh-CN': '影调动态', en: 'Tonal Dynamics' },
  structure: { 'zh-CN': '构图与结构', en: 'Structure' },
  fidelity: { 'zh-CN': '忠实度', en: 'Fidelity' },
};

const METRIC_LABELS: Record<string, { 'zh-CN': string; en: string; suffix?: string }> = {
  edge_ratio: { 'zh-CN': '像素网格边缘比', en: 'Edge Ratio' },
  dirty_pct: { 'zh-CN': '杂像素比例', en: 'Dirty Pixels', suffix: '%' },
  unique_colors: { 'zh-CN': '实际色数', en: 'Unique Colors' },
  outside_mae: { 'zh-CN': '遮罩外偏移', en: 'Outside MAE' },
  inside_mae: { 'zh-CN': '遮罩内变化', en: 'Inside MAE' },
  sharpness_gain: { 'zh-CN': '清晰度增益', en: 'Sharpness Gain', suffix: '×' },
  laplacian_var: { 'zh-CN': '锐度方差', en: 'Sharpness Variance' },
  laplacian_p98: { 'zh-CN': '高分位边缘强度', en: 'Edge Strength (P98)' },
  semi_alpha_pct: { 'zh-CN': '半透明边缘占比', en: 'Semi-Alpha Ratio', suffix: '%' },
  semi_transparent_pixels: { 'zh-CN': '半透明像素数', en: 'Semi-Transparent Pixels' },
  corner_watermark_score: { 'zh-CN': '角落水印风险值', en: 'Watermark Risk' },
  silhouette_contrast: { 'zh-CN': '剪影对比度', en: 'Silhouette Contrast' },
  otsu_separation: { 'zh-CN': '前景分离度', en: 'Foreground Separation' },
  color_drift_delta_e: { 'zh-CN': '色偏 ΔE', en: 'Color Drift ΔE' },
  lab_delta_e: { 'zh-CN': '色彩差异 ΔE', en: 'Lab Color ΔE' },
  color_mean_diff: { 'zh-CN': '色均值偏移', en: 'Mean Color Diff' },
  ssim_outside: { 'zh-CN': '遮罩外保真度', en: 'Outside Fidelity' },
  detected_grid: { 'zh-CN': '检测像素格', en: 'Detected Grid', suffix: 'px' },
  grid_cell: { 'zh-CN': '像素网格单元', en: 'Grid Cell', suffix: 'px' },
  is_native_1x: { 'zh-CN': '原生 1× 像素', en: 'Native 1× Pixel' },
  nn_mae: { 'zh-CN': '近邻还原误差', en: 'Grid Roundtrip MAE' },
  alpha_coverage_pct: { 'zh-CN': '不透明覆盖率', en: 'Opaque Coverage', suffix: '%' },
  opaque_pixels: { 'zh-CN': '不透明像素数', en: 'Opaque Pixels' },
  orphan_1px_count: { 'zh-CN': '孤立噪点数', en: 'Orphan 1px Count' },
  orphan_1px_pct: { 'zh-CN': '孤立噪点占比', en: 'Orphan 1px Ratio', suffix: '%' },
  orphan_1px_ratio: { 'zh-CN': '孤立噪点比例', en: 'Orphan 1px Ratio' },
  panel_balance: { 'zh-CN': '四视图均衡度', en: 'Panel Balance' },
  panel_color_similarity: { 'zh-CN': '多视图配色一致度', en: 'Panel Color Consistency' },
  panels_present: { 'zh-CN': '检出视图数', en: 'Panels Present' },
  body_vertical_spread_pct: { 'zh-CN': '人物纵向占比', en: 'Vertical Spread', suffix: '%' },
  background_clean_pct: { 'zh-CN': '背景纯净度', en: 'Background Cleanliness', suffix: '%' },
  border_std: { 'zh-CN': '边框色差波动', en: 'Border Uniformity' },
  scale_ratio: { 'zh-CN': '实际放大倍率', en: 'Scale Factor', suffix: '×' },
  scale_factor: { 'zh-CN': '放大倍率', en: 'Scale Factor', suffix: '×' },
  megapixels: { 'zh-CN': '输出百万像素', en: 'Megapixels', suffix: ' MP' },
  tile_seam_ratio: { 'zh-CN': '分块接缝比', en: 'Tile Seam Ratio' },
  seam_gradient_ratio: { 'zh-CN': '接缝梯度比', en: 'Seam Gradient Ratio' },
  touches_edge: { 'zh-CN': '主体贴边检测', en: 'Touches Edge' },
  touches_edge_pct: { 'zh-CN': '贴边像素占比', en: 'Edge Touch Ratio', suffix: '%' },
  anima_aligned_16: { 'zh-CN': 'Anima 16px 对齐', en: 'Anima 16px Aligned' },
  aspect_ratio: { 'zh-CN': '画面宽高比', en: 'Aspect Ratio' },
  delta_pct: { 'zh-CN': '像素变化率', en: 'Pixel Delta', suffix: '%' },
  value_focus_ratio: { 'zh-CN': '明度焦点比', en: 'Value Focus Ratio' },
  highlight_clip_pct: { 'zh-CN': '高光溢出占比', en: 'Highlight Clip', suffix: '%' },
  shadow_clip_pct: { 'zh-CN': '暗部死黑占比', en: 'Shadow Clip', suffix: '%' },
  rgb_std: { 'zh-CN': '色调标准差', en: 'Tonal Std Dev' },
};

const PRIORITY_METRICS = [
  'edge_ratio',
  'dirty_pct',
  'unique_colors',
  'outside_mae',
  'sharpness_gain',
  'laplacian_var',
  'semi_alpha_pct',
  'color_drift_delta_e',
  'silhouette_contrast',
  'corner_watermark_score',
  'detected_grid',
  'scale_ratio',
];

function inferGrade(qa: ArtifactRecord['qa']): string {
  if (qa.grade) return String(qa.grade).toUpperCase();
  const score = qa.total_score ?? 100;
  if (qa.passed === false) return 'C';
  if (score >= 95) return 'S';
  if (score >= 90) return 'A';
  if (score >= 85) return 'B';
  return 'C';
}

function gradeTone(grade: string): string {
  switch (grade) {
    case 'S':
      return 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/40';
    case 'A':
      return 'bg-blue-500/15 text-blue-700 dark:text-blue-300 border-blue-500/40';
    case 'B':
      return 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/40';
    default:
      return 'bg-destructive/15 text-destructive border-destructive/40';
  }
}

interface NormalizedIssue {
  key: string;
  message: string;
  deduction?: number;
}

interface NormalizedFixItem {
  id: string;
  severity: string;
  title: string;
  detail?: string;
  fixAction?: QaFixAction;
}

const ISSUE_CODE_ZH: Record<string, string> = {
  image_too_small: '输出尺寸过小',
  resolution_mismatch: '输出分辨率与预期不符',
  small_image: '画面尺寸偏小',
  blank_or_flat_image: '画面对比度过低或接近纯色',
  low_tonal_contrast: '影调对比度偏弱',
  severe_highlight_clipping: '高光严重过曝溢出',
  highlight_clipping: '局部高光略有过曝',
  severe_shadow_clipping: '暗部严重死黑欠曝',
  shadow_clipping: '局部暗部略显死黑',
  severe_blur: '画面明显模糊失焦',
  soft_blur: '画面清晰度偏软',
  corner_watermark_anomaly: '画面角落疑似存在签名或水印异常',
  weak_thumbnail_silhouette: '缩略图主体剪影区分度偏弱',
  scattered_value_focus: '明暗视觉焦点较分散',
  low_style_transfer_delta: '风格迁移变化幅度偏小',
  color_drift_vs_reference: '与参考图相比存在明显色偏',
  anima_resolution_unaligned: 'Anima 分辨率未按 16 像素对齐',
  empty_pixel_sprite: '像素精灵有效不透明区域为空',
  pixel_semi_alpha: '像素边缘存在半透明杂像素',
  pixel_palette_overflow: '像素色数严重超出调色板上限',
  pixel_palette_exceeded: '像素色数超出调色板限制',
  pixel_fake_grid: '未形成严格原生像素网格（疑似伪像素）',
  pixel_semi_aligned_grid: '像素网格对齐度欠佳',
  pixel_high_dirty_pct: '杂像素比例过高',
  pixel_moderate_dirty_pct: '存在一定比例的杂像素',
  pixel_high_nn_mae: '近邻缩放还原误差较高',
  pixel_moderate_nn_mae: '近邻缩放存在轻度还原误差',
  pixel_touches_edge: '像素主体贴近画布边缘（可能裁切）',
  pixel_minor_edge_touch: '像素主体轻微触及画布边缘',
  pixel_orphan_noise: '存在较多孤立 1px 噪点',
  pixel_minor_orphans: '存在少量孤立 1px 噪点',
  sheet_narrow_aspect: '设定表宽高比过窄，不利于多视图排布',
  sheet_background_leak: '角色设定表背景杂乱或带入多余场景',
  sheet_background_tint: '设定表背景底色不够纯净',
  sheet_missing_panel: '角色四视图缺少部分角度画面',
  sheet_height_inconsistent: '各视角角色身高比例明显不一致',
  sheet_height_drift: '各视角角色身高存在轻微偏移',
  sheet_palette_drift: '多视图间角色配色偏移较大',
  sheet_palette_variation: '多视图间配色存在轻微波动',
  inpaint_outside_drift: '遮罩外区域发生明显非预期改动',
  inpaint_outside_mild_drift: '遮罩外区域存在轻微变化',
  inpaint_no_effect: '遮罩内区域几乎未发生变化',
  inpaint_hard_seam: '局部重绘边缘存在明显硬接缝',
  inpaint_visible_seam: '局部重绘边缘可见轻微过渡痕迹',
  edit_no_effect: '编辑结果与原图差异过小',
  edit_color_drift: '整体编辑导致明显色偏',
  ui_kit_blocking_issue: 'UI 切件存在阻塞性问题',
  ui_kit_part_warning: 'UI 切件部件存在告警',
  ui_state_alpha_mismatch: 'UI 按钮多状态透明通道尺寸不一致',
  upscale_resolution_shortfall: '放大结果未达到目标分辨率',
  upscale_scale_shortfall: '实际放大倍率低于预期',
  upscale_blur_regression: '放大后清晰度反而下降',
  upscale_weak_sharpness_gain: '放大细节清晰度增益偏弱',
  upscale_color_shift: '高清放大引入明显色偏',
  upscale_mild_color_shift: '高清放大存在轻微色彩偏移',
  upscale_tile_seam: '分块放大产生明显拼缝痕迹',
  upscale_mild_tile_seam: '分块放大存在轻微拼缝痕迹',
  unsafe_weight_extension: '不安全的模型权重格式（仅支持 .safetensors）',
  mutually_exclusive_edit_loras: '编辑类 LoRA 存在互斥冲突',
  krea2_turbo_high_cfg: 'Krea 2 极速模式下引导强度偏高',
  anima_turbo_high_cfg: 'Anima 极速模式下引导强度偏高',
  anima_high_cfg: 'Anima 模式下引导强度偏高',
  sheet_grounding_nonzero: '设定表建议将参考精细度设为 0 以防带入背景',
  lora_weight_overbake: '同族 LoRA 叠加权重过高，存在过曝风险',
  lora_weight_budget_exceeded: '同族 LoRA 叠加权重超出建议预算',
  visual_block_conflict: '所选视觉积木块存在风格冲突',
  distilled_negative_mention_trap: '蒸馏模型提示词包含否定描述，可能产生反效果',
  chinese_prompt_on_en_engine: '当前英文引擎收到中文提示词，建议改写或切换引擎',
  anima_underscore_tags: 'Anima 标签建议使用空格而非下划线',
};

const ISSUE_PATTERN_ZH: Array<[RegExp, string]> = [
  [/dimensions? too small/i, '输出尺寸过小'],
  [/resolution mismatch/i, '输出分辨率与预期不符'],
  [/unusually small/i, '画面尺寸偏小'],
  [/near-flat|blank|very low contrast/i, '画面对比度过低或接近纯色'],
  [/low tonal contrast/i, '影调对比度偏弱'],
  [/highlight clip/i, '高光区域存在过曝溢出'],
  [/shadow clip/i, '暗部区域存在死黑欠曝'],
  [/blur|soft|sharpness/i, '画面清晰度偏低或略显模糊'],
  [/watermark|corner/i, '画面角落疑似存在签名或水印异常'],
  [/silhouette/i, '缩略图主体剪影区分度偏弱'],
  [/value focus/i, '明暗视觉焦点较分散'],
  [/color drift|color shift/i, '画面与参考图存在明显色偏'],
  [/16px|multiple of 16|unaligned/i, 'Anima 分辨率未按 16 像素对齐'],
  [/semi-transparent|semi_alpha/i, '像素边缘存在半透明杂像素'],
  [/palette|unique color/i, '像素色数超出调色板上限'],
  [/pixel grid|mixels|fake grid/i, '像素网格不够规整（疑似存在混杂像素）'],
  [/dirty pixel/i, '存在较多杂像素'],
  [/touches? edge|clipped/i, '主体贴近画布边缘，可能发生裁切'],
  [/orphan/i, '存在孤立 1px 噪点'],
  [/outside mask|outside_mae/i, '遮罩外区域发生非预期改动'],
  [/inside mask|no visible effect|no effect/i, '修改区域变化幅度过小'],
  [/seam/i, '边缘或分块接缝较明显'],
  [/background leak|background tint/i, '背景不够纯净或带入了多余元素'],
  [/missing panel|turnaround/i, '角色设定表缺少部分角度视图'],
  [/height|proportion/i, '各视角人物比例不够一致'],
  [/tile seam/i, '分块放大存在接缝痕迹'],
  [/upscale|scale/i, '放大倍率或细节清晰度未达预期'],
  [/overbake|budget/i, 'LoRA 权重叠加偏高，存在过曝风险'],
];

function localizeIssueText(code: string | undefined, raw: string, lang: Lang): string {
  if (lang !== 'zh-CN') return raw;
  const trimmedCode = (code ?? '').trim();
  if (trimmedCode && ISSUE_CODE_ZH[trimmedCode]) return ISSUE_CODE_ZH[trimmedCode];
  if (ISSUE_CODE_ZH[raw.trim()]) return ISSUE_CODE_ZH[raw.trim()];
  // Already contains CJK characters — keep as-is
  if (/[\u4e00-\u9fff]/.test(raw)) return raw;
  for (const [re, zhText] of ISSUE_PATTERN_ZH) {
    if (re.test(raw)) return zhText;
  }
  return '检测到可优化的画质或规范项（详见下方指标）';
}

function normalizeIssueList(items: unknown[] | undefined, prefix: string, lang: Lang): NormalizedIssue[] {
  if (!Array.isArray(items)) return [];
  const out: NormalizedIssue[] = [];
  items.forEach((item, idx) => {
    if (typeof item === 'string') {
      const msg = item.trim();
      if (msg) out.push({ key: `${prefix}-${idx}`, message: localizeIssueText(undefined, msg, lang) });
    } else if (item && typeof item === 'object') {
      const rec = item as Record<string, unknown>;
      const code = rec.code ? String(rec.code) : undefined;
      const rawMsg = String(rec.message ?? rec.title ?? rec.code ?? '').trim();
      const deduction = typeof rec.deduction === 'number' ? rec.deduction : undefined;
      if (rawMsg) out.push({ key: code ?? `${prefix}-${idx}`, message: localizeIssueText(code, rawMsg, lang), deduction });
    }
  });
  return out;
}

function normalizeFixes(qa: ArtifactRecord['qa'], lang: Lang): { actionable: NormalizedFixItem[]; tips: string[] } {
  const actionable: NormalizedFixItem[] = [];
  const seen = new Set<string>();
  const tips: string[] = [];

  const rawQa = qa as Record<string, any>;

  const pushFix = (item: NormalizedFixItem) => {
    if (!item.id || seen.has(item.id)) return;
    seen.add(item.id);
    actionable.push(item);
  };

  if (Array.isArray(qa.remediations)) {
    qa.remediations.forEach((entry: QaRemediation | string, idx) => {
      if (typeof entry === 'string') {
        const clean = entry.trim();
        if (clean) tips.push(clean);
        return;
      }
      if (entry && typeof entry === 'object') {
        const id = entry.id || `rem-${idx}`;
        const title = lang === 'zh-CN' ? entry.title_zh || entry.title_en || id : entry.title_en || entry.title_zh || id;
        const detail = lang === 'zh-CN' ? entry.detail_zh || entry.detail_en : entry.detail_en || entry.detail_zh;
        pushFix({
          id,
          severity: entry.severity || 'warning',
          title,
          detail,
          fixAction: entry.fix_action,
        });
      }
    });
  }

  const extraFixSources: unknown[] = [
    ...(Array.isArray(rawQa.fix_actions) ? rawQa.fix_actions : []),
    ...(Array.isArray(rawQa.fatal_issues)
      ? rawQa.fatal_issues.map((x: any) => (x && typeof x === 'object' ? x.fix_action : null))
      : []),
    ...(Array.isArray(rawQa.warnings)
      ? rawQa.warnings.map((x: any) => (x && typeof x === 'object' ? x.fix_action : null))
      : []),
  ];

  extraFixSources.forEach((raw, idx) => {
    if (!raw || typeof raw !== 'object') return;
    const f = raw as Record<string, any>;
    if (!f.op) return;
    const id = String(f.id || f.issue_code || `fix-${idx}`);
    const title =
      lang === 'zh-CN'
        ? String(f.label_zh || f.title_zh || f.label_en || f.op)
        : String(f.label_en || f.title_en || f.label_zh || f.op);
    const fixAction: QaFixAction = {
      op: String(f.op),
      params: (f.params && typeof f.params === 'object' ? f.params : {}) as Record<string, any>,
    };
    pushFix({
      id,
      severity: String(f.severity || 'warning'),
      title,
      fixAction,
    });
  });

  return { actionable, tips };
}

function formatMetricValue(key: string, value: unknown): string {
  if (typeof value === 'boolean') return value ? '✓' : '—';
  if (typeof value === 'number') {
    const suffix = METRIC_LABELS[key]?.suffix ?? '';
    const formatted = Number.isInteger(value) ? String(value) : value.toFixed(2).replace(/\.?0+$/, '');
    return `${formatted}${suffix}`;
  }
  return String(value);
}

export function QaDrawer({ lang, qa, open, onClose, onApplyFix }: QaDrawerProps) {
  if (!open || !qa) return null;

  const isZh = lang === 'zh-CN';
  const grade = inferGrade(qa);
  const score = qa.total_score ?? 100;
  const passed = qa.passed ?? true;
  const domainKey = qa.analyzer_domain || 'concept_style';
  const domainLabel =
    DOMAIN_LABELS[domainKey]?.[lang] ??
    (isZh ? '通用质量检查' : 'General Quality Check');

  const breakdownEntries = Object.entries(qa.breakdown ?? qa.scores ?? {}).filter(
    ([, v]) => typeof v === 'number' && Number.isFinite(v),
  );

  const fatalIssues = normalizeIssueList(qa.fatal_issues as unknown[] | undefined, 'fatal', lang);
  const fatalMessages = new Set(fatalIssues.map(x => x.message));
  const rawWarnings =
    Array.isArray(qa.warnings) && qa.warnings.length > 0
      ? qa.warnings
      : Array.isArray(qa.issues)
        ? qa.issues
        : [];
  const warningIssues = normalizeIssueList(rawWarnings as unknown[], 'warn', lang).filter(
    w => !fatalMessages.has(w.message),
  );

  const rawMetrics = qa.metrics ?? {};
  const metricEntries = [
    ...PRIORITY_METRICS.filter(k => k in rawMetrics && rawMetrics[k] !== null && rawMetrics[k] !== undefined).map(
      k => [k, rawMetrics[k]] as const,
    ),
    ...Object.entries(rawMetrics)
      .filter(
        ([k, v]) =>
          !PRIORITY_METRICS.includes(k) &&
          v !== null &&
          v !== undefined &&
          (typeof v === 'number' || typeof v === 'boolean' || (typeof v === 'string' && v.length <= 24)),
      )
      .slice(0, 6),
  ].slice(0, 8);

  const { actionable, tips } = normalizeFixes(qa, lang);

  return (
    <section
      data-testid="qa-drawer"
      aria-label={isZh ? 'QA 质量诊断抽屉' : 'QA Diagnostic Drawer'}
      className="mx-3 mb-2 rounded-lg border border-border bg-card text-card-foreground overflow-hidden shrink-0 max-h-[46%] flex flex-col"
    >
      {/* Header */}
      <div className="flex items-center justify-between gap-2 px-3 py-2 border-b border-border bg-muted/40">
        <div className="flex items-center gap-2 min-w-0 flex-wrap">
          <span
            className={`inline-flex items-center justify-center min-w-6 h-6 px-1.5 rounded-md border text-xs font-bold tabular-nums ${gradeTone(grade)}`}
          >
            {grade}
          </span>
          <span className="text-xs font-semibold tabular-nums">
            QA {typeof score === 'number' ? Number(score.toFixed(1)) : score} / 100
          </span>
          <Badge variant="outline" className="text-[11px]">
            {domainLabel}
          </Badge>
          <span
            className={`inline-flex items-center gap-1 text-xs font-medium ${
              passed ? 'text-emerald-600 dark:text-emerald-400' : 'text-destructive'
            }`}
          >
            {passed ? <CheckCircle2 className="size-3.5" /> : <CircleAlert className="size-3.5" />}
            {passed ? (isZh ? '通过质检' : 'Passed') : isZh ? '发现待修复问题' : 'Needs Attention'}
          </span>
        </div>
        <Button
          size="icon-xs"
          variant="ghost"
          onClick={onClose}
          aria-label={isZh ? '关闭诊断抽屉' : 'Close diagnostic drawer'}
          title={isZh ? '关闭' : 'Close'}
        >
          <X className="size-3.5" />
        </Button>
      </div>

      {/* Body */}
      <div className="overflow-y-auto p-3 grid gap-3 text-xs">
        {/* Breakdown bars */}
        {breakdownEntries.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
            {breakdownEntries.map(([key, value]) => {
              const max = value > 25 ? 100 : 25;
              const pct = Math.max(0, Math.min(100, (value / max) * 100));
              const label =
                BREAKDOWN_LABELS[key]?.[lang] ??
                (isZh ? '分项得分' : key.replace(/_/g, ' '));
              const barColor =
                pct >= 85
                  ? 'bg-emerald-500'
                  : pct >= 70
                    ? 'bg-blue-500'
                    : pct >= 55
                      ? 'bg-amber-500'
                      : 'bg-destructive';
              return (
                <div key={key} className="rounded-md border border-border bg-background/60 p-2 grid gap-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] text-muted-foreground truncate">{label}</span>
                    <span className="font-semibold tabular-nums">
                      {Number(value.toFixed(1))}/{max}
                    </span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-muted overflow-hidden">
                    <div className={`h-full rounded-full transition-all ${barColor}`} style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* Fatal issues (red alert cards) */}
        {fatalIssues.length > 0 && (
          <div className="grid gap-1.5">
            <div className="font-semibold text-destructive flex items-center gap-1.5">
              <CircleAlert className="size-3.5" />
              {isZh ? `致命问题（${fatalIssues.length}）` : `Fatal Issues (${fatalIssues.length})`}
            </div>
            {fatalIssues.map(item => (
              <div
                key={item.key}
                className="rounded-md border border-destructive/40 bg-destructive/10 px-2.5 py-1.5 flex items-start justify-between gap-2 text-destructive"
              >
                <span className="leading-relaxed break-words">{item.message}</span>
                {item.deduction !== undefined && (
                  <span className="shrink-0 font-mono text-[11px] tabular-nums">-{item.deduction}</span>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Warnings / Issues (amber cards) */}
        {warningIssues.length > 0 && (
          <div className="grid gap-1.5">
            <div className="font-semibold text-amber-700 dark:text-amber-300 flex items-center gap-1.5">
              <AlertTriangle className="size-3.5" />
              {isZh ? `提示与警告（${warningIssues.length}）` : `Warnings (${warningIssues.length})`}
            </div>
            {warningIssues.map(item => (
              <div
                key={item.key}
                className="rounded-md border border-amber-500/40 bg-amber-500/10 px-2.5 py-1.5 flex items-start justify-between gap-2 text-amber-900 dark:text-amber-200"
              >
                <span className="leading-relaxed break-words">{item.message}</span>
                {item.deduction !== undefined && (
                  <span className="shrink-0 font-mono text-[11px] tabular-nums">-{item.deduction}</span>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Clean pass note when no issues */}
        {fatalIssues.length === 0 && warningIssues.length === 0 && (
          <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1.5 text-emerald-700 dark:text-emerald-300 flex items-center gap-1.5">
            <Sparkles className="size-3.5 shrink-0" />
            {isZh
              ? '未发现严重缺陷或告警，各项画质与领域指标表现良好。'
              : 'No fatal defects or warnings detected. All domain metrics look healthy.'}
          </div>
        )}

        {/* Actionable 1-click fixes */}
        {actionable.length > 0 && (
          <div className="grid gap-1.5">
            <div className="font-semibold flex items-center gap-1.5 text-foreground">
              <Wrench className="size-3.5 text-primary" />
              {isZh ? '一键修复建议' : 'One-Click Fixes'}
            </div>
            <div className="grid gap-1.5">
              {actionable.map(item => (
                <div
                  key={item.id}
                  className="rounded-md border border-border bg-background/70 px-2.5 py-2 flex items-center justify-between gap-3"
                >
                  <div className="min-w-0 grid gap-0.5">
                    <div className="font-medium text-foreground">{item.title}</div>
                    {item.detail && (
                      <div className="text-[11px] text-muted-foreground leading-snug">{item.detail}</div>
                    )}
                  </div>
                  {item.fixAction && (
                    <Button
                      size="xs"
                      variant={item.severity === 'fatal' ? 'default' : 'outline'}
                      disabled={!onApplyFix}
                      onClick={() => item.fixAction && onApplyFix?.(item.fixAction)}
                      data-testid={`qa-fix-${item.id}`}
                      className="shrink-0"
                    >
                      <Wrench className="size-3" />
                      {isZh ? '一键修复' : 'Apply Fix'}
                    </Button>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Plain remediation hints (when no structured fix covers them) */}
        {tips.length > 0 && actionable.length === 0 && (
          <div className="grid gap-1 text-muted-foreground">
            <div className="font-medium text-foreground">{isZh ? '改进建议' : 'Recommendations'}</div>
            <ul className="m-0 pl-4 grid gap-0.5">
              {tips.map((tip, i) => (
                <li key={i}>{tip}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Key metrics */}
        {metricEntries.length > 0 && (
          <div className="grid gap-1.5">
            <div className="font-semibold text-muted-foreground">
              {isZh ? '关键检测指标' : 'Key Metrics'}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
              {metricEntries.map(([key, value]) => {
                const label =
                  METRIC_LABELS[key]?.[lang] ??
                  (isZh ? '附加指标' : key.replace(/_/g, ' '));
                return (
                  <div
                    key={key}
                    className="rounded-md border border-border bg-background/50 px-2 py-1.5 flex flex-col gap-0.5 min-w-0"
                  >
                    <span className="text-[10px] text-muted-foreground truncate" title={label}>
                      {label}
                    </span>
                    <span className="font-mono text-xs font-medium tabular-nums truncate">
                      {formatMetricValue(key, value)}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
