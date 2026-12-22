import React, { useState } from 'react';
import { ArrowDown, ArrowUp, GripVertical, Trash2 } from 'lucide-react';
import type { Translate } from '@/components/advanced-settings';
import { NumberField } from '@/components/number-field';
import { Button } from '@/components/ui/button';
import { NativeSelect } from '@/components/ui/native-select';
import { familyOf, loraEntry } from './catalog';
import type { LoraRecord, SelectedLoraEntry } from './types';

const LORA_DRAG = 'application/x-cartographer-lora';
export const MAX_LORAS = 5;

interface LoraStackProps {
  t: Translate;
  id: string;
  stack: SelectedLoraEntry[];
  installed: LoraRecord[];
  /** Model families the chosen method loads LoRAs for. */
  families: string[];
  onChange: (stack: SelectedLoraEntry[]) => void;
  onOpenLibrary: () => void;
}

export function LoraStack({ t, id, stack, installed, families, onChange, onOpenLibrary }: LoraStackProps) {
  const [dragged, setDragged] = useState<number | null>(null);
  const [over, setOver] = useState<number | null>(null);
  const free = installed
    .filter(lora => !stack.some(item => item.filename === lora.filename))
    .sort((a, b) => Number(Boolean(b.favorite)) - Number(Boolean(a.favorite)) || (a.display_name || a.filename).localeCompare(b.display_name || b.filename));
  const fits = free.filter(lora => families.includes(familyOf(lora)));
  const others = free.filter(lora => !families.includes(familyOf(lora)));

  const move = (from: number, to: number) => {
    if (to < 0 || to >= stack.length || from === to) return;
    const next = [...stack];
    next.splice(to, 0, ...next.splice(from, 1));
    onChange(next);
  };
  const option = (lora: LoraRecord) => (
    <option key={lora.filename} value={lora.filename}>
      {lora.favorite ? '★ ' : ''}
      {lora.display_name || lora.filename}
    </option>
  );

  return (
    <div className="grid gap-1.5 min-w-0" data-testid="lora-stack-section">
      {stack.length > 0 && <span className="text-xs text-muted-foreground">{t('lora.count', { count: stack.length })}</span>}
      {stack.map((item, index) => {
        const name = item.display_name || item.filename;
        const applies = families.includes(item.family);
        return (
          <div
            key={item.filename}
            className="lora-item"
            data-over={over === index && dragged !== index ? true : undefined}
            data-testid={`lora-item-${index}`}
            draggable
            onDragStart={e => {
              // Dragging inside the number field selects its text.
              if (e.target instanceof Element && e.target.closest('input')) return e.preventDefault();
              e.dataTransfer.setData(LORA_DRAG, item.filename);
              e.dataTransfer.effectAllowed = 'move';
              setDragged(index);
            }}
            onDragOver={e => {
              if (!e.dataTransfer.types.includes(LORA_DRAG)) return;
              e.preventDefault();
              setOver(index);
            }}
            onDrop={e => {
              if (dragged === null) return;
              e.preventDefault();
              move(dragged, index);
            }}
            onDragEnd={() => {
              setDragged(null);
              setOver(null);
            }}
          >
            <div className="flex items-center gap-1 min-w-0">
              <GripVertical className="size-3.5 shrink-0 text-muted-foreground cursor-grab" />
              <span className="min-w-0 flex-1 truncate text-xs" title={item.filename}>
                {name}
              </span>
              <NumberField
                integer={false}
                min={0}
                max={2}
                step={0.05}
                value={item.strength}
                onCommit={strength => onChange(stack.map((x, i) => (i === index ? { ...x, strength } : x)))}
                aria-label={t('lora.strength', { name })}
                className="w-16 h-7 text-xs"
              />
              <Button size="icon-xs" variant="ghost" disabled={index === 0} onClick={() => move(index, index - 1)} aria-label={t('lora.up', { name })} data-testid={`lora-up-${index}`}>
                <ArrowUp />
              </Button>
              <Button size="icon-xs" variant="ghost" disabled={index === stack.length - 1} onClick={() => move(index, index + 1)} aria-label={t('lora.down', { name })} data-testid={`lora-down-${index}`}>
                <ArrowDown />
              </Button>
              <Button size="icon-xs" variant="ghost" onClick={() => onChange(stack.filter((_, i) => i !== index))} aria-label={t('lora.remove', { name })}>
                <Trash2 />
              </Button>
            </div>
            {!applies && <span className="text-[11px] text-[var(--alert-ink)]">{t('lora.mismatch')}</span>}
            {applies && item.base_variant === 'turbo' && item.family === 'zimage' && <span className="setting-hint">{t('lora.turbo')}</span>}
            {applies && item.trigger_word && <span className="setting-hint truncate">{t('lora.trigger', { words: item.trigger_word })}</span>}
          </div>
        );
      })}
      <div className="flex items-center gap-1.5 min-w-0">
        {installed.length === 0 ? (
          <span className="flex-1 text-xs text-muted-foreground">{t('lora.none')}</span>
        ) : (
          <NativeSelect
            id={id}
            size="sm"
            className="flex-1 min-w-0"
            value=""
            disabled={stack.length >= MAX_LORAS || free.length === 0}
            onChange={e => {
              const lora = installed.find(l => l.filename === e.target.value);
              if (lora) onChange([...stack, loraEntry(lora)]);
            }}
            data-testid="add-lora-stack-btn"
          >
            <option value="">{t('lora.add')}</option>
            {fits.length > 0 && <optgroup label={t('lora.fits')}>{fits.map(option)}</optgroup>}
            {others.length > 0 && <optgroup label={t('lora.others')}>{others.map(option)}</optgroup>}
          </NativeSelect>
        )}
        <Button size="xs" variant="outline" onClick={onOpenLibrary} data-testid="sidebar-open-store-btn">
          {t('lora.library')}
        </Button>
      </div>
    </div>
  );
}
