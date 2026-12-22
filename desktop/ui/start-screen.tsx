import React from 'react';
import type { Translate } from '@/components/advanced-settings';
import { DropZone } from '@/components/drop-zone';
import { Button } from '@/components/ui/button';
import { MODES, TAKES_IMAGE, type Mode } from './catalog';
import { MODE_ICONS } from './mode-icons';
import type { StudioState } from './types';

interface StartScreenProps {
  t: Translate;
  mode: Mode;
  samples: StudioState['samples'];
  fileDragging: boolean;
  busy: boolean;
  onPick: (mode: Mode) => void;
  onDropFiles: (files: File[], mode: Mode) => void;
  onSample: (id: string) => void;
}

export function StartScreen({ t, mode, samples, fileDragging, busy, onPick, onDropFiles, onSample }: StartScreenProps) {
  return (
    <div className="start-screen" data-testid="start-screen">
      <h2 className="m-0 text-xl font-semibold">{t('start.title')}</h2>
      <p className="setting-hint">{t('start.hint')}</p>
      <div className="start-grid">
        {MODES.map(id => {
          const Icon = MODE_ICONS[id];
          const card = (
            <button type="button" className="start-card" aria-pressed={id === mode} onClick={() => onPick(id)} data-testid={`start-${id}`}>
              <Icon className="size-5" />
              <strong>{t(`mode.${id}`)}</strong>
              <span>{t(`mode.${id}.about`)}</span>
            </button>
          );
          return TAKES_IMAGE.includes(id) ? (
            <DropZone key={id} armed={fileDragging} hint={t('drop.short')} onFiles={files => onDropFiles(files, id)}>
              {card}
            </DropZone>
          ) : (
            <div key={id}>{card}</div>
          );
        })}
      </div>
      <div className="grid gap-1.5">
        <h3 className="m-0 text-sm font-semibold">{t('start.try')}</h3>
        <p className="setting-hint">{t('start.tryHint')}</p>
        <div className="flex flex-wrap gap-1.5">
          {samples.map(sample => (
            <Button key={sample.id} size="sm" variant="outline" disabled={busy} onClick={() => onSample(sample.id)} data-testid={`sample-${sample.id}`}>
              {t(`sample.${sample.id}`)}
            </Button>
          ))}
        </div>
      </div>
    </div>
  );
}
