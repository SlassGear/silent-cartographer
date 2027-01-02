import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  GripVertical,
  Scale,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Wand2,
  X,
} from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { NativeSelect } from '@/components/ui/native-select';
import { familyOf, loraEntry } from './catalog';
import type { Lang } from './i18n';
import type { LoraRecord, SelectedLoraEntry } from './types';

export interface LoraPedalboardProps {
  lang: Lang;
  stack: SelectedLoraEntry[];
  installed: LoraRecord[];
  families: string[];
  autoRoute: boolean;
  onToggleAutoRoute: (v: boolean) => void;
  onChange: (next: SelectedLoraEntry[]) => void;
  onOpenLibrary: () => void;
  onStrengthSweep?: (loraId: string) => void;
  sweeping?: boolean;
  artists?: string[];
  onArtistsChange?: (next: string[]) => void;
}

export const MAX_LORAS = 5;
const LORA_DRAG = 'application/x-cartographer-lora';
const MAX_SLOTS_PRO = 5;
const MAX_SLOTS_SIMPLE = 3;

const DISTILL_MARKERS = ['8steps', '8-steps', '8_steps', 'dmd', 'turbo-lora', 'turbo_lora', 'distill'];

const FAMILY_LABELS: Record<string, string> = {
  krea2: 'Krea 2',
  moss: 'MOSS-Image',
  zimage: 'Z-Image',
  anima: 'Anima',
};

const SEMANTIC_SLOTS: Array<{
  role: 'style' | 'format' | 'modifier';
  label_zh: string;
  label_en: string;
  hint_zh: string;
  hint_en: string;
}> = [
  {
    role: 'style',
    label_zh: '主画风',
    label_en: 'Look',
    hint_zh: '决定核心画风与笔触材质',
    hint_en: 'Primary art style and rendering look',
  },
  {
    role: 'format',
    label_zh: '主体格式',
    label_en: 'Format',
    hint_zh: '角色、像素格或构图版式',
    hint_en: 'Character, sprite grid, or layout format',
  },
  {
    role: 'modifier',
    label_zh: '光影微调',
    label_en: 'Modifier',
    hint_zh: '色调、细节或光影氛围加成',
    hint_en: 'Lighting, detail, or atmosphere accent',
  },
];

function snapStep(value: number): number {
  const clamped = Math.max(0, Math.min(1.4, value));
  return Math.round(clamped * 20) / 20;
}

function isDistillEntry(entry: SelectedLoraEntry, installed?: LoraRecord): boolean {
  if (installed?.category?.toLowerCase() === 'speed') return true;
  const blob = `${entry.filename} ${entry.display_name || ''} ${installed?.id || ''}`.toLowerCase();
  return DISTILL_MARKERS.some(tok => blob.includes(tok));
}

function normalizeFamily(fam: string): string {
  const low = (fam || 'krea2').toLowerCase();
  return low.startsWith('zimage') ? 'zimage' : low;
}

interface BudgetComputation {
  status: 'safe' | 'rich' | 'overbake';
  maxSum: number;
  byFamily: Record<string, { sum: number; indices: number[] }>;
  balanced: SelectedLoraEntry[];
}

function computeLocalBudget(stack: SelectedLoraEntry[], installedByFile: Map<string, LoraRecord>): BudgetComputation {
  const byFamily: Record<string, { sum: number; indices: number[] }> = {};
  const balanced: SelectedLoraEntry[] = stack.map(item => ({ ...item }));

  stack.forEach((item, idx) => {
    const strength = Number(item.strength) || 0;
    if (strength <= 0) return;
    const rec = installedByFile.get(item.filename);
    if (isDistillEntry(item, rec)) return;
    const fam = normalizeFamily(item.family);
    if (!byFamily[fam]) byFamily[fam] = { sum: 0, indices: [] };
    byFamily[fam].sum = Math.round((byFamily[fam].sum + strength) * 1000) / 1000;
    byFamily[fam].indices.push(idx);
  });

  let maxSum = 0;
  Object.values(byFamily).forEach(group => {
    if (group.sum > maxSum) maxSum = group.sum;
    if (group.sum > 1.4) {
      const proposed: number[] = group.indices.map((stackIdx, orderIdx) => {
        if (stackIdx === 2) return 0.45;
        return orderIdx === 0 ? 0.75 : 0.45;
      });
      const propSum = proposed.reduce((acc, v) => acc + v, 0);
      const finalVals =
        propSum > 1.35
          ? proposed.map(v => Math.max(0.15, Math.round(((v * 1.35) / propSum) * 20) / 20))
          : proposed.map(v => Math.round(v * 20) / 20);
      group.indices.forEach((stackIdx, i) => {
        balanced[stackIdx] = { ...balanced[stackIdx], strength: finalVals[i] };
      });
    }
  });

  const status: 'safe' | 'rich' | 'overbake' = maxSum <= 1.4 ? 'safe' : maxSum <= 1.65 ? 'rich' : 'overbake';
  return { status, maxSum: Math.round(maxSum * 100) / 100, byFamily, balanced };
}

export const LoraPedalboard: React.FC<LoraPedalboardProps> = ({
  lang,
  stack,
  installed,
  families,
  autoRoute,
  onToggleAutoRoute,
  onChange,
  onOpenLibrary,
  onStrengthSweep,
  sweeping = false,
  artists = [],
  onArtistsChange,
}) => {
  const zh = lang === 'zh-CN';
  const [proMode, setProMode] = useState(stack.length > MAX_SLOTS_SIMPLE);
  const [expandedSlider, setExpandedSlider] = useState<Record<string, boolean>>({});
  const [draggedIdx, setDraggedIdx] = useState<number | null>(null);
  const [dragOver, setDragOver] = useState<number | null>(null);
  const [artistDraft, setArtistDraft] = useState('');

  const addArtistTag = (raw: string) => {
    if (!onArtistsChange) return;
    const parts = raw
      .split(/[,，\s]+/)
      .map(s => s.trim())
      .filter(Boolean)
      .map(s => (s.startsWith('@') ? s : `@${s}`));
    if (parts.length === 0) return;
    const next = Array.from(new Set([...artists, ...parts]));
    onArtistsChange(next);
    setArtistDraft('');
  };

  const removeArtistTag = (tag: string) => {
    onArtistsChange?.(artists.filter(a => a !== tag));
  };

  const effectivePro = proMode || stack.length > MAX_SLOTS_SIMPLE;
  const maxSlots = effectivePro ? MAX_SLOTS_PRO : MAX_SLOTS_SIMPLE;

  const installedByFile = useMemo(() => {
    const map = new Map<string, LoraRecord>();
    installed.forEach(l => map.set(l.filename, l));
    return map;
  }, [installed]);

  const freeLoras = useMemo(() => {
    return installed
      .filter(lora => !stack.some(item => item.filename === lora.filename))
      .sort(
        (a, b) =>
          Number(Boolean(b.favorite)) - Number(Boolean(a.favorite)) ||
          (a.display_name || a.filename).localeCompare(b.display_name || b.filename)
      );
  }, [installed, stack]);

  const fitsLoras = useMemo(() => freeLoras.filter(l => families.includes(familyOf(l))), [freeLoras, families]);
  const otherLoras = useMemo(() => freeLoras.filter(l => !families.includes(familyOf(l))), [freeLoras, families]);

  const budget = useMemo(() => computeLocalBudget(stack, installedByFile), [stack, installedByFile]);

  const updateStrength = (index: number, strength: number) => {
    const nextVal = snapStep(strength);
    onChange(stack.map((x, i) => (i === index ? { ...x, strength: nextVal } : x)));
  };

  const removeAt = (index: number) => {
    onChange(stack.filter((_, i) => i !== index));
  };

  const move = (from: number, to: number) => {
    if (to < 0 || to >= stack.length || from === to) return;
    const next = [...stack];
    next.splice(to, 0, ...next.splice(from, 1));
    onChange(next);
  };

  const addLora = (filename: string) => {
    const found = installed.find(l => l.filename === filename);
    if (!found || stack.length >= MAX_SLOTS_PRO) return;
    onChange([...stack, loraEntry(found)]);
  };

  const renderSelectOption = (lora: LoraRecord) => {
    const famLabel = FAMILY_LABELS[familyOf(lora)] || familyOf(lora);
    return (
      <option key={lora.filename} value={lora.filename}>
        {lora.favorite ? '★ ' : ''}
        {lora.display_name || lora.filename} [{famLabel}]
      </option>
    );
  };

  const renderPedalCard = (item: SelectedLoraEntry, index: number) => {
    const rec = installedByFile.get(item.filename);
    const name = item.display_name || rec?.display_name || item.filename;
    const baseStrength = rec?.recommended_strength ?? 0.85;
    const stops = [
      { key: 'subtle', label: zh ? '轻柔' : 'Subtle', value: snapStep(baseStrength * 0.45) },
      { key: 'balanced', label: zh ? '均衡' : 'Balanced', value: snapStep(baseStrength * 0.85) },
      { key: 'strong', label: zh ? '浓郁' : 'Strong', value: snapStep(baseStrength * 1.0) },
    ];
    const fam = familyOf(item);
    const famLabel = FAMILY_LABELS[fam] || fam;
    const applies = families.includes(fam);
    const slotMeta = SEMANTIC_SLOTS[index];
    const slotTag = slotMeta
      ? zh
        ? slotMeta.label_zh
        : slotMeta.label_en
      : zh
        ? `槽位 ${index + 1}`
        : `Slot ${index + 1}`;
    const sliderOpen = Boolean(expandedSlider[item.filename]);

    return (
      <div
        key={item.filename}
        className="lora-item rounded-lg border border-border bg-background/80 p-2 flex flex-col gap-1.5 min-w-0"
        data-over={dragOver === index && draggedIdx !== index ? true : undefined}
        data-testid={`lora-item-${index}`}
        draggable
        onDragStart={e => {
          if (e.target instanceof Element && e.target.closest('input')) return e.preventDefault();
          e.dataTransfer.setData(LORA_DRAG, item.filename);
          e.dataTransfer.effectAllowed = 'move';
          setDraggedIdx(index);
        }}
        onDragOver={e => {
          if (!e.dataTransfer.types.includes(LORA_DRAG)) return;
          e.preventDefault();
          setDragOver(index);
        }}
        onDrop={e => {
          if (draggedIdx === null) return;
          e.preventDefault();
          move(draggedIdx, index);
          setDraggedIdx(null);
          setDragOver(null);
        }}
        onDragEnd={() => {
          setDraggedIdx(null);
          setDragOver(null);
        }}
      >
        {/* Top line: grip + slot role + LoRA name + family + actions */}
        <div className="flex items-center gap-1 min-w-0">
          <GripVertical className="size-3.5 shrink-0 text-muted-foreground cursor-grab" />
          <Badge variant="outline" className="text-[10px] shrink-0 px-1.5 py-0">
            {slotTag}
          </Badge>
          <span className="min-w-0 flex-1 truncate text-xs font-medium text-foreground" title={item.filename}>
            {name}
          </span>
          <Badge variant="secondary" className="text-[10px] shrink-0 px-1.5 py-0">
            {famLabel}
          </Badge>
          {stack.length > 1 && (
            <>
              <Button
                type="button"
                size="icon-xs"
                variant="ghost"
                disabled={index === 0}
                onClick={() => move(index, index - 1)}
                aria-label={zh ? `上移 ${name}` : `Move ${name} up`}
                data-testid={`lora-up-${index}`}
              >
                <ArrowUp className="w-3 h-3" />
              </Button>
              <Button
                type="button"
                size="icon-xs"
                variant="ghost"
                disabled={index === stack.length - 1}
                onClick={() => move(index, index + 1)}
                aria-label={zh ? `下移 ${name}` : `Move ${name} down`}
                data-testid={`lora-down-${index}`}
              >
                <ArrowDown className="w-3 h-3" />
              </Button>
            </>
          )}
          <Button
            type="button"
            size="icon-xs"
            variant="ghost"
            onClick={() => removeAt(index)}
            aria-label={zh ? `移除 ${name}` : `Remove ${name}`}
          >
            <Trash2 className="w-3 h-3" />
          </Button>
        </div>

        {/* 3-stop segmented strength bar + clickable numeric pill */}
        <div className="flex items-center gap-1 min-w-0">
          <div className="flex-1 grid grid-cols-3 rounded-md border border-border bg-muted/40 p-0.5 gap-0.5">
            {stops.map(st => {
              const active = Math.abs(item.strength - st.value) < 0.03;
              return (
                <button
                  key={st.key}
                  type="button"
                  onClick={() => updateStrength(index, st.value)}
                  className={`text-[11px] py-0.5 px-1 rounded transition font-medium ${
                    active
                      ? 'bg-primary text-primary-foreground'
                      : 'text-muted-foreground hover:text-foreground hover:bg-muted'
                  }`}
                  title={`${st.label} (${st.value.toFixed(2)})`}
                >
                  {st.label}
                </button>
              );
            })}
          </div>
          <button
            type="button"
            onClick={() => setExpandedSlider(prev => ({ ...prev, [item.filename]: !prev[item.filename] }))}
            className={`px-1.5 py-0.5 rounded border text-[11px] font-mono tabular-nums shrink-0 transition ${
              sliderOpen
                ? 'border-primary bg-primary/10 text-primary'
                : 'border-border bg-muted/40 text-foreground hover:bg-muted'
            }`}
            title={zh ? '点击展开精细滑块' : 'Click for fine slider'}
            data-testid={`pedal-strength-pill-${index}`}
          >
            {item.strength.toFixed(2)}
          </button>
        </div>

        {/* Expandable fine slider (0.00 - 1.40, step 0.05) */}
        {sliderOpen && (
          <div className="flex items-center gap-2 pt-0.5 px-0.5">
            <input
              type="range"
              min={0}
              max={1.4}
              step={0.05}
              value={Math.min(1.4, Math.max(0, item.strength))}
              onChange={e => updateStrength(index, Number(e.target.value))}
              aria-label={zh ? `${name} 精细强度` : `${name} fine strength`}
              className="flex-1 accent-primary h-1.5"
              data-testid={`pedal-fine-slider-${index}`}
            />
            <span className="text-[10px] font-mono text-muted-foreground w-8 text-right">
              {item.strength.toFixed(2)}
            </span>
          </div>
        )}

        {/* Engine routing / auto-trigger / strength strip footer */}
        <div className="flex flex-wrap items-center justify-between gap-1.5 pt-0.5">
          <div className="flex flex-wrap items-center gap-1 min-w-0">
            {item.trigger_word && (
              <Badge
                variant="outline"
                className="text-[10px] font-mono max-w-[180px] truncate gap-1"
                title={zh ? `自动注入触发词：${item.trigger_word}` : `Auto-injected trigger: ${item.trigger_word}`}
                data-testid={`pedal-trigger-${index}`}
              >
                <Sparkles className="w-2.5 h-2.5 shrink-0" />
                <span className="truncate">
                  {zh ? `自动触发：${item.trigger_word}` : `Auto-trigger: ${item.trigger_word}`}
                </span>
              </Badge>
            )}

            {!applies && autoRoute && (
              <Badge variant="secondary" className="text-[10px] gap-1">
                <Wand2 className="w-2.5 h-2.5" />
                {zh ? `自动切换 → ${famLabel}` : `Auto-route → ${famLabel}`}
              </Badge>
            )}

            {!applies && !autoRoute && (
              <button
                type="button"
                onClick={() => onToggleAutoRoute(true)}
                className="inline-flex items-center gap-1 text-[10px] text-amber-600 dark:text-amber-400 hover:underline"
              >
                <AlertTriangle className="w-3 h-3 shrink-0" />
                {zh ? `引擎不匹配 · 点此自动匹配 ${famLabel}` : `Engine mismatch · Auto-route ${famLabel}`}
              </button>
            )}
          </div>

          {onStrengthSweep && rec && (
            <Button
              type="button"
              size="xs"
              variant="outline"
              disabled={sweeping}
              onClick={() => onStrengthSweep(rec.id)}
              data-testid="pedal-strength-strip"
              data-lora-id={rec.id}
              className="h-6 text-[10px] px-1.5 shrink-0"
            >
              <SlidersHorizontal className="w-2.5 h-2.5" />
              {sweeping
                ? zh
                  ? '对比中…'
                  : 'Sweeping…'
                : zh
                  ? '强度四连对比'
                  : 'Strength Strip'}
            </Button>
          )}
        </div>
      </div>
    );
  };

  const budgetBarPct = Math.min(100, Math.round((budget.maxSum / 2.0) * 100));
  const budgetTone =
    budget.status === 'overbake'
      ? {
          bar: 'bg-destructive',
          text: 'text-destructive',
          badge: zh ? `过曝风险 (${budget.maxSum.toFixed(2)})` : `Overbake risk (${budget.maxSum.toFixed(2)})`,
        }
      : budget.status === 'rich'
        ? {
            bar: 'bg-amber-500',
            text: 'text-amber-600 dark:text-amber-400',
            badge: zh ? `浓郁 (${budget.maxSum.toFixed(2)})` : `Rich (${budget.maxSum.toFixed(2)})`,
          }
        : {
            bar: 'bg-emerald-500',
            text: 'text-emerald-600 dark:text-emerald-400',
            badge: zh ? `安全 (${budget.maxSum.toFixed(2)})` : `Safe (${budget.maxSum.toFixed(2)})`,
          };

  const emptySimpleSlots = !effectivePro
    ? SEMANTIC_SLOTS.slice(stack.length, MAX_SLOTS_SIMPLE)
    : [];

  return (
    <div className="flex flex-col gap-2 min-w-0" data-testid="lora-pedalboard" data-setting-id="shared.loras">
      <div className="flex flex-col gap-2 min-w-0" data-testid="lora-stack-section">
      {/* Header row: Auto-route engine toggle + count + 3-slot / Pro 5-slot mode switch */}
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <div className="flex items-center gap-2">
          <label
            className="inline-flex items-center gap-1.5 text-[11px] text-foreground cursor-pointer select-none"
            title={
              zh
                ? '开启后，选择任意基模的 LoRA 会自动切换到对应引擎，不会失效'
                : 'Automatically routes to the matching engine for any selected LoRA'
            }
          >
            <input
              type="checkbox"
              className="switch"
              checked={autoRoute}
              onChange={e => onToggleAutoRoute(e.target.checked)}
              data-testid="pedal-auto-route-toggle"
            />
            <span>{zh ? '自动匹配引擎' : 'Auto-route engine'}</span>
          </label>
          {stack.length > 0 && (
            <span className="text-[11px] text-muted-foreground tabular-nums">
              {zh ? `已加载 ${stack.length}/5` : `${stack.length} of 5`}
            </span>
          )}
        </div>

        <Button
          type="button"
          size="xs"
          variant="ghost"
          onClick={() => setProMode(v => !v)}
          disabled={stack.length > MAX_SLOTS_SIMPLE}
          className="h-6 text-[11px] px-1.5 text-muted-foreground"
          data-testid="pedal-mode-toggle"
        >
          {effectivePro
            ? zh
              ? `专家 5 槽 (${stack.length}/5)`
              : `Pro 5-slot (${stack.length}/5)`
            : zh
              ? '切换专家 5 槽'
              : 'Pro 5-slot'}
        </Button>
      </div>

      {/* Same-family weight budget meter (shown when at least 1 non-distill LoRA is active) */}
      {budget.maxSum > 0 && (
        <div
          className="rounded-md border border-border bg-muted/30 px-2 py-1.5 flex flex-col gap-1"
          data-testid="pedal-budget-meter"
        >
          <div className="flex items-center justify-between gap-2 text-[11px]">
            <span className="text-muted-foreground">
              {zh ? '同族权重预算' : 'Family weight budget'}
            </span>
            <div className="flex items-center gap-1.5">
              <span className={`font-medium font-mono text-[11px] ${budgetTone.text}`}>
                {budgetTone.badge}
              </span>
              {budget.maxSum > 1.4 && (
                <Button
                  type="button"
                  size="xs"
                  variant="secondary"
                  onClick={() => onChange(budget.balanced)}
                  data-testid="pedal-auto-balance"
                  className="h-5 px-1.5 text-[10px] gap-1"
                >
                  <Scale className="w-2.5 h-2.5" />
                  {zh ? '自动平衡' : 'Auto-balance'}
                </Button>
              )}
            </div>
          </div>
          <div className="h-1.5 w-full rounded-full bg-muted overflow-hidden">
            <div
              className={`h-full transition-all ${budgetTone.bar}`}
              style={{ width: `${budgetBarPct}%` }}
            />
          </div>
        </div>
      )}

      {/* Loaded LoRA pedals */}
      <div className="flex flex-col gap-1.5 min-w-0">
        {stack.map((item, idx) => renderPedalCard(item, idx))}
      </div>

      {/* Empty semantic slots in 3-slot mode, or single Pro add bar */}
      {installed.length === 0 ? (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-dashed border-border p-2.5 text-xs text-muted-foreground">
          <span>{zh ? '还没有安装 LoRA，可前往精选库挑选。' : 'No LoRAs installed yet.'}</span>
          <Button type="button" size="xs" variant="outline" onClick={onOpenLibrary} data-testid="sidebar-open-store-btn">
            {zh ? '去 LoRA 库' : 'Open Library'}
          </Button>
        </div>
      ) : !effectivePro ? (
        <div className="flex flex-col gap-1.5">
          {emptySimpleSlots.map((slot, offset) => {
            const slotIndex = stack.length + offset;
            return (
              <div
                key={slot.role}
                className="flex items-center gap-1.5 rounded-md border border-dashed border-border px-2 py-1.5 min-w-0"
              >
                <Badge variant="outline" className="text-[10px] shrink-0 text-muted-foreground">
                  {zh ? slot.label_zh : slot.label_en}
                </Badge>
                <NativeSelect
                  size="sm"
                  className="flex-1 min-w-0 h-7 text-xs"
                  value=""
                  disabled={freeLoras.length === 0}
                  onChange={e => addLora(e.target.value)}
                  data-testid={offset === 0 ? 'add-lora-stack-btn' : `add-lora-slot-${slotIndex}`}
                  aria-label={zh ? `为${slot.label_zh}槽位选择 LoRA` : `Pick LoRA for ${slot.label_en} slot`}
                >
                  <option value="">
                    {zh ? `+ 添加${slot.label_zh}…` : `+ Add ${slot.label_en}…`}
                  </option>
                  {autoRoute ? (
                    freeLoras.map(renderSelectOption)
                  ) : (
                    <>
                      {fitsLoras.length > 0 && (
                        <optgroup label={zh ? '匹配当前引擎' : 'Matches current engine'}>
                          {fitsLoras.map(renderSelectOption)}
                        </optgroup>
                      )}
                      {otherLoras.length > 0 && (
                        <optgroup label={zh ? '其他引擎（开启自动匹配可用）' : 'Other engines (enable Auto-route)'}>
                          {otherLoras.map(renderSelectOption)}
                        </optgroup>
                      )}
                    </>
                  )}
                </NativeSelect>
              </div>
            );
          })}
          <div className="flex justify-end">
            <Button type="button" size="xs" variant="outline" onClick={onOpenLibrary} data-testid="sidebar-open-store-btn">
              {zh ? '打开 LoRA 库与商店' : 'Open LoRA Library'}
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex items-center gap-1.5 min-w-0">
          <NativeSelect
            size="sm"
            className="flex-1 min-w-0"
            value=""
            disabled={stack.length >= maxSlots || freeLoras.length === 0}
            onChange={e => addLora(e.target.value)}
            data-testid="add-lora-stack-btn"
          >
            <option value="">
              {stack.length >= maxSlots
                ? zh
                  ? '已达 5 槽上限'
                  : '5-slot limit reached'
                : zh
                  ? '+ 添加 LoRA…'
                  : '+ Add LoRA…'}
            </option>
            {autoRoute ? (
              freeLoras.map(renderSelectOption)
            ) : (
              <>
                {fitsLoras.length > 0 && (
                  <optgroup label={zh ? '匹配当前引擎' : 'Matches current engine'}>
                    {fitsLoras.map(renderSelectOption)}
                  </optgroup>
                )}
                {otherLoras.length > 0 && (
                  <optgroup label={zh ? '其他引擎（开启自动匹配可用）' : 'Other engines (enable Auto-route)'}>
                    {otherLoras.map(renderSelectOption)}
                  </optgroup>
                )}
              </>
            )}
          </NativeSelect>
          <Button type="button" size="xs" variant="outline" onClick={onOpenLibrary} data-testid="sidebar-open-store-btn">
            {zh ? 'LoRA 库' : 'Library'}
          </Button>
        </div>
      )}
      </div>

      {/* Compact Anima @artist tag chip input */}
      {families.includes('anima') && onArtistsChange && (
        <div className="rounded-lg border border-border bg-muted/25 p-2 flex flex-col gap-1.5 min-w-0">
          <div className="flex items-center justify-between gap-1.5 text-[11px]">
            <span className="font-medium text-foreground">
              {zh ? 'Anima 画师标签' : 'Anima @artist tags'}
            </span>
            <span className="text-[10px] text-muted-foreground">
              {zh ? '回车添加' : 'Enter to add'}
            </span>
          </div>
          {artists.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {artists.map(tag => (
                <Badge key={tag} variant="secondary" className="text-[10px] font-mono gap-1 pr-1">
                  <span>{tag}</span>
                  <button
                    type="button"
                    onClick={() => removeArtistTag(tag)}
                    aria-label={zh ? `移除 ${tag}` : `Remove ${tag}`}
                    className="rounded-full hover:bg-muted-foreground/20 p-0.5"
                  >
                    <X className="w-2.5 h-2.5" />
                  </button>
                </Badge>
              ))}
            </div>
          )}
          <input
            type="text"
            value={artistDraft}
            onChange={e => setArtistDraft(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter' || e.key === ',') {
                e.preventDefault();
                addArtistTag(artistDraft);
              } else if (e.key === 'Backspace' && !artistDraft && artists.length > 0) {
                onArtistsChange(artists.slice(0, -1));
              }
            }}
            onBlur={() => {
              if (artistDraft.trim()) addArtistTag(artistDraft);
            }}
            placeholder={zh ? '输入画师名（如 @mika_pikazo）…' : 'Add @artist tag (e.g. @mika_pikazo)…'}
            className="h-7 w-full rounded-md border border-input bg-background px-2 text-xs font-mono focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            data-testid="anima-artist-input"
          />
        </div>
      )}
    </div>
  );
};
