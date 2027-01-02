import React, { useEffect, useState } from 'react';
import { Compass, Dices, Sparkles, X } from 'lucide-react';
import { ActionBar } from '@/components/action-bar';
import type { Translate } from '@/components/advanced-settings';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { batchLines, iconLines, loraFamilies, needsPrompt, pipelineIn, reachableMp, settingsFor, sourceUse, usesSecondSource, valueOf, type Form, type Mode } from './catalog';
import { PIPELINES, type Lang } from './i18n';
import type { ArtifactRecord, SelectedLoraEntry, StreamProgress, StudioState } from './types';

export interface RunBarProps {
  t: Translate;
  lang: Lang;
  mode: Mode;
  state: StudioState;
  form: Form;
  source: ArtifactRecord | null;
  masked: boolean;
  /** When the current run started. */
  runningSince: number | null;
  busy: boolean;
  /** There is a result to vary. */
  canVary: boolean;
  onRun: () => void;
  onVary: () => void;
  onChooseSource: () => void;
  onWrite: () => void;
  onPaint: () => void;
  /** Optional live stream progress from worker. */
  progress?: StreamProgress | null;
  /** Multi-take count in concept mode (1, 2, or 4). */
  takeCount?: 1 | 2 | 4;
  /** Called when the user switches the concept take count pill. */
  onTakeCountChange?: (n: 1 | 2 | 4) => void;
  /** Optional cancel handler for the currently running job. */
  onCancel?: () => void;
  /** Optional single-line calm routing pill shown above Generate. */
  routingNote?: string | null;
}

const TAKE_OPTIONS: Array<1 | 2 | 4> = [1, 2, 4];

function localizeStage(raw: string | undefined, lang: Lang): string {
  const label = (raw ?? '').trim();
  if (!label) return '';
  if (PIPELINES[label]) return PIPELINES[label].name[lang];
  if (lang === 'zh-CN') {
    const takeMatch = /^Take\s+(\d+)\s*\/\s*(\d+)$/i.exec(label);
    if (takeMatch) return `第 ${takeMatch[1]}/${takeMatch[2]} 张`;
    const strengthMatch = /^Strength\s+([\d.]+)$/i.exec(label);
    if (strengthMatch) return `强度 ${strengthMatch[1]}`;
    const stageMatch = /^stage[_ ]?(\d+)$/i.exec(label);
    if (stageMatch) return `阶段 ${Number(stageMatch[1]) + 1}`;
    const low = label.toLowerCase();
    if (low === 'queued' || low === 'queue') return '排队中';
    if (low === 'loading' || low === 'loading_model') return '载入模型';
    if (low === 'sampling' || low === 'generating' || low === 'running') return '采样绘制中';
    if (low === 'decoding' || low === 'vae_decode') return '解码图像';
    if (low === 'saving' || low === 'postprocess') return '后处理与保存';
    if (low === 'done' || low === 'completed') return '已完成';
  }
  return label;
}

export function RunBar(props: RunBarProps) {
  const {
    t,
    lang,
    mode,
    state,
    form,
    source,
    masked,
    runningSince,
    busy,
    progress = null,
    takeCount = 1,
    onTakeCountChange,
    onCancel,
    routingNote,
  } = props;
  const zh = lang === 'zh-CN';
  const pipeline = pipelineIn(form, mode, state.pipelines);
  const batch = mode === 'concept' && form.batch;
  const lines = batchLines(form);
  const icons = iconLines(form);
  const settings = settingsFor(mode, pipeline, state.pipelines[mode] ?? []);
  const value = (param: string) => {
    const setting = settings.find(s => s.param === param);
    return setting && valueOf<any>(form, setting);
  };

  const summary = () => {
    const parts: string[] = [];
    if (mode === 'sheet') parts.push(t('sum.sheet'));
    else if (mode === 'edit') parts.push(t(masked ? 'sum.masked' : 'sum.whole'), form.sourceB && usesSecondSource(mode, pipeline) ? String(value('aspect')) : t('sum.follows'));
    else if (mode === 'pixel') {
      const grid = value('pixel_grid');
      parts.push(`${grid}×${grid}`, t('sum.colors', { count: value('max_colors') }));
      if (value('remove_bg')) parts.push(t('sum.transparent'));
    } else if (mode === 'ui') {
      if (pipeline === 'ui_icons') return [t('sum.icons', { count: icons.length }), `${value('pixel_grid')}×${value('pixel_grid')}`, t('sum.transparent')].join(' · ');
      const look = t(`ui_look.${value('ui_look')}`);
      return (pipeline === 'ui_kit' ? [t('sum.parts', { count: (value('ui_parts') as string[]).length }), look, t('sum.transparent')] : [t('sum.one'), String(value('aspect')), look]).join(' · ');
    } else if (mode === 'upscale') parts.push(value('target_mp') ? t('sum.mp', { value: Math.round(reachableMp(value('target_mp'), source)) }) : t('sum.times', { value: value('scale_by') }));
    else parts.push(batch ? t('sum.batch', { count: lines.length }) : takeCount > 1 ? t('run.batch', { count: takeCount }) : t('sum.one'), String(value('aspect')));
    parts.push(PIPELINES[pipeline]?.name[lang] ?? pipeline);
    if (value('fast_8step')) parts.push(t('sum.fast'));
    const families = loraFamilies(mode, pipeline);
    const stackedLoras = (value('loras') as SelectedLoraEntry[] | undefined) ?? [];
    const loras = form.autoRoute ? stackedLoras.length : stackedLoras.filter(l => families.includes(l.family)).length;
    if (loras > 0) parts.push(t('sum.loras', { count: loras }));
    return parts.join(' · ');
  };

  const use = sourceUse(mode, pipeline);
  const blocked =
    use === 'required' && !source
      ? { reason: t('blocked.source'), action: t('source.choose'), onAction: props.onChooseSource }
      : batch && lines.length === 0
        ? { reason: t('blocked.batch'), action: t('blocked.write'), onAction: props.onWrite }
        : (pipeline === 'krea2_inpaint' || pipeline === 'anima_inpaint') && !masked
          ? { reason: t('blocked.mask'), action: t('blocked.paint'), onAction: props.onPaint }
          : pipeline === 'ui_icons'
            ? icons.length === 0
              ? { reason: t('blocked.icons'), action: t('blocked.write'), onAction: props.onWrite }
              : null
          : !batch && (needsPrompt(mode) || (use === 'optional' && !source)) && !form.prompts[mode]?.trim() && !form.style
            ? { reason: t('blocked.prompt'), action: t('blocked.write'), onAction: props.onWrite }
            : null;

  const trimmedRoutingNote = routingNote?.trim() || '';
  const statusNode =
    runningSince !== null || trimmedRoutingNote ? (
      <div className="grid gap-1.5">
        {trimmedRoutingNote && (
          <div
            data-testid="routing-note"
            title={trimmedRoutingNote}
            className="flex min-w-0 items-center gap-1.5 rounded-md border border-border/80 bg-muted/60 px-2 py-1 text-[11px] text-muted-foreground"
          >
            <Compass className="size-3 shrink-0 text-[var(--accent-ink)]" aria-hidden="true" />
            <span className="min-w-0 truncate">{trimmedRoutingNote}</span>
          </div>
        )}
        {runningSince !== null && (
          <Elapsed
            t={t}
            lang={lang}
            since={runningSince}
            progress={progress}
            onCancel={onCancel}
          />
        )}
      </div>
    ) : null;

  const showTakeSelector = mode === 'concept' && Boolean(onTakeCountChange);

  const primaryLabel =
    runningSince !== null
      ? t('run.busy')
      : batch && lines.length > 0
        ? t('run.batch', { count: lines.length })
        : mode === 'concept' && takeCount > 1 && !batch
          ? t('run.batch', { count: takeCount })
          : t('run.go');

  return (
    <ActionBar summary={summary()} blocked={blocked} status={statusNode}>
      {showTakeSelector && (
        <div
          role="group"
          aria-label={zh ? '单次生成张数' : 'Number of takes'}
          className="inline-flex h-9 shrink-0 items-center rounded-lg border border-border bg-muted/50 p-0.5"
        >
          {TAKE_OPTIONS.map(n => {
            const active = takeCount === n;
            return (
              <button
                key={n}
                type="button"
                data-testid={`take-count-${n}`}
                aria-pressed={active}
                disabled={busy || batch}
                onClick={() => onTakeCountChange?.(n)}
                title={zh ? `一次生成 ${n} 张候选图` : `Generate ${n} ${n === 1 ? 'take' : 'takes'}`}
                className={cn(
                  'inline-flex h-full items-center justify-center rounded-md px-2 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50',
                  active
                    ? 'bg-card text-foreground shadow-xs'
                    : 'text-muted-foreground hover:text-foreground cursor-pointer',
                )}
              >
                ×{n}
              </button>
            );
          })}
        </div>
      )}
      {props.canVary && !batch && (
        <Button size="lg" variant="outline" disabled={busy || Boolean(blocked)} title={t('run.again.hint')} onClick={props.onVary} data-testid="vary-btn">
          <Dices />
          {t('run.again')}
        </Button>
      )}
      <Button size="lg" disabled={busy || Boolean(blocked)} onClick={props.onRun} data-testid="generate-btn">
        <Sparkles />
        {primaryLabel}
      </Button>
    </ActionBar>
  );
}

function Elapsed({
  t,
  lang,
  since,
  progress,
  onCancel,
}: {
  t: Translate;
  lang: Lang;
  since: number;
  progress: StreamProgress | null;
  onCancel?: () => void;
}) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const elapsedSec = Math.max(0, Math.round((now - since) / 1000));
  const zh = lang === 'zh-CN';
  const stage = localizeStage(progress?.stage_label, lang);
  const hasSteps =
    progress !== null &&
    typeof progress.step === 'number' &&
    typeof progress.max_steps === 'number' &&
    progress.max_steps > 0;

  const pct =
    progress !== null && typeof progress.percent === 'number' && Number.isFinite(progress.percent)
      ? Math.max(0, Math.min(100, Math.round(progress.percent)))
      : hasSteps
        ? Math.max(0, Math.min(100, Math.round((progress!.step! / progress!.max_steps!) * 100)))
        : null;

  const label = hasSteps
    ? [
        stage,
        zh ? `${progress!.step}/${progress!.max_steps} 步` : `${progress!.step}/${progress!.max_steps}`,
        `${elapsedSec}s`,
      ]
        .filter(Boolean)
        .join(' · ')
    : stage
      ? `${stage} · ${t('run.elapsed', { value: elapsedSec })}`
      : t('run.elapsed', { value: elapsedSec });

  return (
    <div className="grid gap-1 text-xs" data-testid="run-progress">
      <div className="flex min-w-0 items-center justify-between gap-2">
        <span className="min-w-0 truncate">{label}</span>
        {onCancel && (
          <Button
            type="button"
            size="xs"
            variant="ghost"
            data-testid="cancel-run-btn"
            onClick={onCancel}
            className="h-5 shrink-0 px-1.5 text-[11px] text-muted-foreground hover:bg-destructive/15 hover:text-destructive"
          >
            <X className="size-3" />
            {zh ? '取消' : 'Cancel'}
          </Button>
        )}
      </div>
      {pct !== null ? (
        <progress className="w-full" value={pct} max={100} />
      ) : (
        <progress className="w-full" />
      )}
    </div>
  );
}
