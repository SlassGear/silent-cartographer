import React from 'react';
import { NativeSelect } from '@/components/ui/native-select';

interface SliderProps {
  id: string;
  value: number;
  min: number;
  max: number;
  step: number;
  format?: (value: number) => string;
  onChange: (value: number) => void;
}

export function Slider({ id, value, min, max, step, format = String, onChange }: SliderProps) {
  return (
    <div className="flex items-center gap-2 min-w-0">
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        aria-valuetext={format(value)}
        onChange={e => onChange(Number(e.target.value))}
        className="flex-1 min-w-0 accent-primary"
      />
      <output htmlFor={id} className="w-20 shrink-0 text-right text-xs tabular-nums">
        {format(value)}
      </output>
    </div>
  );
}

export function Choice({ options, ...props }: { options: Array<[value: string, label: string]> } & Omit<React.ComponentProps<typeof NativeSelect>, 'children'>) {
  return (
    <NativeSelect size="sm" className="w-full" {...props}>
      {options.map(([value, label]) => (
        <option key={value} value={value}>
          {label}
        </option>
      ))}
    </NativeSelect>
  );
}
