import React, { useState } from 'react';
import type { Translate } from '@/components/advanced-settings';
import { assetUrl, type ArtifactRecord } from './types';

/** The range input covers the picture, so the divider follows the pointer anywhere and the arrow keys work too. */
export function CompareSlider({ t, before, after }: { t: Translate; before: ArtifactRecord; after: ArtifactRecord }) {
  const [split, setSplit] = useState(50);
  return (
    <div className="compare-frame checker-bg" style={{ '--ar': after.width / after.height } as React.CSSProperties}>
      <img src={assetUrl(after.image_path)} alt="" />
      <img src={assetUrl(before.image_path)} alt="" style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }} />
      <span className="compare-label left-2">{t('stage.before')}</span>
      <span className="compare-label right-2">{t('stage.after')}</span>
      <input
        type="range"
        min={0}
        max={100}
        step={0.5}
        value={split}
        onChange={e => setSplit(Number(e.target.value))}
        aria-label={t('stage.split')}
        title={t('stage.split')}
        data-testid="compare-slider"
      />
      <i className="compare-divider" style={{ left: `${split}%` }} />
    </div>
  );
}
