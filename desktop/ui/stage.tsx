import React, { useEffect, useRef, useState } from 'react';
import { ArrowRight, ChevronDown, ChevronUp, CircleAlert, CircleCheck, Download, ZoomIn } from 'lucide-react';
import type { Translate } from '@/components/advanced-settings';
import { Button } from '@/components/ui/button';
import { MODES, type Mode } from './catalog';
import { CompareSlider } from './CompareSlider';
import { KitView } from './kit-view';
import { PixelImage } from './pixel-image';
import { QaDrawer } from './QaDrawer';
import { PIPELINES, type Lang } from './i18n';
import { assetUrl, type ArtifactRecord, type QaFixAction, type UiResult } from './types';

export type View = 'preview' | 'kit' | 'compare' | 'mask' | 'panels' | 'graph';
type ZoomLevel = 'fit' | '100' | '200';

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
  /** Optional arbitrary second artifact for A/B compare even without parent_artifact_id. */
  compareOther?: ArtifactRecord | null;
  /** Optional handler invoked when the user clicks a 1-click fix inside QaDrawer. */
  onApplyQaFix?: (fix: QaFixAction) => void;
}

export function Stage(props: StageProps) {
  const {
    t,
    lang,
    views,
    view,
    onViewChange,
    artifact,
    before,
    graph,
    busy,
    onExport,
    onContinue,
    onRedoPart,
    maskEditor,
    compareOther,
    onApplyQaFix,
  } = props;

  const [qaOpen, setQaOpen] = useState(false);
  const [zoom, setZoom] = useState<ZoomLevel>('fit');
  const panBoxRef = useRef<HTMLDivElement | null>(null);
  const panStateRef = useRef<{ active: boolean; x: number; y: number; sl: number; st: number }>({
    active: false,
    x: 0,
    y: 0,
    sl: 0,
    st: 0,
  });

  useEffect(() => {
    setZoom('fit');
  }, [artifact?.id]);

  const isZh = lang === 'zh-CN';
  const made = Boolean(artifact && artifact.mode !== 'import');
  const ui = artifact?.extras?.ui as UiResult | undefined;
  const isPixelUi = Boolean(artifact && ui?.look === 'pixel' && ui.folder);
  const compareBefore = compareOther && compareOther.id !== artifact?.id ? compareOther : before;

  const effectiveViews: View[] =
    compareBefore && artifact && !views.includes('compare')
      ? [
          ...views.slice(0, views.includes('kit') ? 2 : 1),
          'compare',
          ...views.slice(views.includes('kit') ? 2 : 1),
        ]
      : views;

  const canZoomPreview = Boolean(artifact && view === 'preview' && !isPixelUi);
  const cycleZoom = () => {
    setZoom(prev => (prev === 'fit' ? '100' : prev === '100' ? '200' : 'fit'));
  };

  const zoomLabel = zoom === 'fit' ? (isZh ? '适配' : 'Fit') : `${zoom}%`;
  const zoomScale = zoom === '200' ? 2 : 1;

  const onPanPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0 || zoom === 'fit' || !panBoxRef.current) return;
    panStateRef.current = {
      active: true,
      x: e.clientX,
      y: e.clientY,
      sl: panBoxRef.current.scrollLeft,
      st: panBoxRef.current.scrollTop,
    };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const onPanPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const st = panStateRef.current;
    if (!st.active || !panBoxRef.current) return;
    panBoxRef.current.scrollLeft = st.sl - (e.clientX - st.x);
    panBoxRef.current.scrollTop = st.st - (e.clientY - st.y);
  };

  const onPanPointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!panStateRef.current.active) return;
    panStateRef.current.active = false;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
  };

  return (
    <>
      <div className="stage-toolbar">
        {effectiveViews.length > 1 && (
          <div className="flex items-center gap-1" role="group" aria-label={t('view.label')}>
            {effectiveViews.map(id => (
              <Button
                key={id}
                size="xs"
                variant={view === id ? 'secondary' : 'ghost'}
                aria-pressed={view === id}
                onClick={() => onViewChange(id)}
                data-testid={`view-${id}`}
              >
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
            {canZoomPreview && (
              <Button
                size="xs"
                variant={zoom === 'fit' ? 'ghost' : 'secondary'}
                onClick={cycleZoom}
                data-testid="stage-zoom-toggle"
                title={isZh ? '切换缩放（适配 / 100% / 200%）' : 'Toggle zoom (Fit / 100% / 200%)'}
              >
                <ZoomIn className="size-3" />
                {zoomLabel}
              </Button>
            )}
            {made && (
              <button
                type="button"
                onClick={() => setQaOpen(v => !v)}
                aria-expanded={qaOpen}
                className="inline-flex items-center gap-1 shrink-0 rounded-md border border-transparent hover:border-border hover:bg-muted px-1.5 py-0.5 text-xs text-foreground transition-colors"
                data-passed={artifact.qa.passed ?? true}
                title={[t(artifact.qa.passed === false ? 'qa.failed' : 'qa.passed'), ...(artifact.qa.issues ?? [])].join('\n')}
                data-testid="qa-badge"
              >
                {artifact.qa.passed === false ? (
                  <CircleAlert className="size-3.5 text-destructive" />
                ) : (
                  <CircleCheck className="size-3.5 text-emerald-600 dark:text-emerald-400" />
                )}
                {artifact.qa.grade && <span className="font-semibold">{artifact.qa.grade}</span>}
                <span>QA {artifact.qa.total_score ?? 100}</span>
                {qaOpen ? <ChevronUp className="size-3 text-muted-foreground" /> : <ChevronDown className="size-3 text-muted-foreground" />}
              </button>
            )}
            <Button size="xs" variant="outline" onClick={onExport} data-testid="export-btn">
              <Download /> {t(ui?.folder ? 'stage.exportFolder' : 'stage.export')}
            </Button>
          </div>
        )}
      </div>

      {artifact && made && view !== 'mask' && view !== 'graph' && (
        <QaDrawer
          lang={lang}
          qa={artifact.qa}
          open={qaOpen}
          onClose={() => setQaOpen(false)}
          onApplyFix={onApplyQaFix}
        />
      )}

      <div className="stage-view">
        {view === 'mask' ? (
          maskEditor
        ) : view === 'graph' ? (
          <pre data-testid="compiled-graph-json" className="graph-json">
            {JSON.stringify(graph, null, 2)}
          </pre>
        ) : view === 'compare' && artifact && compareBefore ? (
          <CompareSlider key={`${compareBefore.id}:${artifact.id}`} t={t} before={compareBefore} after={artifact} />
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
        ) : isPixelUi && artifact && ui ? (
          <PixelImage
            key={artifact.id}
            cell={ui.make === 'screen' ? 8 : 4}
            src={assetUrl(artifact.image_path)}
            alt={t('mode.ui')}
            data-testid="stage-preview-img"
            className="checker-bg"
          />
        ) : (
          artifact &&
          (zoom === 'fit' ? (
            <img
              src={assetUrl(artifact.extras?.pixel?.preview_path || artifact.image_path)}
              alt={t(`mode.${artifact.mode}`)}
              data-testid="stage-preview-img"
              className={`stage-image checker-bg ${artifact.mode === 'pixel' ? 'pixelated' : ''}`}
            />
          ) : (
            <div
              ref={panBoxRef}
              onPointerDown={onPanPointerDown}
              onPointerMove={onPanPointerMove}
              onPointerUp={onPanPointerUp}
              onPointerCancel={onPanPointerUp}
              className="w-full h-full overflow-auto cursor-grab active:cursor-grabbing rounded-lg border border-border bg-muted/20"
              data-zoom-level={zoom}
            >
              <div className="min-w-full min-h-full grid place-items-center p-2">
                <img
                  src={assetUrl(artifact.extras?.pixel?.preview_path || artifact.image_path)}
                  alt={t(`mode.${artifact.mode}`)}
                  draggable={false}
                  data-testid="stage-preview-img"
                  style={
                    artifact.width > 0 && artifact.height > 0
                      ? {
                          width: `${artifact.width * zoomScale}px`,
                          height: `${artifact.height * zoomScale}px`,
                        }
                      : undefined
                  }
                  className={`max-w-none max-h-none block checker-bg border border-border rounded ${
                    artifact.mode === 'pixel' || zoom === '200' ? 'pixelated' : ''
                  }`}
                />
              </div>
            </div>
          ))
        )}
      </div>

      {/* A sheet of loose pieces is not a picture to go on from. */}
      {artifact && view !== 'mask' && (!ui || ui.make === 'screen') && (
        <div className="chain-bar">
          <span className="flex items-center gap-1 text-xs text-muted-foreground shrink-0">
            {t('stage.next')} <ArrowRight className="size-3.5" />
          </span>
          {MODES.filter(mode => mode !== 'concept').map(mode => (
            <Button
              key={mode}
              size="xs"
              variant="outline"
              disabled={busy}
              onClick={() => onContinue(mode)}
              title={mode === 'pixel' ? t('stage.pixelNext') : mode === 'ui' ? t('stage.uiNext') : t(`mode.${mode}.about`)}
              data-testid={`chain-to-${mode}`}
            >
              {t(`mode.${mode}`)}
            </Button>
          ))}
        </div>
      )}
    </>
  );
}
