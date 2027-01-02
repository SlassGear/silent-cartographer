import React, { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, Check, Plus, Search, Sparkles, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { INFO_POPOVER_OPEN_EVENT, InfoPopover } from '@/components/ui/InfoPopover';
import type { Lang } from '@/i18n';
import { cn } from '@/lib/utils';
import type { VisualBlockItem, VisualBlockRail } from '@/types';

export interface VisualBlockBarProps {
  lang: Lang;
  rails: VisualBlockRail[];
  blocks: VisualBlockItem[];
  selected: string[];
  mode: string;
  onChange: (next: string[]) => void;
}

const FALLBACK_RAIL_META: Record<
  string,
  { label_zh: string; label_en: string; color: string; max_active: number }
> = {
  medium: {
    label_zh: '画材与笔触',
    label_en: 'Medium & Brushwork',
    color: '#38bdf8',
    max_active: 1,
  },
  lighting: {
    label_zh: '光影与氛围',
    label_en: 'Lighting & Atmosphere',
    color: '#f59e0b',
    max_active: 2,
  },
  camera: {
    label_zh: '镜头与构图',
    label_en: 'Camera & Framing',
    color: '#22c55e',
    max_active: 1,
  },
  palette: {
    label_zh: '色彩与情绪',
    label_en: 'Palette & Mood',
    color: '#ec4899',
    max_active: 1,
  },
  finish: {
    label_zh: '质感与工艺',
    label_en: 'Finish & Texture',
    color: '#a855f7',
    max_active: 2,
  },
};

const RAIL_ORDER = ['medium', 'lighting', 'camera', 'palette', 'finish'];

type RawRail = VisualBlockRail & {
  max_select?: number;
  hint_zh?: string;
  hint_en?: string;
};

function railMaxActive(rail: VisualBlockRail | undefined): number {
  if (!rail) return 1;
  const raw = rail as RawRail;
  if (typeof raw.max_active === 'number' && Number.isFinite(raw.max_active)) {
    return Math.max(1, raw.max_active);
  }
  if (typeof raw.max_select === 'number' && Number.isFinite(raw.max_select)) {
    return Math.max(1, raw.max_select);
  }
  return FALLBACK_RAIL_META[rail.id]?.max_active ?? 1;
}

function railLabel(rail: VisualBlockRail | undefined, railId: string, lang: Lang): string {
  if (rail) {
    const label = lang === 'zh-CN' ? rail.label_zh : rail.label_en;
    if (label) return label;
  }
  const fb = FALLBACK_RAIL_META[railId];
  if (fb) return lang === 'zh-CN' ? fb.label_zh : fb.label_en;
  return railId;
}

function railHint(rail: VisualBlockRail | undefined, lang: Lang): string {
  if (!rail) return '';
  const raw = rail as RawRail;
  return lang === 'zh-CN'
    ? raw.question_zh || raw.hint_zh || ''
    : raw.question_en || raw.hint_en || '';
}

function railColor(rail: VisualBlockRail | undefined, railId: string): string {
  return rail?.color || FALLBACK_RAIL_META[railId]?.color || '#3b82f6';
}

interface GuardrailAnalysis {
  offendingIds: Set<string>;
  removeOnFix: Set<string>;
  reasons: string[];
}

export function VisualBlockBar({
  lang,
  rails,
  blocks,
  selected,
  mode,
  onChange,
}: VisualBlockBarProps): React.ReactElement {
  const zh = lang === 'zh-CN';
  const [pickerOpen, setPickerOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [activeRailFilter, setActiveRailFilter] = useState<string>('all');
  const [pickerPos, setPickerPos] = useState<{ left: number; top: number }>({
    left: -9999,
    top: -9999,
  });

  const rootRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const pickerRef = useRef<HTMLDivElement | null>(null);
  const searchRef = useRef<HTMLInputElement | null>(null);
  const pickerId = useId();

  const normalizedRails = useMemo<VisualBlockRail[]>(() => {
    const byId = new Map<string, VisualBlockRail>();
    for (const r of rails) byId.set(r.id, r);
    const ordered: VisualBlockRail[] = [];
    for (const id of RAIL_ORDER) {
      const existing = byId.get(id);
      if (existing) {
        ordered.push(existing);
        byId.delete(id);
      } else {
        const fb = FALLBACK_RAIL_META[id];
        ordered.push({
          id,
          label_zh: fb.label_zh,
          label_en: fb.label_en,
          color: fb.color,
          max_active: fb.max_active,
        });
      }
    }
    for (const extra of byId.values()) ordered.push(extra);
    return ordered;
  }, [rails]);

  const railMap = useMemo(() => {
    const m = new Map<string, VisualBlockRail>();
    for (const r of normalizedRails) m.set(r.id, r);
    return m;
  }, [normalizedRails]);

  const blockMap = useMemo(() => {
    const m = new Map<string, VisualBlockItem>();
    for (const b of blocks) m.set(b.id, b);
    return m;
  }, [blocks]);

  const selectedBlocks = useMemo(
    () =>
      selected
        .map(id => blockMap.get(id))
        .filter((b): b is VisualBlockItem => Boolean(b)),
    [selected, blockMap],
  );

  const selectedSet = useMemo(() => new Set(selected), [selected]);

  const selectedCountByRail = useMemo(() => {
    const counts = new Map<string, number>();
    for (const b of selectedBlocks) {
      counts.set(b.rail, (counts.get(b.rail) ?? 0) + 1);
    }
    return counts;
  }, [selectedBlocks]);

  const guardrail = useMemo<GuardrailAnalysis>(() => {
    const offendingIds = new Set<string>();
    const removeOnFix = new Set<string>();
    const reasons: string[] = [];

    // 1. Unknown IDs
    for (const id of selected) {
      if (!blockMap.has(id)) removeOnFix.add(id);
    }

    // 2. Mode incompatibility
    const incompatibleNames: string[] = [];
    for (const blk of selectedBlocks) {
      if (blk.incompatible_modes?.includes(mode)) {
        offendingIds.add(blk.id);
        removeOnFix.add(blk.id);
        incompatibleNames.push(zh ? blk.label_zh : blk.label_en);
      }
    }
    if (incompatibleNames.length > 0) {
      reasons.push(
        zh
          ? `与当前模式不兼容：${incompatibleNames.join('、')}`
          : `Incompatible with current mode: ${incompatibleNames.join(', ')}`,
      );
    }

    // 3. Rail max_active overflow
    const byRail = new Map<string, VisualBlockItem[]>();
    for (const blk of selectedBlocks) {
      if (removeOnFix.has(blk.id)) continue;
      const list = byRail.get(blk.rail) ?? [];
      list.push(blk);
      byRail.set(blk.rail, list);
    }
    for (const [rId, list] of byRail.entries()) {
      const max = railMaxActive(railMap.get(rId));
      if (list.length > max) {
        for (const extra of list.slice(max)) {
          offendingIds.add(extra.id);
          removeOnFix.add(extra.id);
        }
        reasons.push(
          zh
            ? `「${railLabel(railMap.get(rId), rId, lang)}」最多选 ${max} 项`
            : `${railLabel(railMap.get(rId), rId, lang)} allows at most ${max}`,
        );
      }
    }

    // 4. Pairwise conflicts_with
    const seenPairs = new Set<string>();
    for (let i = 0; i < selectedBlocks.length; i++) {
      const a = selectedBlocks[i];
      if (removeOnFix.has(a.id)) continue;
      for (let j = i + 1; j < selectedBlocks.length; j++) {
        const b = selectedBlocks[j];
        if (removeOnFix.has(b.id)) continue;
        const conflicts =
          Boolean(a.conflicts_with?.includes(b.id)) ||
          Boolean(b.conflicts_with?.includes(a.id));
        if (!conflicts) continue;
        const key = a.id < b.id ? `${a.id}|${b.id}` : `${b.id}|${a.id}`;
        if (seenPairs.has(key)) continue;
        seenPairs.add(key);
        offendingIds.add(a.id);
        offendingIds.add(b.id);
        removeOnFix.add(b.id);
        const nameA = zh ? a.label_zh : a.label_en;
        const nameB = zh ? b.label_zh : b.label_en;
        reasons.push(
          zh ? `「${nameA}」与「${nameB}」风格冲突` : `“${nameA}” conflicts with “${nameB}”`,
        );
      }
    }

    return { offendingIds, removeOnFix, reasons };
  }, [selected, selectedBlocks, blockMap, mode, railMap, lang, zh]);

  useLayoutEffect(() => {
    if (!pickerOpen) return;
    const trigger = triggerRef.current;
    const panel = pickerRef.current;
    if (!trigger || !panel) return;

    const tr = trigger.getBoundingClientRect();
    const pr = panel.getBoundingClientRect();
    const pad = 12;
    const gap = 6;

    const left = Math.max(pad, Math.min(tr.left, window.innerWidth - pr.width - pad));
    const below = tr.bottom + gap;
    const above = tr.top - pr.height - gap;
    const top =
      below + pr.height <= window.innerHeight - pad
        ? below
        : above >= pad
          ? above
          : Math.max(pad, window.innerHeight - pr.height - pad);

    setPickerPos({ left, top });
  }, [pickerOpen, query, activeRailFilter, selected.length]);

  useEffect(() => {
    if (!pickerOpen) return;
    searchRef.current?.focus();

    function onPointerDown(e: MouseEvent) {
      const target = e.target as Node;
      if (
        rootRef.current &&
        !rootRef.current.contains(target) &&
        (!pickerRef.current || !pickerRef.current.contains(target))
      ) {
        setPickerOpen(false);
      }
    }

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        setPickerOpen(false);
        triggerRef.current?.focus();
      }
    }

    function onOtherOpen(e: Event) {
      const detail = (e as CustomEvent<string>).detail;
      if (detail !== pickerId) setPickerOpen(false);
    }

    function onResize() {
      setPickerOpen(false);
    }

    function onScroll(e: Event) {
      if (pickerRef.current?.contains(e.target as Node)) return;
      setPickerOpen(false);
    }

    document.addEventListener('mousedown', onPointerDown, true);
    document.addEventListener('keydown', onKeyDown, true);
    window.addEventListener(INFO_POPOVER_OPEN_EVENT, onOtherOpen);
    window.addEventListener('resize', onResize);
    window.addEventListener('scroll', onScroll, true);

    return () => {
      document.removeEventListener('mousedown', onPointerDown, true);
      document.removeEventListener('keydown', onKeyDown, true);
      window.removeEventListener(INFO_POPOVER_OPEN_EVENT, onOtherOpen);
      window.removeEventListener('resize', onResize);
      window.removeEventListener('scroll', onScroll, true);
    };
  }, [pickerOpen, pickerId]);

  function togglePicker(e: React.MouseEvent) {
    e.stopPropagation();
    const next = !pickerOpen;
    setPickerOpen(next);
    if (next) {
      setQuery('');
      window.dispatchEvent(new CustomEvent(INFO_POPOVER_OPEN_EVENT, { detail: pickerId }));
    }
  }

  function removeBlock(id: string) {
    onChange(selected.filter(x => x !== id));
  }

  function toggleBlock(block: VisualBlockItem) {
    if (selectedSet.has(block.id)) {
      onChange(selected.filter(id => id !== block.id));
      return;
    }

    const rail = railMap.get(block.rail);
    const maxActive = railMaxActive(rail);

    if (maxActive <= 1) {
      // Single-select rail: auto-swap cleanly
      const withoutSameRail = selected.filter(id => blockMap.get(id)?.rail !== block.rail);
      onChange([...withoutSameRail, block.id]);
      return;
    }

    // Multi-select rail: allow toggling up to maxActive
    const currentInRail = selected.filter(id => blockMap.get(id)?.rail === block.rail);
    if (currentInRail.length >= maxActive) {
      return;
    }
    onChange([...selected, block.id]);
  }

  function handleAutoFix() {
    if (guardrail.removeOnFix.size === 0) return;
    onChange(selected.filter(id => !guardrail.removeOnFix.has(id)));
  }

  const groupedBlocks = useMemo(() => {
    const q = query.trim().toLowerCase();
    return normalizedRails
      .filter(rail => activeRailFilter === 'all' || rail.id === activeRailFilter)
      .map(rail => {
        const items = blocks.filter(b => {
          if (b.rail !== rail.id) return false;
          if (!q) return true;
          const haystack = [
            b.label_zh,
            b.label_en,
            b.hint_zh,
            b.hint_en,
            b.prompt_zh,
            b.prompt_en,
            rail.label_zh,
            rail.label_en,
          ]
            .filter(Boolean)
            .join(' ')
            .toLowerCase();
          return haystack.includes(q);
        });
        return { rail, items };
      })
      .filter(group => group.items.length > 0);
  }, [normalizedRails, blocks, query, activeRailFilter]);

  return (
    <div ref={rootRef} data-testid="visual-block-bar" className="grid gap-2">
      {/* Header label + contextual help */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-medium text-foreground">
          <Sparkles className="size-3.5 text-[var(--accent-ink)]" aria-hidden="true" />
          <span>{zh ? '视觉导演积木' : 'Visual Director Blocks'}</span>
          <InfoPopover
            lang={lang}
            title={zh ? '5 轨视觉导演积木' : '5-Rail Visual Director Blocks'}
            body={
              zh
                ? '按画材笔触、光影氛围、镜头构图、色彩情绪、质感工艺 5 条轨道自由组合画面语言。单选轨点选会自动替换，多选轨可叠加至上限。'
                : 'Combine visual direction across 5 color-coded rails: medium, lighting, camera, palette, and finish. Single-select rails auto-swap; multi-select rails stack up to their limit.'
            }
            align="left"
            testId="visual-block-help"
          />
        </div>
        {selectedBlocks.length > 0 && (
          <button
            type="button"
            onClick={() => onChange([])}
            className="text-[11px] text-muted-foreground transition-colors hover:text-foreground cursor-pointer"
          >
            {zh ? '清空' : 'Clear'}
          </button>
        )}
      </div>

      {/* Selected chips + ghost add button */}
      <div className="flex flex-wrap items-center gap-1.5">
        {selectedBlocks.map(block => {
          const rail = railMap.get(block.rail);
          const color = railColor(rail, block.rail);
          const name = zh ? block.label_zh : block.label_en;
          const hint = zh ? block.hint_zh : block.hint_en;
          const rLabel = railLabel(rail, block.rail, lang);
          const hasIssue = guardrail.offendingIds.has(block.id);

          return (
            <span
              key={block.id}
              data-testid={`visual-block-chip-${block.id}`}
              title={`${rLabel}：${hint}`}
              style={
                hasIssue
                  ? undefined
                  : {
                      borderColor: `color-mix(in srgb, ${color} 45%, var(--border))`,
                      backgroundColor: `color-mix(in srgb, ${color} 12%, var(--card))`,
                    }
              }
              className={cn(
                'inline-flex h-6 max-w-full items-center gap-1 rounded-full border px-2 text-[11px] font-medium text-foreground transition-colors',
                hasIssue &&
                  'border-[var(--alert-ink)]/60 bg-[var(--alert-fill)] text-[var(--alert-ink)]',
              )}
            >
              <span
                aria-hidden="true"
                className="h-2 w-2 shrink-0 rounded-full"
                style={{ backgroundColor: color }}
              />
              <span className="truncate">{name}</span>
              <InfoPopover
                lang={lang}
                title={`${name} · ${rLabel}`}
                body={hint}
                ariaLabel={zh ? `查看「${name}」说明` : `About ${name}`}
                align="center"
                className="h-3.5 w-3.5"
              />
              <button
                type="button"
                aria-label={zh ? `移除 ${name}` : `Remove ${name}`}
                title={zh ? `移除 ${name}` : `Remove ${name}`}
                onClick={() => removeBlock(block.id)}
                className="inline-flex size-3.5 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-black/10 hover:text-foreground dark:hover:bg-white/15 cursor-pointer"
              >
                <X className="size-2.5" aria-hidden="true" />
              </button>
            </span>
          );
        })}

        <button
          ref={triggerRef}
          type="button"
          data-testid="ghost-add-block"
          aria-expanded={pickerOpen}
          aria-controls={pickerOpen ? pickerId : undefined}
          onClick={togglePicker}
          className={cn(
            'inline-flex h-6 items-center gap-1 rounded-full border border-dashed border-border bg-transparent px-2.5 text-[11px] font-medium text-muted-foreground transition-colors hover:border-foreground/40 hover:bg-muted/50 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer',
            pickerOpen && 'border-foreground/50 bg-muted/60 text-foreground',
          )}
        >
          <Plus className="size-3" aria-hidden="true" />
          <span>{zh ? '添加积木' : 'Add block'}</span>
        </button>
      </div>

      {/* Inline conflict / mode incompatibility guardrail */}
      {guardrail.reasons.length > 0 && (
        <div
          role="status"
          data-testid="visual-block-guardrail"
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--alert-ink)]/30 bg-[var(--alert-fill)] px-2.5 py-1.5 text-[11px] text-[var(--alert-ink)]"
        >
          <div className="flex min-w-0 flex-1 items-center gap-1.5">
            <AlertTriangle className="size-3.5 shrink-0" aria-hidden="true" />
            <span className="min-w-0 break-words">{guardrail.reasons.join(zh ? '；' : '; ')}</span>
          </div>
          <Button
            type="button"
            size="xs"
            variant="secondary"
            data-testid="visual-block-autofix"
            onClick={handleAutoFix}
          >
            {zh ? '一键修复' : 'Auto-fix'}
          </Button>
        </div>
      )}

      {/* Viewport-clamped 5-rail quick-search picker popover */}
      {pickerOpen && (
        <div
          ref={pickerRef}
          id={pickerId}
          role="dialog"
          aria-label={zh ? '选择视觉导演积木' : 'Choose visual director blocks'}
          data-testid="visual-block-picker"
          style={{ left: pickerPos.left, top: pickerPos.top }}
          onClick={e => e.stopPropagation()}
          className="fixed z-50 flex w-[22rem] max-w-[calc(100vw-24px)] flex-col overflow-hidden rounded-xl border border-border bg-popover text-popover-foreground shadow-xl"
        >
          {/* Search input */}
          <div className="flex items-center gap-1.5 border-b border-border p-2">
            <Search className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
            <Input
              ref={searchRef}
              data-testid="visual-block-search"
              value={query}
              onChange={e => setQuery(e.target.value)}
              placeholder={
                zh
                  ? '搜索画材、光影、镜头、色彩、质感…'
                  : 'Search medium, lighting, camera, palette, finish…'
              }
              className="h-7 border-0 bg-transparent px-1 text-xs shadow-none focus-visible:ring-0"
            />
            {query && (
              <button
                type="button"
                aria-label={zh ? '清空搜索' : 'Clear search'}
                onClick={() => setQuery('')}
                className="inline-flex size-5 items-center justify-center rounded text-muted-foreground hover:bg-muted hover:text-foreground cursor-pointer"
              >
                <X className="size-3" aria-hidden="true" />
              </button>
            )}
          </div>

          {/* Rail quick filter tabs */}
          <div className="flex flex-wrap items-center gap-1 border-b border-border bg-muted/35 px-2 py-1.5">
            <button
              type="button"
              onClick={() => setActiveRailFilter('all')}
              className={cn(
                'inline-flex h-5 items-center rounded-full px-2 text-[10px] font-medium transition-colors cursor-pointer',
                activeRailFilter === 'all'
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:bg-muted hover:text-foreground',
              )}
            >
              {zh ? '全部' : 'All'}
            </button>
            {normalizedRails.map(rail => {
              const active = activeRailFilter === rail.id;
              const count = selectedCountByRail.get(rail.id) ?? 0;
              return (
                <button
                  key={rail.id}
                  type="button"
                  onClick={() => setActiveRailFilter(rail.id)}
                  className={cn(
                    'inline-flex h-5 items-center gap-1 rounded-full px-2 text-[10px] font-medium transition-colors cursor-pointer',
                    active
                      ? 'bg-accent text-foreground ring-1 ring-border'
                      : 'text-muted-foreground hover:bg-muted hover:text-foreground',
                  )}
                >
                  <span
                    aria-hidden="true"
                    className="h-1.5 w-1.5 rounded-full"
                    style={{ backgroundColor: railColor(rail, rail.id) }}
                  />
                  <span>{railLabel(rail, rail.id, lang)}</span>
                  {count > 0 && (
                    <span className="font-mono text-[9px] text-[var(--accent-ink)]">{count}</span>
                  )}
                </button>
              );
            })}
          </div>

          {/* Grouped rail blocks */}
          <div className="max-h-72 overflow-y-auto p-2">
            {groupedBlocks.length === 0 ? (
              <p className="m-0 py-6 text-center text-xs text-muted-foreground">
                {zh ? '没有找到匹配的积木' : 'No matching blocks found'}
              </p>
            ) : (
              <div className="grid gap-3">
                {groupedBlocks.map(({ rail, items }) => {
                  const maxActive = railMaxActive(rail);
                  const currentCount = selectedCountByRail.get(rail.id) ?? 0;
                  const atLimit = maxActive > 1 && currentCount >= maxActive;
                  const color = railColor(rail, rail.id);
                  const rHint = railHint(rail, lang);

                  return (
                    <section key={rail.id} className="grid gap-1.5">
                      <div className="flex items-center justify-between gap-2 px-0.5">
                        <div className="flex min-w-0 items-center gap-1.5">
                          <span
                            aria-hidden="true"
                            className="h-2 w-2 shrink-0 rounded-full"
                            style={{ backgroundColor: color }}
                          />
                          <span className="text-[11px] font-semibold text-foreground">
                            {railLabel(rail, rail.id, lang)}
                          </span>
                        </div>
                        <span className="shrink-0 font-mono text-[10px] text-muted-foreground">
                          {currentCount}/{maxActive}
                        </span>
                      </div>
                      {rHint && (
                        <p className="m-0 px-0.5 text-[10px] leading-snug text-muted-foreground">
                          {rHint}
                        </p>
                      )}
                      <div className="grid grid-cols-1 gap-1">
                        {items.map(block => {
                          const isSelected = selectedSet.has(block.id);
                          const isIncompatible = Boolean(block.incompatible_modes?.includes(mode));
                          const isDisabled = !isSelected && atLimit;
                          const name = zh ? block.label_zh : block.label_en;
                          const hint = zh ? block.hint_zh : block.hint_en;

                          return (
                            <button
                              key={block.id}
                              type="button"
                              disabled={isDisabled}
                              data-testid={`visual-block-opt-${block.id}`}
                              onClick={() => toggleBlock(block)}
                              title={
                                isDisabled
                                  ? zh
                                    ? `本轨最多选 ${maxActive} 项，请先取消已选积木`
                                    : `Max ${maxActive} in this rail — deselect one first`
                                  : hint
                              }
                              style={
                                isSelected
                                  ? {
                                      borderColor: `color-mix(in srgb, ${color} 55%, var(--border))`,
                                      backgroundColor: `color-mix(in srgb, ${color} 14%, var(--card))`,
                                    }
                                  : undefined
                              }
                              className={cn(
                                'flex w-full items-start justify-between gap-2 rounded-lg border border-border/70 bg-card px-2.5 py-1.5 text-left transition-colors',
                                !isDisabled && 'hover:bg-muted/60 cursor-pointer',
                                isDisabled && 'opacity-50 cursor-not-allowed',
                              )}
                            >
                              <div className="min-w-0 flex-1">
                                <div className="flex items-center gap-1.5">
                                  <span className="truncate text-xs font-medium text-foreground">
                                    {name}
                                  </span>
                                  {block.swatch_colors && block.swatch_colors.length > 0 && (
                                    <span className="inline-flex shrink-0 items-center gap-0.5">
                                      {block.swatch_colors.slice(0, 3).map((hex, i) => (
                                        <span
                                          key={`${block.id}-sw-${i}`}
                                          aria-hidden="true"
                                          className="h-2 w-2 rounded-full border border-black/15"
                                          style={{ backgroundColor: hex }}
                                        />
                                      ))}
                                    </span>
                                  )}
                                  {isIncompatible && (
                                    <span className="shrink-0 rounded bg-[var(--alert-fill)] px-1 py-0 text-[9px] font-medium text-[var(--alert-ink)]">
                                      {zh ? '当前模式不建议' : 'Mode mismatch'}
                                    </span>
                                  )}
                                </div>
                                <p className="m-0 mt-0.5 line-clamp-2 text-[10px] leading-snug text-muted-foreground">
                                  {hint}
                                </p>
                              </div>
                              <span
                                aria-hidden="true"
                                className={cn(
                                  'mt-0.5 inline-flex size-4 shrink-0 items-center justify-center rounded-full border',
                                  isSelected
                                    ? 'border-transparent bg-primary text-primary-foreground'
                                    : 'border-border bg-transparent',
                                )}
                              >
                                {isSelected && <Check className="size-2.5" />}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </section>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
