import React, { useEffect, useState } from 'react';
import { Dices, Sparkles } from 'lucide-react';
import { ActionBar } from '@/components/action-bar';
import type { Translate } from '@/components/advanced-settings';
import { Button } from '@/components/ui/button';
import { batchLines, iconLines, loraFamilies, needsPrompt, pipelineIn, reachableMp, settingsFor, sourceUse, usesSecondSource, valueOf, type Form, type Mode } from './catalog';
import { PIPELINES, type Lang } from './i18n';
import type { ArtifactRecord, SelectedLoraEntry, StudioState } from './types';

interface RunBarProps {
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
}

export function RunBar(props: RunBarProps) {
  const { t, lang, mode, state, form, source, masked, runningSince, busy } = props;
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
    else parts.push(batch ? t('sum.batch', { count: lines.length }) : t('sum.one'), String(value('aspect')));
    parts.push(PIPELINES[pipeline]?.name[lang] ?? pipeline);
    if (value('fast_8step')) parts.push(t('sum.fast'));
    const families = loraFamilies(mode, pipeline);
    const loras = ((value('loras') as SelectedLoraEntry[] | undefined) ?? []).filter(l => families.includes(l.family)).length;
    if (loras > 0) parts.push(t('sum.loras', { count: loras }));
    return parts.join(' · ');
  };

  const use = sourceUse(mode, pipeline);
  const blocked =
    use === 'required' && !source
      ? { reason: t('blocked.source'), action: t('source.choose'), onAction: props.onChooseSource }
      : batch && lines.length === 0
        ? { reason: t('blocked.batch'), action: t('blocked.write'), onAction: props.onWrite }
        : pipeline === 'krea2_inpaint' && !masked
          ? { reason: t('blocked.mask'), action: t('blocked.paint'), onAction: props.onPaint }
          : pipeline === 'ui_icons'
            ? icons.length === 0
              ? { reason: t('blocked.icons'), action: t('blocked.write'), onAction: props.onWrite }
              : null
          : !batch && (needsPrompt(mode) || (use === 'optional' && !source)) && !form.prompts[mode]?.trim() && !form.style
            ? { reason: t('blocked.prompt'), action: t('blocked.write'), onAction: props.onWrite }
            : null;

  return (
    <ActionBar summary={summary()} blocked={blocked} status={runningSince !== null && <Elapsed t={t} since={runningSince} />}>
      {props.canVary && !batch && (
        <Button size="lg" variant="outline" disabled={busy || Boolean(blocked)} title={t('run.again.hint')} onClick={props.onVary} data-testid="vary-btn">
          <Dices />
          {t('run.again')}
        </Button>
      )}
      <Button size="lg" disabled={busy || Boolean(blocked)} onClick={props.onRun} data-testid="generate-btn">
        <Sparkles />
        {runningSince !== null ? t('run.busy') : batch && lines.length > 0 ? t('run.batch', { count: lines.length }) : t('run.go')}
      </Button>
    </ActionBar>
  );
}

function Elapsed({ t, since }: { t: Translate; since: number }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="grid gap-1 text-xs" data-testid="run-progress">
      {t('run.elapsed', { value: Math.max(0, Math.round((now - since) / 1000)) })}
      <progress className="w-full" />
    </div>
  );
}
