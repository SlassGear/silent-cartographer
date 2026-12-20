import React, { useState } from 'react';
import { assetUrl } from './types';

interface CompareSliderProps {
  beforePath: string;
  afterPath: string;
  beforeLabel?: string;
  afterLabel?: string;
}

export const CompareSlider: React.FC<CompareSliderProps> = ({
  beforePath,
  afterPath,
  beforeLabel = 'Before / Source',
  afterLabel = 'After / Output',
}) => {
  const [split, setSplit] = useState(50);

  return (
    <div className="flex flex-col items-center gap-2 w-full max-w-3xl">
      <div className="relative w-full aspect-[4/3] max-h-[540px] rounded-xl overflow-hidden border border-slate-700 checker-bg select-none">
        <img src={assetUrl(afterPath)} alt="After" className="absolute inset-0 w-full h-full object-contain" />
        <div
          className="absolute inset-0 overflow-hidden"
          style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}
        >
          <img src={assetUrl(beforePath)} alt="Before" className="w-full h-full object-contain" />
        </div>
        <div
          className="absolute top-0 bottom-0 w-0.5 bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.9)] pointer-events-none"
          style={{ left: `${split}%` }}
        />
        <span className="absolute top-2 left-2 bg-black/70 text-[11px] px-2 py-0.5 rounded text-slate-200">{beforeLabel}</span>
        <span className="absolute top-2 right-2 bg-black/70 text-[11px] px-2 py-0.5 rounded text-amber-300">{afterLabel}</span>
      </div>
      <div className="flex items-center gap-3 w-full max-w-md text-xs text-slate-400">
        <span>{beforeLabel}</span>
        <input
          type="range"
          min={0}
          max={100}
          value={split}
          onChange={e => setSplit(Number(e.target.value))}
          data-testid="compare-slider"
          className="flex-1 accent-amber-500"
        />
        <span>{afterLabel}</span>
      </div>
    </div>
  );
};
