import React, { useEffect, useMemo, useState } from 'react';
import {
  Check,
  Cpu,
  FolderOpen,
  Image as ImageIcon,
  Layers,
  Loader2,
  Palette,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Upload,
  Wand2,
} from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { DropZone } from '@/components/drop-zone';
import { Input } from '@/components/ui/input';
import { ARTIFACT_DRAG } from './history';
import type { Lang } from './i18n';
import { assetUrl, type ArtifactRecord, type StyleReverseAnalysis } from './types';

export interface StyleReverseViewProps {
  lang: Lang;
  artifacts: ArtifactRecord[];
  analysis: StyleReverseAnalysis | null;
  analyzing: boolean;
  vlmProfile: string;
  onVlmProfileChange: (p: string) => void;
  onAnalyzeImage: (path: string) => Promise<void>;
  onChooseImage: () => Promise<string | null>;
  onApplyRecipe: (recipe: Record<string, any>, runNow: boolean, takes?: 1 | 2 | 4) => void;
  onApplyStyleId: (styleId: string) => void;
}

type KeepKey = 'palette' | 'medium' | 'lighting' | 'camera' | 'aspect' | 'subject';
type StrategyId = 'stay_close' | 'fresh_twist' | 'mashup';

const VLM_PROFILES: Array<{ id: string; label: Record<Lang, string>; hint: Record<Lang, string> }> = [
  {
    id: 'qwen3_vl_4b',
    label: { 'zh-CN': 'Qwen3-VL-4B 极速', en: 'Qwen3-VL-4B Fast' },
    hint: { 'zh-CN': '速度快、显存占用低，适合日常风格解析', en: 'Fast & low VRAM for everyday analysis' },
  },
  {
    id: 'qwen3_vl_8b',
    label: { 'zh-CN': 'Qwen3-VL-8B 精析', en: 'Qwen3-VL-8B Detailed' },
    hint: { 'zh-CN': '细节与构图理解更细腻', en: 'Richer detail and composition reading' },
  },
  {
    id: 'joycaption',
    label: { 'zh-CN': 'JoyCaption 艺评', en: 'JoyCaption Art Critic' },
    hint: { 'zh-CN': '偏艺术评论与插画媒介描述', en: 'Art-critic style & illustration focus' },
  },
  {
    id: 'cpu_only',
    label: { 'zh-CN': '仅 CPU 快速模式', en: 'CPU-Only Fast Mode' },
    hint: { 'zh-CN': '不占用 GPU 显存，毫秒级色彩与媒介分析', en: 'Zero GPU VRAM, instant palette & medium analysis' },
  },
];

const KEEP_ITEMS: Array<{ key: KeepKey; label: Record<Lang, string>; hint: Record<Lang, string> }> = [
  { key: 'palette', label: { 'zh-CN': '保留配色', en: 'Palette' }, hint: { 'zh-CN': '色彩体系与主辅色', en: 'Color swatches & harmony' } },
  { key: 'medium', label: { 'zh-CN': '保留媒介画风', en: 'Medium' }, hint: { 'zh-CN': '笔触、材质与渲染媒介', en: 'Brushwork & rendering medium' } },
  { key: 'lighting', label: { 'zh-CN': '保留光影明暗', en: 'Lighting' }, hint: { 'zh-CN': '影调、对比与光照氛围', en: 'Tonal key & lighting mood' } },
  { key: 'camera', label: { 'zh-CN': '保留镜头构图', en: 'Camera' }, hint: { 'zh-CN': '景别、视角与画面重心', en: 'Framing & camera angle' } },
  { key: 'aspect', label: { 'zh-CN': '保留画幅比例', en: 'Aspect' }, hint: { 'zh-CN': '沿用参考图的宽高比', en: 'Match reference aspect ratio' } },
  { key: 'subject', label: { 'zh-CN': '保留原主体', en: 'Subject' }, hint: { 'zh-CN': '保留原图中的角色或景物', en: 'Keep original subject matter' } },
];

const STRATEGIES: Array<{
  id: StrategyId;
  title: Record<Lang, string>;
  badge?: Record<Lang, string>;
  desc: Record<Lang, string>;
}> = [
  {
    id: 'stay_close',
    title: { 'zh-CN': '忠实微调', en: 'Stay Close' },
    desc: { 'zh-CN': '保留主体与画风基因，适合精修细节或延伸同系列画面。', en: 'Keep subject and style DNA closely for subtle variations.' },
  },
  {
    id: 'fresh_twist',
    title: { 'zh-CN': '借画风换主体', en: 'Fresh Twist' },
    badge: { 'zh-CN': '★ 推荐', en: '★ Recommended' },
    desc: { 'zh-CN': '完整保留配色、媒介与光影基因，替换成你指定的全新主体。', en: 'Carry over palette, medium & lighting onto a brand-new subject.' },
  },
  {
    id: 'mashup',
    title: { 'zh-CN': '锁结构换画风', en: 'Mashup' },
    desc: { 'zh-CN': '锁定原图的构图与姿态骨架，套用新的画风或 LoRA。', en: 'Lock reference structure & pose while swapping to a new style.' },
  },
];

const TARGET_ENGINES: Array<{ id: string; label: Record<Lang, string> }> = [
  { id: 'auto', label: { 'zh-CN': '自动推荐', en: 'Auto' } },
  { id: 'anima', label: { 'zh-CN': 'Anima', en: 'Anima' } },
  { id: 'krea2', label: { 'zh-CN': 'Krea 2', en: 'Krea 2' } },
  { id: 'moss+krea2', label: { 'zh-CN': 'MOSS+Krea2', en: 'MOSS+Krea2' } },
  { id: 'zimage', label: { 'zh-CN': 'Z-Image', en: 'Z-Image' } },
];

const MEDIUM_LABELS: Record<string, Record<Lang, string>> = {
  pixel_art: { 'zh-CN': '像素艺术', en: 'Pixel Art' },
  anime_cel: { 'zh-CN': '二次元赛璐璐', en: 'Anime Cel' },
  anime: { 'zh-CN': '二次元插画', en: 'Anime Illustration' },
  painterly: { 'zh-CN': '厚涂手绘', en: 'Painterly' },
  oil_painting: { 'zh-CN': '油画厚涂', en: 'Oil Painting' },
  watercolor: { 'zh-CN': '水彩手绘', en: 'Watercolor' },
  ink_lineart: { 'zh-CN': '线稿水墨', en: 'Ink Lineart' },
  photorealistic: { 'zh-CN': '写实摄影', en: 'Photorealistic' },
  photography: { 'zh-CN': '写实摄影', en: 'Photography' },
  '3d_render': { 'zh-CN': '3D 渲染', en: '3D Render' },
  vector_flat: { 'zh-CN': '扁平矢量', en: 'Flat Vector' },
  concept_art: { 'zh-CN': '游戏概念原画', en: 'Game Concept Art' },
  sketch: { 'zh-CN': '手绘素描', en: 'Sketch' },
};

const TONAL_LABELS: Record<string, Record<Lang, string>> = {
  'high-key': { 'zh-CN': '明亮高调', en: 'High Key (Bright)' },
  'low-key': { 'zh-CN': '暗调深沉', en: 'Low Key (Dark)' },
  balanced: { 'zh-CN': '均衡中调', en: 'Balanced Mid Key' },
  low_key: { 'zh-CN': '暗调深沉', en: 'Low Key (Dark)' },
  dark_moody: { 'zh-CN': '暗调氛围', en: 'Dark & Moody' },
  mid_key: { 'zh-CN': '均衡中调', en: 'Balanced Mid Key' },
  high_key: { 'zh-CN': '明亮高调', en: 'High Key (Bright)' },
  bright_airy: { 'zh-CN': '通透明亮', en: 'Bright & Airy' },
  high_contrast: { 'zh-CN': '强对比戏剧光', en: 'High Contrast' },
  dramatic: { 'zh-CN': '戏剧光影', en: 'Dramatic Lighting' },
};

const HARMONY_LABELS: Record<string, Record<Lang, string>> = {
  monochrome: { 'zh-CN': '单色系水墨/黑白', en: 'Monochrome' },
  'neon-cyber': { 'zh-CN': '霓虹赛博撞色', en: 'Neon Cyber' },
  'high-key-pastel': { 'zh-CN': '清透粉彩高调', en: 'High-Key Pastel' },
  'muted-velvet': { 'zh-CN': '低饱和丝绒柔雅', en: 'Muted Velvet' },
  'warm-gold': { 'zh-CN': '暖金流光', en: 'Warm Gold' },
  'balanced-rich': { 'zh-CN': '均衡饱满色系', en: 'Balanced Rich' },
  complementary: { 'zh-CN': '互补撞色', en: 'Complementary' },
  analogous: { 'zh-CN': '邻近和谐色', en: 'Analogous' },
  monochromatic: { 'zh-CN': '单色系渐变', en: 'Monochromatic' },
  triadic: { 'zh-CN': '三色均衡', en: 'Triadic' },
  split_complementary: { 'zh-CN': '分裂互补色', en: 'Split Complementary' },
  neutral: { 'zh-CN': '中性克制色调', en: 'Neutral' },
  warm: { 'zh-CN': '暖色主导', en: 'Warm Dominant' },
  cool: { 'zh-CN': '冷色主导', en: 'Cool Dominant' },
  vibrant: { 'zh-CN': '高饱和撞色', en: 'Vibrant' },
  muted: { 'zh-CN': '低饱和柔雅色', en: 'Muted' },
};

const FRAMING_LABELS: Record<string, Record<Lang, string>> = {
  closeup: { 'zh-CN': '特写近景', en: 'Close-Up' },
  portrait: { 'zh-CN': '人像中近景', en: 'Portrait' },
  medium: { 'zh-CN': '中景构图', en: 'Medium Shot' },
  'full-body': { 'zh-CN': '全身构图', en: 'Full Body' },
  full_body: { 'zh-CN': '全身构图', en: 'Full Body' },
  'wide-scene': { 'zh-CN': '广角大场景', en: 'Wide Scene' },
  wide: { 'zh-CN': '广角大场景', en: 'Wide Scene' },
  establishing: { 'zh-CN': '环境定场镜', en: 'Establishing Shot' },
  centered: { 'zh-CN': '居中主体构图', en: 'Centered Subject' },
  rule_of_thirds: { 'zh-CN': '三分法构图', en: 'Rule of Thirds' },
  balanced: { 'zh-CN': '均衡构图', en: 'Balanced Framing' },
};

const ENGINE_NAME_LABELS: Record<string, string> = {
  anima: 'Anima',
  anima_pose: 'Anima',
  anima_inpaint: 'Anima',
  krea2: 'Krea 2',
  'moss+krea2': 'MOSS+Krea2',
  'krea2+zimage': 'Krea 2 + Z-Image',
  moss: 'MOSS-Image',
  moss_edit: 'MOSS-Image',
  zimage: 'Z-Image',
  zimage_turbo: 'Z-Image Turbo',
  krea2_pixel: 'Krea 2',
  krea2_style_ref: 'Krea 2',
};

function defaultKeepForStrategy(strategy: StrategyId): Record<KeepKey, boolean> {
  return {
    palette: strategy !== 'mashup',
    medium: strategy !== 'mashup',
    lighting: strategy !== 'mashup',
    camera: true,
    aspect: true,
    subject: strategy === 'stay_close',
  };
}

function mapEnumLabel(map: Record<string, Record<Lang, string>>, raw: string | undefined, lang: Lang): string {
  if (!raw) return lang === 'zh-CN' ? '未检出' : 'Not detected';
  const key = raw.toLowerCase().trim();
  if (map[key]) return map[key][lang];
  return lang === 'zh-CN' ? '综合风格' : raw.replace(/_/g, ' ');
}

function formatEngineUsed(engineUsed: string | undefined, vlmAvailable: boolean, lang: Lang): string {
  const raw = (engineUsed || '').toLowerCase();
  if (raw.includes('qwen3_vl_8b') || raw.includes('8b')) return 'Qwen3-VL-8B';
  if (raw.includes('qwen3_vl') || raw.includes('4b')) return 'Qwen3-VL-4B';
  if (raw.includes('joycaption')) return 'JoyCaption';
  if (!vlmAvailable || raw.includes('cpu') || raw.includes('heuristic') || raw.includes('fallback')) {
    return lang === 'zh-CN' ? 'CPU 快速分析' : 'CPU Fast Analyzer';
  }
  return lang === 'zh-CN' ? '本地视觉分析' : engineUsed || 'Local VLM';
}

export function StyleReverseView({
  lang,
  artifacts,
  analysis,
  analyzing,
  vlmProfile,
  onVlmProfileChange,
  onAnalyzeImage,
  onChooseImage,
  onApplyRecipe,
  onApplyStyleId,
}: StyleReverseViewProps) {
  const isZh = lang === 'zh-CN';
  const [selectedPath, setSelectedPath] = useState<string>('');
  const [excludedSwatches, setExcludedSwatches] = useState<Set<string>>(new Set());
  const [strategy, setStrategy] = useState<StrategyId>('fresh_twist');
  const [keep, setKeep] = useState<Record<KeepKey, boolean>>(() => defaultKeepForStrategy('fresh_twist'));
  const [customSubject, setCustomSubject] = useState<string>('');
  const [targetEngine, setTargetEngine] = useState<string>('auto');
  const [selectedStyleId, setSelectedStyleId] = useState<string | null>(null);
  const [selectedLoraId, setSelectedLoraId] = useState<string | null>(null);
  const [compiling, setCompiling] = useState(false);
  const [compileError, setCompileError] = useState<string>('');
  const [fileOver, setFileOver] = useState(false);

  // Sync local preview & reset per-image selections when a new analysis arrives.
  useEffect(() => {
    if (!analysis) return;
    if (analysis.image_path) setSelectedPath(analysis.image_path);
    setExcludedSwatches(new Set());
    setSelectedStyleId(null);
    setSelectedLoraId(null);
    setCompileError('');
  }, [analysis?.image_path]);

  // Normalize fields across both StyleReverseAnalysis TS contract and live Python style_reverse payload.
  const normalized = useMemo(() => {
    if (!analysis) return null;
    const raw = analysis as Record<string, any>;
    const visual = (raw.visual ?? {}) as Record<string, any>;
    const pixelGrid = (visual.pixel_grid ?? {}) as Record<string, any>;
    const width = analysis.width || visual.width || 0;
    const height = analysis.height || visual.height || 0;
    const medium = analysis.medium || raw.detected_medium || '';
    const framing = analysis.framing || raw.composition || '';
    const isPixelArt = Boolean(
      analysis.is_pixel_art ?? pixelGrid.is_pixel_art ?? medium === 'pixel_art',
    );
    const edgeRatio =
      typeof analysis.edge_ratio === 'number'
        ? analysis.edge_ratio
        : typeof pixelGrid.edge_ratio === 'number'
          ? pixelGrid.edge_ratio
          : null;
    const animaTags: string[] = Array.isArray(analysis.anima_tags) && analysis.anima_tags.length > 0
      ? analysis.anima_tags
      : Array.isArray(raw.anime_tags)
        ? raw.anime_tags
        : [];
    const palette = Array.isArray(analysis.palette) ? analysis.palette.slice(0, 6) : [];
    const topStyles = Array.isArray(analysis.top_styles) ? analysis.top_styles.slice(0, 5) : [];
    const topLoras = Array.isArray(analysis.top_loras) ? analysis.top_loras.slice(0, 5) : [];

    return {
      width,
      height,
      medium,
      framing,
      isPixelArt,
      edgeRatio,
      animaTags,
      palette,
      topStyles,
      topLoras,
    };
  }, [analysis]);

  const recentArtifacts = useMemo(() => artifacts.slice(0, 10), [artifacts]);

  const handleAnalyzePath = async (path: string) => {
    if (!path || analyzing) return;
    setSelectedPath(path);
    setCompileError('');
    await onAnalyzeImage(path);
  };

  const handleChoose = async () => {
    if (analyzing) return;
    const picked = await onChooseImage();
    if (picked) await handleAnalyzePath(picked);
  };

  const handleFiles = (files: File[]) => {
    setFileOver(false);
    const first = files[0];
    if (!first) return;
    const p = window.studio?.getDroppedFilePath?.(first);
    if (p) void handleAnalyzePath(p);
  };

  const handleArtifactDrop = (artifactId: string) => {
    setFileOver(false);
    const art = artifacts.find(a => a.id === artifactId);
    if (art?.image_path) void handleAnalyzePath(art.image_path);
  };

  const toggleSwatch = (hex: string) => {
    setExcludedSwatches(prev => {
      const next = new Set(prev);
      if (next.has(hex)) next.delete(hex);
      else next.add(hex);
      return next;
    });
  };

  const handleStrategyChange = (nextStrategy: StrategyId) => {
    setStrategy(nextStrategy);
    setKeep(defaultKeepForStrategy(nextStrategy));
  };

  const toggleKeep = (key: KeepKey, checked: boolean) => {
    setKeep(prev => ({ ...prev, [key]: checked }));
  };

  const handleCompileAndApply = async (runNow: boolean, takes?: 1 | 2 | 4) => {
    if (!analysis || compiling) return;
    setCompiling(true);
    setCompileError('');
    try {
      const keptPalette = (normalized?.palette ?? []).filter(s => !excludedSwatches.has(s.hex));
      const effectiveKeep: Record<KeepKey, boolean> = {
        ...keep,
        palette: keep.palette && (keptPalette.length > 0 || (normalized?.palette.length ?? 0) === 0),
      };

      // Filter excluded palette swatches cleanly before sending to reverse.compile.
      let payloadAnalysis: Record<string, any> = analysis;
      if (excludedSwatches.size > 0 && normalized && normalized.palette.length > 0) {
        const raw = analysis as Record<string, any>;
        const paletteNamesEn = keptPalette.map(s => `${s.name_en} (${s.hex})`).join(', ');
        const paletteNamesZh = keptPalette.map(s => `${s.name_zh}（${s.hex}）`).join('、');
        payloadAnalysis = {
          ...raw,
          palette: keptPalette,
          style_dna: {
            ...(raw.style_dna ?? {}),
            ...(paletteNamesEn ? { palette: `${paletteNamesEn} palette` } : { palette: '' }),
          },
          style_dna_zh: {
            ...(raw.style_dna_zh ?? {}),
            ...(paletteNamesZh ? { palette: `${paletteNamesZh}配色` } : { palette: '' }),
          },
        };
      }

      const trimmedSubject = customSubject.trim();
      const compiled = await window.studio.call<Record<string, any>>('reverse.compile', {
        analysis: payloadAnalysis,
        keep: effectiveKeep,
        strategy,
        custom_subject: trimmedSubject,
        custom_subject_zh: isZh ? trimmedSubject : '',
        target_engine: targetEngine === 'auto' ? null : targetEngine,
        selected_style_id: selectedStyleId,
        selected_lora_id: selectedLoraId,
      });
      onApplyRecipe(compiled, runNow, takes);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setCompileError(msg || (isZh ? '编译配方失败，请重试。' : 'Failed to compile recipe.'));
    } finally {
      setCompiling(false);
    }
  };

  const handleStyleRefTransfer = () => {
    if (!analysis || analyzing || compiling) return;
    const trimmedSubject = customSubject.trim();
    const fallbackSubject = isZh
      ? analysis.subject_prompt_zh || analysis.subject_prompt_en || analysis.style_prompt_zh || analysis.style_prompt_en || ''
      : analysis.subject_prompt_en || analysis.subject_prompt_zh || analysis.style_prompt_en || analysis.style_prompt_zh || '';
    const recipe: Record<string, any> = {
      mode: 'style',
      pipeline: 'krea2_style_ref',
      source_image: analysis.image_path,
      prompt: trimmedSubject || fallbackSubject,
      ...(keep.aspect && analysis.aspect_ratio ? { aspect: analysis.aspect_ratio } : {}),
      ...(selectedStyleId ? { style_id: selectedStyleId } : {}),
    };
    onApplyRecipe(recipe, false);
  };

  const activePreviewPath = analysis?.image_path || selectedPath;
  const recommendedEngineLabel = analysis?.recommended_engine
    ? ENGINE_NAME_LABELS[analysis.recommended_engine] ?? analysis.recommended_engine
    : 'Krea 2';

  return (
    <div
      data-testid="style-reverse-view"
      className="flex-1 min-h-0 overflow-y-auto bg-background text-foreground"
    >
      <div className="max-w-6xl mx-auto p-5 grid gap-5">
        {/* Top banner */}
        <header className="flex flex-wrap items-start justify-between gap-3 pb-3 border-b border-border">
          <div className="grid gap-1">
            <div className="flex items-center gap-2">
              <Sparkles className="size-4 text-primary" />
              <h1 className="text-base font-semibold m-0">
                {isZh ? '风格逆向工作台' : 'Style Reverse Studio'}
              </h1>
              <Badge variant="secondary" className="text-[11px]">
                {isZh ? '三步视觉基因提取' : '3-Step Visual DNA'}
              </Badge>
            </div>
            <p className="text-xs text-muted-foreground m-0">
              {isZh
                ? '放入任意参考图，提取配色、画风、光影与构图基因，一键匹配 397 画风库与 LoRA 并编译可执行配方。'
                : 'Drop any reference image to extract palette, medium, lighting & framing DNA, match 397 styles & LoRAs, and compile a ready-to-run recipe.'}
            </p>
          </div>
          <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/35 bg-emerald-500/10 px-3 py-1 text-xs text-emerald-700 dark:text-emerald-300">
            <ShieldCheck className="size-3.5 shrink-0" />
            <span>
              {isZh
                ? '分析完成后 GPU 显存自动 100% 释放（0 MB 残留）'
                : 'GPU VRAM 100% auto-released after analysis (0 MB residual)'}
            </span>
          </div>
        </header>

        {/* STEP 1 — Reference Input */}
        <section className="rounded-xl border border-border bg-card p-4 grid gap-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center justify-center size-5 rounded-full bg-primary text-primary-foreground text-[11px] font-bold">
                1
              </span>
              <h2 className="text-sm font-semibold m-0">
                {isZh ? '选择参考图与视觉分析引擎' : 'Reference Image & Analyzer Engine'}
              </h2>
            </div>

            {/* Compact VLM Engine Selector */}
            <div
              className="flex flex-wrap items-center gap-1"
              role="group"
              aria-label={isZh ? '分析引擎' : 'Analyzer engine'}
            >
              <Cpu className="size-3.5 text-muted-foreground mr-1" />
              {VLM_PROFILES.map(profile => {
                const active = vlmProfile === profile.id;
                return (
                  <Button
                    key={profile.id}
                    type="button"
                    size="xs"
                    variant={active ? 'secondary' : 'ghost'}
                    aria-pressed={active}
                    disabled={analyzing}
                    title={profile.hint[lang]}
                    onClick={() => onVlmProfileChange(profile.id)}
                    data-testid={`reverse-vlm-${profile.id}`}
                    className={active ? 'border border-primary/40 text-foreground' : ''}
                  >
                    {profile.label[lang]}
                  </Button>
                );
              })}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-[260px_minmax(0,1fr)] gap-4 items-stretch">
            {/* Drop Zone */}
            <div
              onDragEnter={() => setFileOver(true)}
              onDragLeave={e => {
                if (!(e.relatedTarget instanceof Node) || !e.currentTarget.contains(e.relatedTarget)) {
                  setFileOver(false);
                }
              }}
              onDrop={() => setFileOver(false)}
              className="flex"
            >
              <DropZone
                armed={fileOver}
                hint={isZh ? '松手开始风格逆向分析' : 'Drop to analyze style DNA'}
                itemType={ARTIFACT_DRAG}
                onFiles={handleFiles}
                onItem={handleArtifactDrop}
                className="flex-1 rounded-lg border-2 border-dashed border-input bg-muted/25 hover:border-primary/60 transition-colors p-3 flex flex-col items-center justify-center gap-2.5 min-h-[180px] text-center"
              >
                {activePreviewPath ? (
                  <div className="w-full grid gap-2">
                    <div className="relative rounded-md overflow-hidden border border-border bg-background aspect-[4/3] flex items-center justify-center">
                      <img
                        src={assetUrl(activePreviewPath)}
                        alt={isZh ? '参考图预览' : 'Reference preview'}
                        className="w-full h-full object-contain checker-bg"
                      />
                      {analyzing && (
                        <div className="absolute inset-0 bg-background/75 backdrop-blur-[1px] flex flex-col items-center justify-center gap-1.5 text-xs font-medium">
                          <Loader2 className="size-5 animate-spin text-primary" />
                          <span>{isZh ? '正在解析视觉基因…' : 'Analyzing visual DNA…'}</span>
                        </div>
                      )}
                    </div>
                    <div className="flex items-center justify-center gap-1.5">
                      <Button size="xs" variant="outline" disabled={analyzing} onClick={() => void handleChoose()}>
                        <FolderOpen className="size-3" />
                        {isZh ? '更换参考图' : 'Change'}
                      </Button>
                      <Button
                        size="xs"
                        variant="secondary"
                        disabled={analyzing}
                        onClick={() => void handleAnalyzePath(activePreviewPath)}
                      >
                        <RefreshCw className={`size-3 ${analyzing ? 'animate-spin' : ''}`} />
                        {isZh ? '重新分析' : 'Re-analyze'}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <>
                    <div className="size-10 rounded-full bg-muted flex items-center justify-center text-muted-foreground">
                      {analyzing ? <Loader2 className="size-5 animate-spin text-primary" /> : <Upload className="size-5" />}
                    </div>
                    <div className="grid gap-0.5">
                      <span className="text-xs font-medium">
                        {isZh ? '拖拽图片到此处开始逆向分析' : 'Drop a reference image here'}
                      </span>
                      <span className="text-[11px] text-muted-foreground">
                        {isZh ? '支持 PNG / JPG / WebP，或从右侧项目作品快选' : 'Supports PNG / JPG / WebP or pick from project history'}
                      </span>
                    </div>
                    <Button
                      size="sm"
                      variant="default"
                      disabled={analyzing}
                      onClick={() => void handleChoose()}
                      data-testid="reverse-choose-btn"
                    >
                      <FolderOpen className="size-3.5" />
                      {isZh ? '选择参考图' : 'Choose Reference'}
                    </Button>
                  </>
                )}
              </DropZone>
            </div>

            {/* Quick-pick strip from recent project artifacts */}
            <div className="rounded-lg border border-border bg-background/50 p-3 flex flex-col gap-2 min-w-0">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium flex items-center gap-1.5">
                  <ImageIcon className="size-3.5 text-muted-foreground" />
                  {isZh ? '从当前项目作品快速选取' : 'Quick-Pick from Recent Project Artifacts'}
                </span>
                <span className="text-[11px] text-muted-foreground">
                  {isZh ? `共 ${artifacts.length} 张` : `${artifacts.length} available`}
                </span>
              </div>
              {recentArtifacts.length === 0 ? (
                <div className="flex-1 flex items-center justify-center text-xs text-muted-foreground text-center py-6">
                  {isZh
                    ? '当前项目还没有作品，请先点击左侧按钮选择本地参考图，或直接拖入窗口。'
                    : 'No project artifacts yet. Choose a local reference image or drop one on the left.'}
                </div>
              ) : (
                <div className="grid grid-cols-3 sm:grid-cols-5 gap-2 overflow-y-auto max-h-[168px] pr-0.5">
                  {recentArtifacts.map(art => {
                    const isCurrent = activePreviewPath === art.image_path;
                    return (
                      <button
                        key={art.id}
                        type="button"
                        data-testid={`reverse-pick-artifact-${art.id}`}
                        disabled={analyzing}
                        onClick={() => void handleAnalyzePath(art.image_path)}
                        className={`group relative rounded-md overflow-hidden border transition-all text-left aspect-square ${
                          isCurrent
                            ? 'border-primary ring-2 ring-primary/30'
                            : 'border-border hover:border-primary/60'
                        }`}
                        title={`${art.width}×${art.height}`}
                      >
                        <img
                          src={assetUrl(art.extras?.pixel?.preview_path || art.image_path)}
                          alt=""
                          className={`w-full h-full object-cover checker-bg ${art.mode === 'pixel' ? 'pixelated' : ''}`}
                        />
                        <span className="absolute inset-x-0 bottom-0 bg-black/60 text-white text-[10px] px-1 py-0.5 truncate opacity-90">
                          {art.width}×{art.height}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </section>

        {/* STEP 2 — Visual DNA & Keep Toggles */}
        <section className="rounded-xl border border-border bg-card p-4 grid gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center justify-center size-5 rounded-full bg-primary text-primary-foreground text-[11px] font-bold">
                2
              </span>
              <h2 className="text-sm font-semibold m-0">
                {isZh ? '视觉基因拆解与保留维度' : 'Visual DNA & Keep Dimensions'}
              </h2>
            </div>
            {analysis && (
              <div className="flex items-center gap-2 text-xs text-muted-foreground">
                <Badge variant="outline">
                  {formatEngineUsed(analysis.engine_used, analysis.vlm_available, lang)}
                </Badge>
                {normalized && normalized.width > 0 && (
                  <span className="tabular-nums">
                    {normalized.width}×{normalized.height} ({analysis.aspect_ratio})
                  </span>
                )}
              </div>
            )}
          </div>

          {!analysis || !normalized ? (
            <div className="rounded-lg border border-dashed border-border py-10 px-4 text-center text-xs text-muted-foreground">
              {analyzing
                ? isZh
                  ? '正在提取六色色板、光影特征、媒介笔触与风格库匹配结果…'
                  : 'Extracting 6-color palette, lighting, medium and style catalog matches…'
                : isZh
                  ? '完成第 1 步导入参考图后，这里将展示色板、媒介、光影、构图与最匹配的画风和 LoRA。'
                  : 'Import a reference image in Step 1 to inspect palette swatches, visual DNA, Keep toggles, and top style/LoRA matches.'}
            </div>
          ) : (
            <div className="grid gap-4">
              {/* Interactive 6-Color Lab Swatch Strip */}
              <div className="grid gap-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium flex items-center gap-1.5">
                    <Palette className="size-3.5 text-primary" />
                    {isZh ? '6 色感知色板（点击色块可单独剔除或保留）' : '6-Color Lab Palette (Click any swatch to include/exclude)'}
                  </span>
                  {excludedSwatches.size > 0 && (
                    <button
                      type="button"
                      onClick={() => setExcludedSwatches(new Set())}
                      className="text-[11px] text-primary hover:underline bg-transparent border-0 p-0"
                    >
                      {isZh ? '恢复全部色块' : 'Restore all swatches'}
                    </button>
                  )}
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-2">
                  {normalized.palette.map((sw, idx) => {
                    const excluded = excludedSwatches.has(sw.hex);
                    const pct = Math.round((sw.ratio ?? 0) * 100);
                    return (
                      <button
                        key={`${sw.hex}-${idx}`}
                        type="button"
                        onClick={() => toggleSwatch(sw.hex)}
                        aria-pressed={!excluded}
                        className={`rounded-lg border p-2 text-left transition-all grid gap-1.5 ${
                          excluded
                            ? 'border-dashed border-border opacity-45 bg-muted/30'
                            : 'border-border bg-background hover:border-primary/60'
                        }`}
                      >
                        <div
                          className="h-8 w-full rounded-md border border-black/10 relative flex items-center justify-end p-1"
                          style={{ backgroundColor: sw.hex }}
                        >
                          {!excluded && (
                            <span className="size-4 rounded-full bg-black/55 text-white inline-flex items-center justify-center">
                              <Check className="size-2.5" />
                            </span>
                          )}
                        </div>
                        <div className="grid gap-0.5 min-w-0">
                          <span className={`text-xs font-medium truncate ${excluded ? 'line-through' : ''}`}>
                            {isZh ? sw.name_zh || sw.name_en : sw.name_en || sw.name_zh}
                          </span>
                          <span className="text-[10px] text-muted-foreground font-mono flex items-center justify-between">
                            <span>{sw.hex.toUpperCase()}</span>
                            <span className="tabular-nums">{pct}%</span>
                          </span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Detected Visual DNA Badges Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 text-xs">
                <div className="rounded-lg border border-border bg-background/60 p-2.5 grid gap-0.5">
                  <span className="text-[11px] text-muted-foreground">{isZh ? '媒介画风' : 'Medium'}</span>
                  <span className="font-semibold truncate">{mapEnumLabel(MEDIUM_LABELS, normalized.medium, lang)}</span>
                </div>
                <div className="rounded-lg border border-border bg-background/60 p-2.5 grid gap-0.5">
                  <span className="text-[11px] text-muted-foreground">{isZh ? '光影明暗' : 'Tonal Key'}</span>
                  <span className="font-semibold truncate">{mapEnumLabel(TONAL_LABELS, analysis.tonal_key, lang)}</span>
                </div>
                <div className="rounded-lg border border-border bg-background/60 p-2.5 grid gap-0.5">
                  <span className="text-[11px] text-muted-foreground">{isZh ? '色彩和谐' : 'Color Harmony'}</span>
                  <span className="font-semibold truncate">{mapEnumLabel(HARMONY_LABELS, analysis.color_harmony, lang)}</span>
                </div>
                <div className="rounded-lg border border-border bg-background/60 p-2.5 grid gap-0.5">
                  <span className="text-[11px] text-muted-foreground">{isZh ? '镜头构图' : 'Framing'}</span>
                  <span className="font-semibold truncate">{mapEnumLabel(FRAMING_LABELS, normalized.framing, lang)}</span>
                </div>
                <div className="rounded-lg border border-border bg-background/60 p-2.5 grid gap-0.5">
                  <span className="text-[11px] text-muted-foreground">{isZh ? '画幅比例' : 'Aspect Ratio'}</span>
                  <span className="font-semibold tabular-nums">{analysis.aspect_ratio || '1:1'}</span>
                </div>
                <div className="rounded-lg border border-border bg-background/60 p-2.5 grid gap-0.5">
                  <span className="text-[11px] text-muted-foreground">{isZh ? '像素网格' : 'Pixel Grid'}</span>
                  <span className="font-semibold truncate">
                    {normalized.isPixelArt
                      ? isZh
                        ? '已检出像素网格'
                        : 'Pixel Grid Detected'
                      : isZh
                        ? '连续笔触画面'
                        : 'Continuous Tone'}
                    {normalized.edgeRatio !== null ? ` (${normalized.edgeRatio.toFixed(1)})` : ''}
                  </span>
                </div>
              </div>

              {/* Extracted Style Prompt & Anima Tags Preview */}
              <div className="rounded-lg border border-border bg-background/60 p-3 grid gap-2 text-xs">
                <div className="font-medium text-muted-foreground">
                  {isZh ? '提取出的风格描述' : 'Extracted Style Prompt'}
                </div>
                <p className="m-0 leading-relaxed text-foreground">
                  {isZh
                    ? analysis.style_prompt_zh || analysis.style_prompt_en
                    : analysis.style_prompt_en || analysis.style_prompt_zh}
                </p>
                {normalized.animaTags.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1 pt-1 border-t border-border/60">
                    <span className="text-[11px] text-muted-foreground mr-1">
                      {isZh ? 'Anima 标签：' : 'Anima Tags:'}
                    </span>
                    {normalized.animaTags.slice(0, 14).map((tag, i) => (
                      <Badge key={`${tag}-${i}`} variant="secondary" className="text-[10px] font-mono">
                        {tag}
                      </Badge>
                    ))}
                  </div>
                )}
              </div>

              {/* 6 Independent Keep Checkboxes */}
              <div className="grid gap-2">
                <div className="text-xs font-medium">
                  {isZh
                    ? '逐项勾选要保留的维度（取消勾选后编译配方时将彻底剥离该维度）'
                    : 'Choose Dimensions to Keep (Unchecked dimensions are cleanly stripped on compile)'}
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
                  {KEEP_ITEMS.map(item => {
                    const checked = keep[item.key];
                    return (
                      <label
                        key={item.key}
                        className={`flex items-start gap-2 rounded-lg border p-2.5 cursor-pointer transition-colors ${
                          checked
                            ? 'border-primary/60 bg-primary/5'
                            : 'border-border bg-background/40 opacity-75'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={e => toggleKeep(item.key, e.target.checked)}
                          data-testid={`reverse-keep-${item.key}`}
                          className="mt-0.5 accent-primary shrink-0"
                        />
                        <span className="grid gap-0.5 min-w-0">
                          <span className="text-xs font-medium leading-tight">{item.label[lang]}</span>
                          <span className="text-[10px] text-muted-foreground leading-snug">{item.hint[lang]}</span>
                        </span>
                      </label>
                    );
                  })}
                </div>
              </div>

              {/* Top-5 Matching 397 Styles & Top-5 Matching LoRAs */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                {/* Top-5 Styles */}
                <div className="rounded-lg border border-border bg-background/50 p-3 grid gap-2 content-start">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold flex items-center gap-1.5">
                      <Wand2 className="size-3.5 text-primary" />
                      {isZh ? '最匹配的 397 画风预设（前 5）' : 'Top-5 Matching 397 Styles'}
                    </span>
                    {selectedStyleId && (
                      <button
                        type="button"
                        onClick={() => setSelectedStyleId(null)}
                        className="text-[11px] text-muted-foreground hover:text-foreground bg-transparent border-0 p-0"
                      >
                        {isZh ? '取消锁定' : 'Clear'}
                      </button>
                    )}
                  </div>
                  {normalized.topStyles.length === 0 ? (
                    <span className="text-xs text-muted-foreground">
                      {isZh ? '暂无画风匹配项' : 'No style matches found'}
                    </span>
                  ) : (
                    <div className="grid gap-1.5">
                      {normalized.topStyles.map(style => {
                        const isSelected = selectedStyleId === style.id;
                        const pct = Math.min(99, Math.max(1, Math.round(style.score > 1 ? style.score : style.score * 100)));
                        return (
                          <div
                            key={style.id}
                            className={`rounded-md border px-2.5 py-1.5 flex items-center justify-between gap-2 text-xs transition-colors ${
                              isSelected ? 'border-primary bg-primary/5' : 'border-border bg-card'
                            }`}
                          >
                            <button
                              type="button"
                              onClick={() => setSelectedStyleId(isSelected ? null : style.id)}
                              className="min-w-0 flex-1 text-left bg-transparent border-0 p-0 grid gap-0.5"
                            >
                              <span className="font-medium truncate">
                                {isZh ? style.label_zh || style.label_en : style.label_en || style.label_zh}
                              </span>
                              <span className="text-[10px] text-muted-foreground tabular-nums">
                                {isZh ? `匹配度 ${pct}%` : `${pct}% match`}
                              </span>
                            </button>
                            <Button
                              size="xs"
                              variant="outline"
                              onClick={() => onApplyStyleId(style.id)}
                              data-testid={`reverse-apply-style-${style.id}`}
                              className="shrink-0"
                            >
                              {isZh ? '一键应用' : 'Apply'}
                            </Button>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* Top-5 LoRAs */}
                <div className="rounded-lg border border-border bg-background/50 p-3 grid gap-2 content-start">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold flex items-center gap-1.5">
                      <Layers className="size-3.5 text-primary" />
                      {isZh ? '最匹配的 LoRA 推荐（前 5）' : 'Top-5 Matching LoRAs'}
                    </span>
                    {selectedLoraId && (
                      <button
                        type="button"
                        onClick={() => setSelectedLoraId(null)}
                        className="text-[11px] text-muted-foreground hover:text-foreground bg-transparent border-0 p-0"
                      >
                        {isZh ? '取消选用' : 'Clear'}
                      </button>
                    )}
                  </div>
                  {normalized.topLoras.length === 0 ? (
                    <span className="text-xs text-muted-foreground">
                      {isZh ? '暂无 LoRA 匹配项' : 'No LoRA matches found'}
                    </span>
                  ) : (
                    <div className="grid gap-1.5">
                      {normalized.topLoras.map(lora => {
                        const isSelected = selectedLoraId === lora.id;
                        const famLabel = ENGINE_NAME_LABELS[lora.family] ?? lora.family;
                        return (
                          <div
                            key={lora.id}
                            className={`rounded-md border px-2.5 py-1.5 flex items-center justify-between gap-2 text-xs transition-colors ${
                              isSelected ? 'border-primary bg-primary/5' : 'border-border bg-card'
                            }`}
                          >
                            <div className="min-w-0 flex-1 grid gap-0.5">
                              <span className="font-medium truncate">
                                {isZh ? lora.name_zh || lora.name_en || lora.id : lora.name_en || lora.name_zh || lora.id}
                              </span>
                              <div className="flex items-center gap-1.5 text-[10px] text-muted-foreground">
                                <span>{famLabel}</span>
                                {lora.commercial_ok && (
                                  <Badge variant="outline" className="h-4 px-1.5 text-[10px]">
                                    {isZh ? '可商用' : 'Commercial'}
                                  </Badge>
                                )}
                              </div>
                            </div>
                            <Button
                              size="xs"
                              variant={isSelected ? 'secondary' : 'outline'}
                              onClick={() => setSelectedLoraId(isSelected ? null : lora.id)}
                              data-testid={`reverse-apply-lora-${lora.id}`}
                              className="shrink-0"
                            >
                              {isSelected ? (isZh ? '已选用' : 'Selected') : isZh ? '一键搭载' : 'Use'}
                            </Button>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </section>

        {/* STEP 3 — 3 Adaptation Strategies & Destinations */}
        <section className="rounded-xl border border-border bg-card p-4 grid gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center justify-center size-5 rounded-full bg-primary text-primary-foreground text-[11px] font-bold">
                3
              </span>
              <h2 className="text-sm font-semibold m-0">
                {isZh ? '选择改编策略与输出目标' : 'Adaptation Strategy & Destination'}
              </h2>
            </div>
          </div>

          {/* 3 Strategy Radio Cards */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5" role="radiogroup" aria-label={isZh ? '改编策略' : 'Adaptation strategy'}>
            {STRATEGIES.map(item => {
              const selected = strategy === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => handleStrategyChange(item.id)}
                  data-testid={`reverse-strategy-${item.id}`}
                  className={`rounded-lg border p-3 text-left transition-all grid gap-1 content-start ${
                    selected
                      ? 'border-primary bg-primary/10 ring-1 ring-primary/30'
                      : 'border-border bg-background/50 hover:border-primary/50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-foreground">{item.title[lang]}</span>
                    {item.badge && (
                      <Badge variant="default" className="text-[10px] h-4 px-1.5">
                        {item.badge[lang]}
                      </Badge>
                    )}
                  </div>
                  <p className="text-[11px] text-muted-foreground m-0 leading-relaxed">{item.desc[lang]}</p>
                </button>
              );
            })}
          </div>

          {/* New Subject Input (prominent for fresh_twist, also available for mashup) */}
          {(strategy === 'fresh_twist' || strategy === 'mashup') && (
            <div className="grid gap-1.5">
              <label htmlFor="reverse-subject-field" className="text-xs font-medium">
                {strategy === 'fresh_twist'
                  ? isZh
                    ? '想用这套画风画什么新主体？'
                    : 'What new subject should be drawn in this style?'
                  : isZh
                    ? '替换后的新画面描述（可选）'
                    : 'New style or scene description (optional)'}
              </label>
              <Input
                id="reverse-subject-field"
                value={customSubject}
                onChange={e => setCustomSubject(e.target.value)}
                placeholder={
                  isZh
                    ? '例如：雨夜霓虹街头的机械黑猫，身披做旧风衣'
                    : 'e.g. a cybernetic black cat in a weathered trench coat on a rainy neon street'
                }
                data-testid="reverse-subject-input"
              />
            </div>
          )}

          {/* Target Engine Picker + Action Buttons */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-border">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-xs text-muted-foreground mr-1">
                {isZh ? '目标引擎：' : 'Target Engine:'}
              </span>
              {TARGET_ENGINES.map(eng => {
                const active = targetEngine === eng.id;
                const label =
                  eng.id === 'auto' && analysis
                    ? `${eng.label[lang]} (${recommendedEngineLabel})`
                    : eng.label[lang];
                return (
                  <Button
                    key={eng.id}
                    type="button"
                    size="xs"
                    variant={active ? 'secondary' : 'ghost'}
                    aria-pressed={active}
                    onClick={() => setTargetEngine(eng.id)}
                    className={active ? 'border border-primary/40 text-foreground' : ''}
                  >
                    {label}
                  </Button>
                );
              })}
            </div>

            <div className="flex flex-wrap items-center gap-2 ml-auto">
              <Button
                size="sm"
                variant="outline"
                disabled={!analysis || analyzing || compiling}
                onClick={handleStyleRefTransfer}
                data-testid="reverse-style-ref-btn"
              >
                <Palette className="size-3.5" />
                {isZh ? '用 Krea 2 Style Ref 风格迁移' : 'Transfer via Krea 2 Style Ref'}
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={!analysis || analyzing || compiling}
                onClick={() => void handleCompileAndApply(false)}
                data-testid="reverse-send-studio-btn"
              >
                <Send className="size-3.5" />
                {isZh ? '送入工坊精修' : 'Send to Studio'}
              </Button>
              <Button
                size="sm"
                variant="default"
                disabled={!analysis || analyzing || compiling}
                onClick={() => void handleCompileAndApply(true, 2)}
                data-testid="reverse-generate-btn"
              >
                {compiling ? <Loader2 className="size-3.5 animate-spin" /> : <Sparkles className="size-3.5" />}
                {isZh ? '立即生成 ×2' : 'Generate ×2'}
              </Button>
            </div>
          </div>

          {compileError && (
            <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {compileError}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
