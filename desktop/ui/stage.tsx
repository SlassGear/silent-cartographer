import React from 'react';
import { ArrowRight, CircleAlert, CircleCheck, Download } from 'lucide-react';
import type { Translate } from '@/components/advanced-settings';
import { Button } from '@/components/ui/button';
import { MODES, type Mode } from './catalog';
import { CompareSlider } from './CompareSlider';
import { KitView } from './kit-view';
import { PixelImage } from './pixel-image';
import { PIPELINES, type Lang } from './i18n';
import { assetUrl, type ArtifactRecord, type UiResult } from './types';

export type View = 'preview' | 'kit' | 'compare' | 'mask' | 'panels' | 'graph';

interface StageProps {
  t: Translate;
  lang: Lang;
  views: View[];
  view: View;
  onViewChange: (view: View) => void;
  artifact: ArtifactRecord | null;
  before: ArtifactRecord | null;
  graph: unknown;
  busy: boolean;
  onExport: () => void;
  onContinue: (mode: Mode) => void;
  onRedoPart: (partId: string) => void;
  /** Shown in the "mask" view. */
  maskEditor: React.ReactNode;
}

export function Stage(props: StageProps) {
  const { t, lang, views, view, onViewChange, artifact, before, graph, busy, onExport, onContinue, onRedoPart, maskEditor } = props;
  const made = artifact && artifact.mode !== 'import';
  const ui = artifact?.extras?.ui as UiResult | undefined;
  return (
    <>
      <div className="stage-toolbar">
        {views.length > 1 && (
          <div className="flex items-center gap-1" role="group" aria-label={t('view.label')}>
            {views.map(id => (
              <Button key={id} size="xs" variant={view === id ? 'secondary' : 'ghost'} aria-pressed={view === id} onClick={() => onViewChange(id)} data-testid={`view-${id}`}>
                {t(`view.${id}`)}
              </Button>
            ))}
          </div>
        )}
        {artifact && view !== 'mask' && view !== 'graph' && (
          <div className="ml-auto flex items-center gap-2 min-w-0 text-xs text-muted-foreground">
            <span className="truncate" title={made ? artifact.pipeline : undefined}>
              {made && `${PIPELINES[artifact.pipeline]?.name[lang] ?? artifact.pipeline} · `}
              {artifact.width}×{artifact.height}
              {artifact.extras?.pixel && ` · ${t('stage.colors', { count: artifact.extras.pixel.color_count })}`}
            </span>
            {made && (
              <span
                className="flex items-center gap-1 shrink-0"
                data-passed={artifact.qa.passed ?? true}
                title={[t(artifact.qa.passed === false ? 'qa.failed' : 'qa.passed'), ...(artifact.qa.issues ?? [])].join('\n')}
                data-testid="qa-badge"
              >
                {artifact.qa.passed === false ? <CircleAlert className="size-3.5 text-destructive" /> : <CircleCheck className="size-3.5" />}
                QA {artifact.qa.total_score ?? 100}
              </span>
            )}
            <Button size="xs" variant="outline" onClick={onExport} data-testid="export-btn">
              <Download /> {t(ui?.folder ? 'stage.exportFolder' : 'stage.export')}
            </Button>
          </div>
        )}
      </div>

      <div className="stage-view">
        {view === 'mask' ? (
          maskEditor
        ) : view === 'graph' ? (
          <pre data-testid="compiled-graph-json" className="graph-json">
            {JSON.stringify(graph, null, 2)}
          </pre>
        ) : view === 'compare' && artifact && before ? (
          <CompareSlider key={artifact.id} t={t} before={before} after={artifact} />
        ) : view === 'kit' && artifact ? (
          <KitView key={artifact.id} t={t} artifact={artifact} busy={busy} onRedo={onRedoPart} />
        ) : view === 'panels' && artifact ? (
          <div className="panels-grid" data-testid="sheet-panels-grid">
            {Object.entries(artifact.extras.sheet.panels as Record<string, string>).map(([name, path]) => (
              <figure key={name}>
                <img src={assetUrl(path)} alt={t(`panel.${name}`)} className="checker-bg" />
                <figcaption>{t(`panel.${name}`)}</figcaption>
              </figure>
            ))}
          </div>
        ) : artifact && ui?.look === 'pixel' && ui.folder ? (
          <PixelImage key={artifact.id} cell={ui.make === 'screen' ? 8 : 4} src={assetUrl(artifact.image_path)} alt={t('mode.ui')} data-testid="stage-preview-img" className="checker-bg" />
        ) : (
          artifact && (
            <img
              src={assetUrl(artifact.extras?.pixel?.preview_path || artifact.image_path)}
              alt={t(`mode.${artifact.mode}`)}
              data-testid="stage-preview-img"
              className={`stage-image checker-bg ${artifact.mode === 'pixel' ? 'pixelated' : ''}`}
            />
          )
        )}
      </div>

      {/* A sheet of loose pieces is not a picture to go on from. */}
      {artifact && view !== 'mask' && (!ui || ui.make === 'screen') && (
        <div className="chain-bar">
          <span className="flex items-center gap-1 text-xs text-muted-foreground shrink-0">
            {t('stage.next')} <ArrowRight className="size-3.5" />
          </span>
          {MODES.filter(mode => mode !== 'concept').map(mode => (
            <Button key={mode} size="xs" variant="outline" disabled={busy} onClick={() => onContinue(mode)} title={mode === 'pixel' ? t('stage.pixelNext') : mode === 'ui' ? t('stage.uiNext') : t(`mode.${mode}.about`)} data-testid={`chain-to-${mode}`}>
              {t(`mode.${mode}`)}
            </Button>
          ))}
        </div>
      )}
    </>
  );
}
