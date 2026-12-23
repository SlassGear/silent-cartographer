import React from 'react';
import type { Translate } from '@/components/advanced-settings';
import { assetUrl, type ArtifactRecord } from './types';

export const ARTIFACT_DRAG = 'application/x-cartographer-artifact';

export const artifactName = (t: Translate, art: ArtifactRecord) => {
  const imported = String(art.recipe?.original_path ?? '').split(/[\\/]/).pop();
  return (art.mode === 'import' && imported) || t(`mode.${art.mode}`);
};

interface HistoryProps {
  t: Translate;
  artifacts: ArtifactRecord[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onDragChange: (dragging: boolean) => void;
}

export function History({ t, artifacts, selectedId, onSelect, onDragChange }: HistoryProps) {
  return (
    <aside className="history" aria-label={t('history.title')} data-testid="history">
      <h2 className="text-xs font-semibold m-0">{t('history.title')}</h2>
      <p className="setting-hint">{t(artifacts.length > 0 ? 'history.hint' : 'history.empty')}</p>
      {artifacts.map(art => (
        <button
          key={art.id}
          type="button"
          draggable
          onDragStart={e => {
            e.dataTransfer.setData(ARTIFACT_DRAG, art.id);
            e.dataTransfer.effectAllowed = 'copy';
            onDragChange(true);
          }}
          onDragEnd={() => onDragChange(false)}
          onClick={() => onSelect(art.id)}
          aria-pressed={art.id === selectedId}
          data-testid={`artifact-card-${art.id}`}
          className="history-card"
        >
          <img
            src={assetUrl(art.extras?.pixel?.preview_path || art.extras?.ui?.true_size_path || art.image_path)}
            alt=""
            draggable={false}
            className={art.mode === 'pixel' ? 'checker-bg pixelated' : 'checker-bg'}
          />
          <span className="flex items-baseline gap-2 min-w-0 text-xs">
            <span className="font-medium truncate">{artifactName(t, art)}</span>
            <span className="ml-auto shrink-0 text-muted-foreground tabular-nums">
              {art.width}×{art.height}
            </span>
          </span>
        </button>
      ))}
    </aside>
  );
}
