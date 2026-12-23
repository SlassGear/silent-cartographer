import React, { useState } from 'react';
import { RefreshCw } from 'lucide-react';
import type { Translate } from '@/components/advanced-settings';
import { Button } from '@/components/ui/button';
import { Slider } from './controls';
import { assetUrl, type ArtifactRecord, type KitPart, type UiResult } from './types';

const STATES = ['normal', 'hover', 'pressed', 'disabled'];
/** Room a piece gets at its drawn size, in screen pixels. */
const ROOM = 200;

interface KitViewProps {
  t: Translate;
  artifact: ArtifactRecord;
  busy: boolean;
  onRedo: (partId: string) => void;
}

/** The pieces as a game would show them: corners keep their size while the sliders stretch the rest. */
export function KitView({ t, artifact, busy, onRedo }: KitViewProps) {
  const [wide, setWide] = useState(1);
  const [tall, setTall] = useState(1);
  const [state, setState] = useState('normal');
  const { folder, look, manifest } = artifact.extras.ui as Required<UiResult>;
  const times = (value: number) => t('unit.times', { value });
  return (
    <div className="kit-view" data-testid="kit-view">
      <div className="kit-controls">
        <div className="flex items-center gap-1" role="group" aria-label={t('kit.state')}>
          {STATES.map(id => (
            <Button key={id} size="xs" variant={state === id ? 'secondary' : 'ghost'} aria-pressed={state === id} onClick={() => setState(id)} data-testid={`kit-state-${id}`}>
              {t(`kit.state.${id}`)}
            </Button>
          ))}
        </div>
        <label className="kit-slider" htmlFor="kit-wide">
          {t('kit.wide')}
          <Slider id="kit-wide" value={wide} min={0.5} max={3} step={0.1} format={times} onChange={setWide} />
        </label>
        <label className="kit-slider" htmlFor="kit-tall">
          {t('kit.tall')}
          <Slider id="kit-tall" value={tall} min={0.5} max={3} step={0.1} format={times} onChange={setTall} />
        </label>
      </div>
      <div className="kit-parts">
        {Object.entries(manifest.parts ?? {}).map(([id, part]) => (
          <figure key={id} className="kit-part" data-testid={`kit-part-${id}`}>
            <Piece part={part} src={`${folder}/${part.states[state] ?? part.file}`} pixel={look === 'pixel'} wide={wide} tall={tall} label={t(`part.${id}`)} />
            <figcaption>
              <span className="grid min-w-0">
                <strong>{t(`part.${id}`)}</strong>
                <span className="setting-hint">{t(`kit.stretch.${part.stretch || 'none'}`)}</span>
              </span>
              <Button size="xs" variant="outline" disabled={busy} onClick={() => onRedo(id)} title={t('kit.redo.hint')} data-testid={`kit-redo-${id}`}>
                <RefreshCw /> {t('kit.redo')}
              </Button>
            </figcaption>
          </figure>
        ))}
      </div>
    </div>
  );
}

function Piece({ part, src, pixel, wide, tall, label }: { part: KitPart; src: string; pixel: boolean; wide: number; tall: number; label: string }) {
  const [drawnWidth, drawnHeight] = part.drawn_size;
  const { top, right, bottom, left } = part.margins;
  const fit = ROOM / Math.max(drawnWidth, drawnHeight);
  // Drawn pixels only look right at whole multiples.
  const scale = pixel ? Math.max(1, Math.floor(fit)) : Math.min(1, fit);
  const side = (axis: string, drawn: number, corners: number, times: number) => (part.stretch.includes(axis) ? Math.max(corners + 1, Math.round(drawn * times)) : drawn) * scale;
  return (
    <div
      role="img"
      aria-label={label}
      className={pixel ? 'pixelated' : undefined}
      style={{
        width: side('x', drawnWidth, left + right, wide),
        height: side('y', drawnHeight, top + bottom, tall),
        borderStyle: 'solid',
        borderWidth: 0,
        borderImageSource: `url("${assetUrl(src)}")`,
        borderImageSlice: `${top} ${right} ${bottom} ${left} fill`,
        borderImageWidth: [top, right, bottom, left].map(v => `${v * scale}px`).join(' '),
      }}
    />
  );
}
