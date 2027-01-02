import React, { useEffect, useMemo, useState } from 'react';
import {
  Bookmark,
  Layers,
  Palette,
  Search,
  Sparkles,
  Star,
  Trash2,
  Wand2,
} from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import type { Lang } from './i18n';
import type { CuratedPreset, CustomPresetRecord, PresetVariant, StyleItem } from './types';

interface StyleBrowserModalProps {
  open: boolean;
  lang: Lang;
  categories: Array<{ id: string; label_zh: string; label_en: string; count: number }>;
  onClose: () => void;
  onSelect: (style: StyleItem) => void;
  currentPipeline?: string;
  myPresets?: CustomPresetRecord[];
  onSelectPreset?: (preset: CuratedPreset, variantId: string, mixOnly?: boolean) => void;
  onApplyExample?: (subject: string) => void;
  onSwitchPipeline?: (pipeline: string) => void;
  onSelectCustomPreset?: (preset: CustomPresetRecord) => void;
  onDeleteCustomPreset?: (id: string) => void;
}

type ModalTab = 'styles' | 'presets' | 'custom';

interface MoodOption {
  id: string;
  label_zh: string;
  label_en: string;
  color?: string;
}

interface PresetCategory {
  id: string;
  label_zh: string;
  label_en: string;
  count: number;
}

const DEFAULT_MOODS: MoodOption[] = [
  { id: 'warm-gold', label_zh: '暖金流光', label_en: 'Warm Gold', color: '#f59e0b' },
  { id: 'neon-cyber', label_zh: '霓虹赛博', label_en: 'Neon Cyber', color: '#06b6d4' },
  { id: 'mist-ink', label_zh: '烟雨墨韵', label_en: 'Mist & Ink', color: '#64748b' },
  { id: 'clear-pastel', label_zh: '清透粉彩', label_en: 'Clear Pastel', color: '#f472b6' },
  { id: 'dark-gothic', label_zh: '暗夜哥特', label_en: 'Dark Gothic', color: '#6366f1' },
  { id: 'epic-cinema', label_zh: '史诗电影', label_en: 'Epic Cinema', color: '#ef4444' },
  { id: 'cozy-craft', label_zh: '治愈手作', label_en: 'Cozy Craft', color: '#22c55e' },
  { id: 'retro-pixel', label_zh: '复古像素', label_en: 'Retro Pixel', color: '#a855f7' },
];

const ENGINE_FILTERS = [
  { id: '', label_zh: '全部引擎', label_en: 'All Engines' },
  { id: 'anima', label_zh: 'Anima', label_en: 'Anima' },
  { id: 'krea2', label_zh: 'Krea 2', label_en: 'Krea 2' },
  { id: 'moss', label_zh: 'MOSS-Image', label_en: 'MOSS-Image' },
  { id: 'zimage', label_zh: 'Z-Image', label_en: 'Z-Image' },
  { id: 'pixel', label_zh: '像素', label_en: 'Pixel' },
];

function engineBadgeMeta(pipeline: string, zh: boolean): { label: string; className: string } {
  const p = (pipeline || '').toLowerCase();
  if (p.includes('anima')) {
    return {
      label: 'Anima',
      className: 'border-violet-500/40 bg-violet-500/10 text-violet-700 dark:text-violet-300',
    };
  }
  if (p.includes('pixel')) {
    return {
      label: zh ? '像素' : 'Pixel',
      className: 'border-fuchsia-500/40 bg-fuchsia-500/10 text-fuchsia-700 dark:text-fuchsia-300',
    };
  }
  if (p === 'moss+krea2') {
    return {
      label: 'MOSS+Krea 2',
      className: 'border-teal-500/40 bg-teal-500/10 text-teal-700 dark:text-teal-300',
    };
  }
  if (p.includes('moss')) {
    return {
      label: 'MOSS-Image',
      className: 'border-cyan-500/40 bg-cyan-500/10 text-cyan-700 dark:text-cyan-300',
    };
  }
  if (p.includes('zimage')) {
    return {
      label: p.includes('krea2') ? 'Z-Image+Krea 2' : 'Z-Image',
      className: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300',
    };
  }
  if (p.startsWith('ui_')) {
    return {
      label: zh ? '界面套件' : 'Game UI',
      className: 'border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300',
    };
  }
  if (p.includes('quadview') || p.includes('sheet')) {
    return {
      label: zh ? 'Krea 2 设定表' : 'Krea 2 Sheet',
      className: 'border-blue-500/40 bg-blue-500/10 text-blue-700 dark:text-blue-300',
    };
  }
  return {
    label: 'Krea 2',
    className: 'border-blue-500/40 bg-blue-500/10 text-blue-700 dark:text-blue-300',
  };
}

function variantLabel(variant: PresetVariant, zh: boolean): string {
  const raw = variant as PresetVariant & { label_zh?: string; label_en?: string };
  if (zh) {
    return raw.label_zh || variant.tag?.['zh-CN'] || variant.id;
  }
  return raw.label_en || variant.tag?.en || variant.id;
}

function defaultVariantIdOf(preset: CuratedPreset): string {
  const variants = preset.variants ?? [];
  const def = variants.find(v => v.is_default) ?? variants[0];
  return def?.id ?? 'default';
}

export const StyleBrowserModal: React.FC<StyleBrowserModalProps> = ({
  open,
  lang,
  categories,
  onClose,
  onSelect,
  currentPipeline,
  myPresets = [],
  onSelectPreset,
  onApplyExample,
  onSwitchPipeline,
  onSelectCustomPreset,
  onDeleteCustomPreset,
}) => {
  const zh = lang === 'zh-CN';
  const [activeTab, setActiveTab] = useState<ModalTab>('styles');

  // Tab 1: 397 Styles state
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<string>('');
  const [mood, setMood] = useState<string>('');
  const [engine, setEngine] = useState<string>('');
  const [featuredOnly, setFeaturedOnly] = useState(false);
  const [styles, setStyles] = useState<StyleItem[]>([]);
  const [styleMoods, setStyleMoods] = useState<MoodOption[]>(DEFAULT_MOODS);
  const [total, setTotal] = useState(397);

  // Tab 2: 48 Curated Recipes state
  const [presetQuery, setPresetQuery] = useState('');
  const [presetCategory, setPresetCategory] = useState<string>('');
  const [presetMood, setPresetMood] = useState<string>('');
  const [presetEngine, setPresetEngine] = useState<string>('');
  const [presets, setPresets] = useState<CuratedPreset[]>([]);
  const [presetCategories, setPresetCategories] = useState<PresetCategory[]>([]);
  const [presetMoods, setPresetMoods] = useState<MoodOption[]>(DEFAULT_MOODS);
  const [presetTotal, setPresetTotal] = useState(48);
  const [presetLoading, setPresetLoading] = useState(false);
  const [selectedVariants, setSelectedVariants] = useState<Record<string, string>>({});

  // Fetch 397 Styles
  useEffect(() => {
    if (!open || activeTab !== 'styles') return;
    let active = true;
    const engineParam = engine === 'pixel' ? 'krea2_pixel' : engine || null;
    window.studio
      .call<{ styles: StyleItem[]; total: number; moods?: MoodOption[] }>('styles.search', {
        query,
        category: category || null,
        mood: mood || null,
        engine: engineParam,
        featured_only: featuredOnly,
        limit: 400,
      })
      .then(res => {
        if (!active) return;
        setStyles(res.styles ?? []);
        setTotal(res.total ?? 397);
        if (res.moods && res.moods.length > 0) setStyleMoods(res.moods);
      })
      .catch(console.error);
    return () => {
      active = false;
    };
  }, [open, activeTab, query, category, mood, engine, featuredOnly]);

  // Fetch 48 Curated Recipes
  useEffect(() => {
    if (!open || activeTab !== 'presets') return;
    let active = true;
    setPresetLoading(true);
    window.studio
      .call<{
        presets: CuratedPreset[];
        categories?: PresetCategory[];
        moods?: MoodOption[];
        total?: number;
      }>('presets.list', {
        query: presetQuery,
        category: presetCategory || null,
        mood: presetMood || null,
        engine: presetEngine || null,
        include_non_commercial: true,
        limit: 100,
      })
      .then(res => {
        if (!active) return;
        setPresets(res.presets ?? []);
        if (res.categories) setPresetCategories(res.categories);
        if (res.moods && res.moods.length > 0) setPresetMoods(res.moods);
        if (typeof res.total === 'number') setPresetTotal(res.total);
      })
      .catch(console.error)
      .finally(() => {
        if (active) setPresetLoading(false);
      });
    return () => {
      active = false;
    };
  }, [open, activeTab, presetQuery, presetCategory, presetMood, presetEngine]);

  const sortedCustomPresets = useMemo(
    () => [...myPresets].sort((a, b) => (b.updated_at || b.created_at || 0) - (a.updated_at || a.created_at || 0)),
    [myPresets]
  );

  const renderMoodRow = (
    moods: MoodOption[],
    activeMood: string,
    onPick: (m: string) => void,
    prefix: string
  ) => (
    <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5 flex-nowrap">
      <button
        type="button"
        onClick={() => onPick('')}
        data-testid={`${prefix}-mood-all`}
        className={`shrink-0 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] border transition ${
          !activeMood
            ? 'border-primary bg-primary text-primary-foreground font-medium'
            : 'border-border bg-background text-muted-foreground hover:text-foreground hover:bg-muted'
        }`}
      >
        {zh ? '全部氛围' : 'All Moods'}
      </button>
      {moods.map(m => {
        const selected = activeMood === m.id;
        return (
          <button
            key={m.id}
            type="button"
            onClick={() => onPick(selected ? '' : m.id)}
            data-testid={`${prefix}-mood-${m.id}`}
            className={`shrink-0 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] border transition ${
              selected
                ? 'border-primary bg-primary text-primary-foreground font-medium'
                : 'border-border bg-background text-muted-foreground hover:text-foreground hover:bg-muted'
            }`}
          >
            {m.color && (
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ backgroundColor: m.color }}
                aria-hidden="true"
              />
            )}
            {zh ? m.label_zh : m.label_en}
          </button>
        );
      })}
    </div>
  );

  const renderEngineRow = (
    activeEngine: string,
    onPick: (e: string) => void,
    extraRight?: React.ReactNode
  ) => (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex items-center gap-1 flex-wrap">
        {ENGINE_FILTERS.map(eng => (
          <Button
            key={eng.id || 'all'}
            type="button"
            size="xs"
            variant={activeEngine === eng.id ? 'secondary' : 'ghost'}
            onClick={() => onPick(eng.id)}
          >
            {zh ? eng.label_zh : eng.label_en}
          </Button>
        ))}
      </div>
      {extraRight}
    </div>
  );

  return (
    <Dialog open={open} onOpenChange={v => !v && onClose()}>
      <DialogContent
        className="sm:max-w-5xl max-h-[86vh] flex flex-col p-0 overflow-hidden"
        data-testid="style-modal"
      >
        <DialogHeader className="px-5 pt-4 pb-3 border-b border-border flex flex-col gap-3">
          <div className="flex items-center justify-between gap-3 pr-6">
            <DialogTitle className="text-base">
              {zh ? '画风图鉴与精雕配方库' : 'Style Atlas & Curated Recipes'}
            </DialogTitle>
          </div>

          {/* Top primary tabs */}
          <div role="tablist" aria-label={zh ? '图鉴分类' : 'Browser tabs'} className="flex items-center gap-1.5 flex-wrap">
            <Button
              type="button"
              role="tab"
              aria-selected={activeTab === 'styles'}
              size="sm"
              variant={activeTab === 'styles' ? 'default' : 'outline'}
              onClick={() => setActiveTab('styles')}
              data-testid="style-tab-styles"
              className="gap-1.5"
            >
              <Palette className="w-3.5 h-3.5" />
              {zh ? `${total} 画风图鉴` : `${total} Styles`}
            </Button>
            <Button
              type="button"
              role="tab"
              aria-selected={activeTab === 'presets'}
              size="sm"
              variant={activeTab === 'presets' ? 'default' : 'outline'}
              onClick={() => setActiveTab('presets')}
              data-testid="style-tab-presets"
              className="gap-1.5"
            >
              <Sparkles className="w-3.5 h-3.5" />
              {zh ? `${presetTotal} 精雕配方` : `${presetTotal} Recipes`}
            </Button>
            <Button
              type="button"
              role="tab"
              aria-selected={activeTab === 'custom'}
              size="sm"
              variant={activeTab === 'custom' ? 'default' : 'outline'}
              onClick={() => setActiveTab('custom')}
              data-testid="style-tab-custom"
              className="gap-1.5"
            >
              <Bookmark className="w-3.5 h-3.5" />
              {zh ? `我的预设 (${myPresets.length})` : `My Presets (${myPresets.length})`}
            </Button>
          </div>
        </DialogHeader>

        {/* ==================== TAB 1: 397 STYLES ==================== */}
        {activeTab === 'styles' && (
          <>
            <div className="px-5 py-3 border-b border-border flex flex-col gap-2 bg-muted/40">
              <div className="flex items-center gap-2">
                <div className="relative flex-1">
                  <Search className="w-4 h-4 absolute left-2.5 top-2 text-muted-foreground" />
                  <Input
                    value={query}
                    onChange={e => setQuery(e.target.value)}
                    placeholder={
                      zh
                        ? '搜索画风（例如：像素、赛璐珞、水墨、哥特、胶片、剧场版...）'
                        : 'Search styles (pixel, cel, ink, gothic, film, cinema...)'
                    }
                    data-testid="style-search-input"
                    className="pl-8 bg-background"
                  />
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant={featuredOnly ? 'default' : 'outline'}
                  onClick={() => setFeaturedOnly(f => !f)}
                  data-testid="style-featured-toggle"
                  className="shrink-0 gap-1"
                >
                  <Star className={`w-3.5 h-3.5 ${featuredOnly ? 'fill-current' : ''}`} />
                  {zh ? '精选' : 'Featured'}
                </Button>
              </div>

              {/* 12 Category pills */}
              <div className="flex flex-wrap gap-1">
                <Button
                  type="button"
                  size="xs"
                  variant={!category ? 'default' : 'outline'}
                  onClick={() => setCategory('')}
                >
                  {zh ? '全部分类' : 'All'}
                </Button>
                {categories.map(c => (
                  <Button
                    key={c.id}
                    type="button"
                    size="xs"
                    variant={category === c.id ? 'default' : 'outline'}
                    onClick={() => setCategory(c.id)}
                  >
                    {zh ? c.label_zh : c.label_en} ({c.count})
                  </Button>
                ))}
              </div>

              {/* Single-row 8 Mood filter pills */}
              {renderMoodRow(styleMoods, mood, setMood, 'style')}

              {/* Compact Engine filter */}
              {renderEngineRow(
                engine,
                setEngine,
                <span className="text-[11px] text-muted-foreground">
                  {zh ? `显示 ${styles.length} / ${total} 种画风` : `Showing ${styles.length} of ${total}`}
                </span>
              )}
            </div>

            <div className="flex-1 overflow-y-auto p-4 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5 content-start">
              {styles.map(s => {
                const isFeatured = s.featured_rank !== null && s.featured_rank !== undefined;
                const engMeta = engineBadgeMeta(s.recommended_pipeline, zh);
                const pairedCount = s.paired_loras?.length ?? 0;
                const promptPreview = zh ? s.prompt_zh || s.prompt_en : s.prompt_en || s.prompt_zh;
                const exampleText = zh
                  ? s.example_subject_zh || s.example_subject_en || ''
                  : s.example_subject_en || s.example_subject_zh || '';
                const pipelineDiffers = Boolean(
                  currentPipeline && s.recommended_pipeline && currentPipeline !== s.recommended_pipeline
                );

                return (
                  <div
                    key={s.id}
                    role="button"
                    tabIndex={0}
                    onClick={() => {
                      onSelect(s);
                      onClose();
                    }}
                    onKeyDown={e => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        onSelect(s);
                        onClose();
                      }
                    }}
                    data-testid={`style-item-${s.id}`}
                    className={`text-left p-3 rounded-lg bg-card hover:bg-muted/70 border transition flex flex-col justify-between gap-2 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                      isFeatured ? 'border-amber-500/45 bg-amber-500/[0.03]' : 'border-border'
                    }`}
                  >
                    <div className="flex flex-col gap-1.5 min-w-0">
                      <div className="flex items-start justify-between gap-1.5">
                        <span className="text-xs font-semibold text-foreground leading-snug line-clamp-1">
                          {zh ? s.label_zh : s.label_en}
                        </span>
                        {isFeatured && (
                          <Badge
                            variant="outline"
                            className="text-[10px] shrink-0 px-1.5 py-0 gap-0.5 border-amber-500/50 bg-amber-500/10 text-amber-700 dark:text-amber-300"
                          >
                            <Star className="w-2.5 h-2.5 fill-current" />
                            {zh ? '精选' : 'Featured'}
                          </Badge>
                        )}
                      </div>

                      <div className="flex items-center gap-1 flex-wrap">
                        <Badge
                          variant="outline"
                          className={`text-[10px] px-1.5 py-0 ${engMeta.className}`}
                        >
                          {engMeta.label}
                        </Badge>
                        <Badge variant="secondary" className="text-[10px] px-1.5 py-0">
                          {zh ? s.category_zh : s.category_en}
                        </Badge>
                        {pairedCount > 0 && (
                          <Badge variant="outline" className="text-[10px] px-1.5 py-0 gap-0.5">
                            <Layers className="w-2.5 h-2.5" />
                            {zh ? `配对 LoRA ×${pairedCount}` : `Paired LoRA ×${pairedCount}`}
                          </Badge>
                        )}
                      </div>

                      <p className="text-[11px] text-muted-foreground line-clamp-2 leading-relaxed">
                        {promptPreview}
                      </p>
                    </div>

                    {(exampleText || (pipelineDiffers && onSwitchPipeline)) && (
                      <div className="flex items-center justify-between gap-1.5 pt-1.5 border-t border-border/60">
                        {exampleText ? (
                          <button
                            type="button"
                            onClick={e => {
                              e.stopPropagation();
                              onSelect(s);
                              onApplyExample?.(exampleText);
                              onClose();
                            }}
                            className="inline-flex items-center gap-1 text-[11px] text-primary hover:underline truncate"
                            title={exampleText}
                          >
                            <Wand2 className="w-3 h-3 shrink-0" />
                            <span>{zh ? '试示例词' : 'Try example'}</span>
                          </button>
                        ) : (
                          <span />
                        )}

                        {pipelineDiffers && onSwitchPipeline && (
                          <button
                            type="button"
                            onClick={e => {
                              e.stopPropagation();
                              onSwitchPipeline(s.recommended_pipeline);
                              onSelect(s);
                              onClose();
                            }}
                            className="text-[10px] text-muted-foreground hover:text-foreground underline shrink-0"
                          >
                            {zh ? `切至 ${engMeta.label}` : `Switch to ${engMeta.label}`}
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}

              {styles.length === 0 && (
                <p className="text-xs text-muted-foreground col-span-full py-8 text-center">
                  {zh ? '没有找到匹配的画风，换个关键词或放宽筛选条件试试。' : 'No matching styles found. Try another search or clear filters.'}
                </p>
              )}
            </div>
          </>
        )}

        {/* ==================== TAB 2: 48 CURATED RECIPES ==================== */}
        {activeTab === 'presets' && (
          <>
            <div className="px-5 py-3 border-b border-border flex flex-col gap-2 bg-muted/40">
              <div className="relative">
                <Search className="w-4 h-4 absolute left-2.5 top-2 text-muted-foreground" />
                <Input
                  value={presetQuery}
                  onChange={e => setPresetQuery(e.target.value)}
                  placeholder={
                    zh
                      ? '搜索精雕配方（例如：赛璐珞、像素、水墨、电影、四视图、UI...）'
                      : 'Search curated recipes (cel, pixel, ink, cinema, turnaround, UI...)'
                  }
                  data-testid="preset-search-input"
                  className="pl-8 bg-background"
                />
              </div>

              {presetCategories.length > 0 && (
                <div className="flex flex-wrap gap-1">
                  <Button
                    type="button"
                    size="xs"
                    variant={!presetCategory ? 'default' : 'outline'}
                    onClick={() => setPresetCategory('')}
                  >
                    {zh ? '全部分类' : 'All'}
                  </Button>
                  {presetCategories.map(c => (
                    <Button
                      key={c.id}
                      type="button"
                      size="xs"
                      variant={presetCategory === c.id ? 'default' : 'outline'}
                      onClick={() => setPresetCategory(c.id)}
                    >
                      {zh ? c.label_zh : c.label_en} ({c.count})
                    </Button>
                  ))}
                </div>
              )}

              {renderMoodRow(presetMoods, presetMood, setPresetMood, 'preset')}

              {renderEngineRow(
                presetEngine,
                setPresetEngine,
                <span className="text-[11px] text-muted-foreground">
                  {zh ? `共 ${presets.length} / ${presetTotal} 款配方` : `Showing ${presets.length} of ${presetTotal}`}
                </span>
              )}
            </div>

            <div className="flex-1 overflow-y-auto p-4 grid grid-cols-1 md:grid-cols-2 gap-3 content-start">
              {presetLoading && presets.length === 0 ? (
                <p className="text-xs text-muted-foreground col-span-full py-10 text-center">
                  {zh ? '正在加载精雕配方…' : 'Loading curated recipes…'}
                </p>
              ) : presets.length === 0 ? (
                <p className="text-xs text-muted-foreground col-span-full py-10 text-center">
                  {zh ? '没有符合筛选条件的配方。' : 'No recipes match the current filters.'}
                </p>
              ) : (
                presets.map(p => {
                  const rawP = p as CuratedPreset & {
                    label_zh?: string;
                    label_en?: string;
                    summary_zh?: string;
                    summary_en?: string;
                  };
                  const pName = zh
                    ? p.name?.['zh-CN'] || rawP.label_zh || p.id
                    : p.name?.en || rawP.label_en || p.id;
                  const pSummary = zh
                    ? p.summary?.['zh-CN'] || rawP.summary_zh || ''
                    : p.summary?.en || rawP.summary_en || '';
                  const pExample = zh
                    ? p.example_subject?.['zh-CN'] || p.example_subject?.en || ''
                    : p.example_subject?.en || p.example_subject?.['zh-CN'] || '';
                  const engMeta = engineBadgeMeta(p.pipeline, zh);
                  const variants = p.variants ?? [];
                  const activeVariantId = selectedVariants[p.id] ?? defaultVariantIdOf(p);
                  const loraCount = p.loras?.length ?? 0;

                  return (
                    <div
                      key={p.id}
                      data-testid={`preset-card-${p.id}`}
                      className="rounded-lg border border-border bg-card p-3 flex flex-col justify-between gap-2.5"
                    >
                      <div className="flex flex-col gap-1.5">
                        <div className="flex items-start justify-between gap-2">
                          <span className="text-sm font-semibold text-foreground leading-snug">
                            {pName}
                          </span>
                          <div className="flex items-center gap-1 shrink-0 flex-wrap justify-end">
                            <Badge variant="outline" className={`text-[10px] px-1.5 py-0 ${engMeta.className}`}>
                              {engMeta.label}
                            </Badge>
                            {p.aspect && (
                              <Badge variant="secondary" className="text-[10px] px-1.5 py-0 font-mono">
                                {p.aspect}
                              </Badge>
                            )}
                            {loraCount > 0 && (
                              <Badge variant="outline" className="text-[10px] px-1.5 py-0">
                                LoRA ×{loraCount}
                              </Badge>
                            )}
                          </div>
                        </div>

                        <p className="text-xs text-muted-foreground leading-relaxed line-clamp-2">
                          {pSummary}
                        </p>

                        {/* Inline @variant pill selector */}
                        {variants.length > 0 && (
                          <div className="flex items-center gap-1 flex-wrap pt-0.5">
                            {variants.map(v => {
                              const selected = activeVariantId === v.id;
                              return (
                                <button
                                  key={v.id}
                                  type="button"
                                  onClick={() =>
                                    setSelectedVariants(prev => ({ ...prev, [p.id]: v.id }))
                                  }
                                  data-testid={`preset-variant-${p.id}-${v.id}`}
                                  className={`px-2 py-0.5 rounded-full text-[11px] border transition ${
                                    selected
                                      ? 'border-primary bg-primary text-primary-foreground font-medium'
                                      : 'border-border bg-muted/40 text-muted-foreground hover:text-foreground hover:bg-muted'
                                  }`}
                                >
                                  @{variantLabel(v, zh)}
                                </button>
                              );
                            })}
                          </div>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-border/70">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <Button
                            type="button"
                            size="xs"
                            onClick={() => {
                              onSelectPreset?.(p, activeVariantId, false);
                              onClose();
                            }}
                            data-testid={`preset-apply-${p.id}`}
                          >
                            {zh ? '套用此配方' : 'Apply'}
                          </Button>
                          <Button
                            type="button"
                            size="xs"
                            variant="outline"
                            onClick={() => {
                              onSelectPreset?.(p, activeVariantId, true);
                              onClose();
                            }}
                            data-testid={`preset-mix-${p.id}`}
                          >
                            {zh ? '+ 仅混搭画风' : '+ Mix Style'}
                          </Button>
                        </div>

                        {pExample && onApplyExample && (
                          <Button
                            type="button"
                            size="xs"
                            variant="ghost"
                            onClick={() => {
                              onSelectPreset?.(p, activeVariantId, false);
                              onApplyExample(pExample);
                              onClose();
                            }}
                            title={pExample}
                            className="text-primary gap-1"
                          >
                            <Wand2 className="w-3 h-3" />
                            {zh ? '试示例词' : 'Try example'}
                          </Button>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </>
        )}

        {/* ==================== TAB 3: MY PRESETS ==================== */}
        {activeTab === 'custom' && (
          <div className="flex-1 overflow-y-auto p-4 flex flex-col gap-3" data-testid="my-presets-panel">
            {sortedCustomPresets.length === 0 ? (
              <div className="py-16 flex flex-col items-center justify-center text-center gap-2 text-muted-foreground">
                <Bookmark className="w-8 h-8 opacity-60" />
                <p className="text-sm font-medium text-foreground">
                  {zh ? '还没有保存的个人预设' : 'No saved custom presets yet'}
                </p>
                <p className="text-xs max-w-md">
                  {zh
                    ? '在工作台调好画风、积木块、引擎和 LoRA 组合后，点击保存即可在这里随时一键复用。'
                    : 'Tune your style, visual blocks, engine, and LoRA stack in the workbench, then save it here for 1-click reuse.'}
                </p>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {sortedCustomPresets.map(cp => {
                  const pipe = String(cp.recipe?.pipeline || 'krea2');
                  const engMeta = engineBadgeMeta(pipe, zh);
                  const loraCount = Array.isArray(cp.recipe?.loras) ? cp.recipe.loras.length : 0;
                  const promptSnippet = String(cp.recipe?.prompt || cp.recipe?.prompt_zh || '');

                  return (
                    <div
                      key={cp.id}
                      data-testid={`custom-preset-${cp.id}`}
                      className="rounded-lg border border-border bg-card p-3 flex flex-col justify-between gap-2.5"
                    >
                      <div className="flex flex-col gap-1.5 min-w-0">
                        <div className="flex items-start justify-between gap-2">
                          <span className="text-sm font-semibold text-foreground truncate">
                            {cp.name}
                          </span>
                          <div className="flex items-center gap-1 shrink-0">
                            <Badge variant="outline" className={`text-[10px] px-1.5 py-0 ${engMeta.className}`}>
                              {engMeta.label}
                            </Badge>
                            {loraCount > 0 && (
                              <Badge variant="secondary" className="text-[10px] px-1.5 py-0">
                                LoRA ×{loraCount}
                              </Badge>
                            )}
                          </div>
                        </div>
                        {promptSnippet && (
                          <p className="text-xs text-muted-foreground line-clamp-2">{promptSnippet}</p>
                        )}
                      </div>

                      <div className="flex items-center justify-between gap-2 pt-2 border-t border-border/70">
                        <span className="text-[11px] text-muted-foreground">
                          {new Date((cp.updated_at || cp.created_at) * 1000).toLocaleDateString(
                            zh ? 'zh-CN' : 'en-US'
                          )}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <Button
                            type="button"
                            size="xs"
                            onClick={() => {
                              onSelectCustomPreset?.(cp);
                              onClose();
                            }}
                            data-testid={`custom-preset-apply-${cp.id}`}
                          >
                            {zh ? '套用' : 'Apply'}
                          </Button>
                          {onDeleteCustomPreset && (
                            <Button
                              type="button"
                              size="xs"
                              variant="ghost"
                              onClick={() => onDeleteCustomPreset(cp.id)}
                              data-testid={`custom-preset-delete-${cp.id}`}
                              aria-label={zh ? `删除 ${cp.name}` : `Delete ${cp.name}`}
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </Button>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
