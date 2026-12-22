import React, { useState } from 'react';
import { Input } from '@/components/ui/input';

interface NumberFieldProps extends Omit<React.ComponentProps<'input'>, 'value' | 'min' | 'max'> {
  value: number;
  min?: number;
  max?: number;
  integer?: boolean;
  onCommit: (value: number) => void;
}

/** Saves on Enter or blur. Out-of-range numbers move to the nearest limit; anything else goes back. */
export function NumberField({ value, min = -Infinity, max = Infinity, integer = true, onCommit, ...rest }: NumberFieldProps) {
  const [draft, setDraft] = useState<string | null>(null);
  const commit = () => {
    if (draft === null) return;
    setDraft(null);
    const parsed = draft.trim() === '' ? Number.NaN : Number(draft);
    if (!Number.isFinite(parsed)) return;
    const next = Math.min(max, Math.max(min, integer ? Math.round(parsed) : parsed));
    if (next !== value) onCommit(next);
  };
  return (
    <Input
      {...rest}
      type="number"
      min={Number.isFinite(min) ? min : undefined}
      max={Number.isFinite(max) ? max : undefined}
      value={draft ?? String(value)}
      onChange={e => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={e => {
        if (e.key === 'Enter') commit();
      }}
    />
  );
}
