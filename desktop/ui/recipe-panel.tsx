import React, { useEffect, useMemo, useState } from 'react';
import { Palette, Save, Sparkles, Workflow, X } from 'lucide-react';
import { AdvancedSettings, SettingRow, controlId, type AdvancedItem, type SettingSpec, type Translate } from '@/components/advanced-settings';
import { NumberField } from '@/components/number-field';
import { Button } from '@/components/ui/button';
import { InfoPopover } from '@/components/ui/InfoPopover';
import { Textarea } from '@/components/ui/textarea';
import { KIT_PARTS, loraFamilies, pipelineIn, promptKey, settingsFor, sourceUse, usesSecondSource, valueOf, type Form, type Mode, type Setting } from './catalog';
import { Choice, Slider } from './controls';
import { artifactName } from './history';
import { PIPELINES, type Lang } from './i18n';
import { LoraPedalboard } from './LoraPedalboard';
import { SourceSlot } from './source-slot';
import { VisualBlockBar } from './VisualBlockBar';
import type { ArtifactRecord, SelectedLoraEntry, StudioState, StyleItem } from './types';

let featuredStylesCache: StyleItem[] | null = null;
const ALLOWED_ZH_WORD = /^(LoRA|LoRAs|MOSS|Krea|Image|MOSS-Image|Z-Image|px|Turbo|Anima|HDR)$/;
function hasCleanZhLabel(label: string): boolean {
  const words = label.match(/[A-Za-z][A-Za-z.-]{2,}/g) ?? [];
  return words.every(w => ALLOWED_ZH_WORD.test(w));
}

const ASPECTS = ['1:1', '16:9', '9:16', '3:2', '2:3', '4:3', '3:4'];
export const PROMPT_ID = 'main-prompt';

/** Settings that the picture itself decides while there is one. */
export const followsPicture = (setting: Pick<Setting, 'param' | 'scope'>, form: Form, pipeline: string, source: ArtifactRecord | null) =>
  setting.param === 'aspect' && ((setting.scope === 'edit' && !(form.sourceB && usesSecondSource('edit', pipeline))) || (setting.scope === 'upscale' && source !== null));

interface RecipePanelProps {
  t: Translate;
  lang: Lang;
  mode: Mode;
  state: StudioState;
  form: Form;
  source: ArtifactRecord | null;
  armed: boolean;
  advancedOpen: boolean;
  onAdvancedOpenChange: (open: boolean) => void;
  onEdit: (change: (form: Form) => Form) => void;
  onReset: (specs: SettingSpec[]) => void;
  onFind: () => void;
  onReveal: (id: string) => void;
  onChooseSource: (role: 'source' | 'source_b') => void;
  onRemoveSource: (role: 'source' | 'source_b') => void;
  onDropFiles: (files: File[], role: 'source' | 'source_b') => void;
  onUseArtifact: (id: string, role: 'source' | 'source_b') => void;
  onBrowseStyles: () => void;
  onOpenLibrary: () => void;
  onCompile: () => void;
  onOpenComfy: () => void;
  focusMode?: 'concise' | 'pro';
  onSaveCustomPreset?: () => void;
  onStrengthSweep?: (loraId: string) => void;
  sweeping?: boolean;
}

export function RecipePanel(props: RecipePanelProps) {
  const { t, lang, mode, state, form, source, armed, onEdit, onReset } = props;
  const pipelines = state.pipelines[mode] ?? [];
  const pipeline = pipelineIn(form, mode, state.pipelines);
  const settings = settingsFor(mode, pipeline, pipelines).filter(s => !followsPicture(s, form, pipeline, source));
  const set = (setting: Setting, value: unknown) => onEdit(f => ({ ...f, values: { ...f.values, [setting.key]: value } }));
  const chinese = settings.find(s => s.param === 'prompt_zh');
  const batch = mode === 'concept' && form.batch;
  const words = promptKey(mode, pipeline);
  const [featuredStyles, setFeaturedStyles] = useState<StyleItem[]>(() => featuredStylesCache ?? []);

  useEffect(() => {
    if (featuredStylesCache) return;
    let active = true;
    window.studio
      .call<{ styles: StyleItem[] }>('styles.search', { featured_only: true, limit: 48 })
      .then(res => {
        const list = res.styles ?? [];
        featuredStylesCache = list;
        if (active) setFeaturedStyles(list);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  const quickStyles = useMemo(() => {
    if (featuredStyles.length === 0) return [];
    const pool = lang === 'zh-CN' ? featuredStyles.filter(s => hasCleanZhLabel(s.label_zh)) : featuredStyles;
    const modeMatches = pool.filter(s => pipelines.includes(s.recommended_pipeline));
    const ordered = [...modeMatches, ...pool.filter(s => !pipelines.includes(s.recommended_pipeline))];
    const picked: StyleItem[] = [];
    const seen = new Set<string>();
    for (const item of ordered) {
      if (seen.has(item.id)) continue;
      seen.add(item.id);
      picked.push(item);
      if (picked.length >= 4) break;
    }
    return picked;
  }, [featuredStyles, pipelines, lang]);

  const control = (setting: Setting): React.ReactNode => {
    const id = controlId(setting.id);
    const value = valueOf<any>(form, setting);
    const change = (next: unknown) => set(setting, next);
    const slider = (min: number, max: number, step: number, format?: (v: number) => string) => (
      <Slider id={id} value={value} min={min} max={max} step={step} format={format} onChange={change} />
    );
    switch (setting.param) {
      case 'aspect':
        return <Choice id={id} value={value} onChange={e => change(e.target.value)} options={[...(mode === 'sheet' ? ['sheet'] : []), ...ASPECTS].map(a => [a, t(`aspect.${a}`)])} data-testid="aspect-select" />;
      case 'pixel_grid':
        return (
          <div className="flex gap-1.5" role="group" aria-label={t(setting.labelKey)}>
            {[32, 64, 128].map(grid => (
              <Button key={grid} id={grid === value ? id : undefined} size="sm" variant={value === grid ? 'secondary' : 'outline'} aria-pressed={value === grid} className="flex-1" onClick={() => change(grid)} data-testid={`pixel-grid-${grid}`}>
                {grid}×{grid}
              </Button>
            ))}
          </div>
        );
      case 'ui_look':
        return (
          <div className="flex gap-1.5" role="group" aria-label={t(setting.labelKey)}>
            {['painted', 'pixel'].map(look => (
              <Button key={look} id={look === value ? id : undefined} size="sm" variant={value === look ? 'secondary' : 'outline'} aria-pressed={value === look} className="flex-1" onClick={() => change(look)} data-testid={`ui-look-${look}`}>
                {t(`ui_look.${look}`)}
              </Button>
            ))}
          </div>
        );
      case 'ui_items':
        return <Textarea id={id} rows={5} value={value} onChange={e => change(e.target.value)} placeholder={t('set.ui_items.placeholder')} data-testid="ui-items-input" />;
      case 'ui_parts': {
        const parts = value as string[];
        return (
          <div className="grid grid-cols-2 gap-1" role="group" aria-label={t(setting.labelKey)}>
            {KIT_PARTS.map((part, index) => (
              <label key={part} className="flex items-center gap-1.5 text-xs min-w-0">
                <input
                  id={index === 0 ? id : undefined}
                  type="checkbox"
                  checked={parts.includes(part)}
                  // A kit has at least one part, so the last one cannot be taken out.
                  disabled={parts.length === 1 && parts[0] === part}
                  onChange={e => change(KIT_PARTS.filter(p => (p === part ? e.target.checked : parts.includes(p))))}
                  className="accent-primary"
                  data-testid={`ui-part-${part}`}
                />
                {t(`part.${part}`)}
              </label>
            ))}
          </div>
        );
      }
      case 'fast_8step':
      case 'full_image_polish':
      case 'remove_bg':
      case 'nsfw':
        return <input id={id} type="checkbox" role="switch" checked={value} onChange={e => change(e.target.checked)} className="switch" data-testid={`${setting.param}-toggle`} />;
      case 'edit_kind':
        return <Choice id={id} value={value} onChange={e => change(e.target.value)} options={['identity', 'general'].map(k => [k, t(`edit_kind.${k}`)])} />;
      case 'scale_by':
        return slider(1.25, 2.5, 0.25, v => t('unit.times', { value: v }));
      case 'target_mp':
        return slider(4, 16, 1, v => t('unit.mp', { value: v }));
      case 'max_colors':
        return slider(8, 64, 1, v => t('unit.colors', { value: v }));
      case 'ref_boost':
        return slider(0.2, 6, 0.1, v => v.toFixed(1));
      case 'ref_boost_a':
        return slider(0.5, 4, 0.1, v => v.toFixed(1));
      case 'grounding_px':
        return slider(0, 1024, 128, v => `${v}px`);
      case 'control_strength':
        return slider(0.2, 1, 0.05, v => v.toFixed(2));
      case 'seed':
        return <NumberField id={id} min={0} max={Number.MAX_SAFE_INTEGER} value={value} onCommit={change} className="h-8 text-xs" data-testid="seed-input" />;
      case 'prompt_zh':
        return <Textarea id={id} rows={3} value={value} onChange={e => change(e.target.value)} className="text-xs" data-testid="prompt-zh-input" />;
      case 'compile':
        return (
          <div className="flex flex-wrap gap-1.5">
            <Button id={id} size="xs" variant="outline" onClick={props.onCompile} data-testid="dry-compile-btn">
              <Workflow /> {t('compile.run')}
            </Button>
            <Button size="xs" variant="outline" disabled={!state.comfy_alive} title={state.comfy_alive ? state.comfy_url : t('comfy.offline')} onClick={props.onOpenComfy} data-testid="open-comfy">
              {t('comfy.native')}
            </Button>
          </div>
        );
      default:
        return null;
    }
  };

  const row = (setting: Setting) => (
    <SettingRow key={setting.id} spec={setting} value={valueOf(form, setting)} t={t} onReset={() => onReset([setting])}>
      {control(setting)}
    </SettingRow>
  );
  const items = settings.find(s => s.param === 'ui_items');
  const common = settings.filter(s => !s.group && s.param !== 'pipeline' && s !== items);
  const advanced: AdvancedItem[] = settings.filter(s => s.group && s.param !== 'loras').map(s => ({ spec: s, value: valueOf(form, s), row: row(s) }));
  const loraStack = (form.values['shared.loras'] as SelectedLoraEntry[] | undefined) ?? [];
  const animaArtists = (form.values['shared.artists'] as string[] | undefined) ?? [];

  const slot = (role: 'source' | 'source_b', label: string, hint: string | undefined, picture: { path: string; caption: string } | null) => (
    <SourceSlot
      t={t}
      label={label}
      hint={hint}
      picture={picture}
      armed={armed}
      settingId={`${mode}.${role}`}
      testId={role === 'source' ? 'source-slot' : 'source-b-slot'}
      onChoose={() => props.onChooseSource(role)}
      onRemove={() => props.onRemoveSource(role)}
      onFiles={files => props.onDropFiles(files, role)}
      onArtifact={id => props.onUseArtifact(id, role)}
      choices={role === 'source_b' ? state.artifacts : []}
    />
  );
  const use = sourceUse(mode, pipeline);
  const pickMethod = (next: string) => set(settings.find(s => s.param === 'pipeline')!, next);
  const promptText = (prefix: string) => t(`${prefix}.${items ? 'ui.icons' : mode}`);

  return (
    <div className="recipe-panel" data-testid="recipe-panel">
      <div className="flex items-center gap-1.5">
        <h1 className="m-0 text-base font-semibold">{t(`mode.${mode}`)}</h1>
        <InfoPopover lang={lang} title={t(`mode.${mode}`)} body={t(`mode.${mode}.about`)} />
      </div>

      {mode === 'ui' && <MethodOptions t={t} lang={lang} mode={mode} pipelines={pipelines} pipeline={pipeline} onPick={pickMethod} label={t('ui.make')} product />}

      {use !== 'none' &&
        slot('source', t(`source.${mode}`), use === 'optional' && !source ? t(mode === 'ui' ? 'source.ui.hint' : 'source.optional') : undefined, source && { path: source.image_path, caption: artifactName(t, source) })}
      {usesSecondSource(mode, pipeline) &&
        slot('source_b', t('source.second'), form.sourceB ? undefined : t('source.second.hint'), form.sourceB && { path: form.sourceB.path, caption: form.sourceB.path.split(/[\\/]/).pop()!.replace(/^source_b_[0-9a-f]{6}_/, '') })}

      {items && row(items)}

      <div className="grid gap-1.5 min-w-0">
        <div className="flex items-center justify-between gap-2">
          <label htmlFor={PROMPT_ID} className="text-sm font-medium">
            {promptText('prompt')}
          </label>
          {mode === 'concept' && (
            <label className="flex items-center gap-1.5 text-xs text-muted-foreground shrink-0">
              <input type="checkbox" checked={form.batch} onChange={e => onEdit(f => ({ ...f, batch: e.target.checked }))} className="accent-primary" data-testid="batch-mode-toggle" />
              {t('prompt.batch')}
            </label>
          )}
        </div>
        {batch ? (
          <Textarea id={PROMPT_ID} rows={6} value={form.batchText} onChange={e => onEdit(f => ({ ...f, batchText: e.target.value }))} placeholder={t('prompt.batch.placeholder')} data-testid="batch-prompts-input" />
        ) : (
          <Textarea
            id={PROMPT_ID}
            rows={items ? 2 : 4}
            value={form.prompts[words] ?? ''}
            onChange={e => onEdit(f => ({ ...f, prompts: { ...f.prompts, [words]: e.target.value } }))}
            placeholder={promptText('prompt.placeholder')}
            data-testid="prompt-input"
          />
        )}
        {!batch && chinese && valueOf(form, chinese) !== '' && (
          <p className="setting-hint text-[var(--alert-ink)]" data-testid="chinese-in-use">
            {t('prompt.chineseUsed')}{' '}
            <button type="button" className="underline" onClick={() => props.onReveal(chinese.id)}>
              {t('prompt.chineseShow')}
            </button>
          </p>
        )}
      </div>

      <div className="grid gap-1.5 min-w-0">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium">{t('style.label')}</span>
          {props.onSaveCustomPreset && (
            <Button size="xs" variant="ghost" className="h-5 px-1.5 text-[11px]" onClick={props.onSaveCustomPreset} data-testid="save-custom-preset-btn">
              <Save className="w-3 h-3" /> {t('style.saveCustom')}
            </Button>
          )}
        </div>
        <div className="flex gap-1.5 min-w-0">
          <Button variant="outline" size="sm" className="flex-1 min-w-0 justify-start" onClick={props.onBrowseStyles} data-testid="open-style-modal-btn">
            <Palette />
            <span className="truncate">{form.style ? (lang === 'zh-CN' ? form.style.label_zh : form.style.label_en) : t('style.none')}</span>
          </Button>
          {form.style && (
            <Button size="icon-sm" variant="ghost" onClick={() => onEdit(f => ({ ...f, style: null }))} aria-label={t('style.clear')} title={t('style.clear')} data-testid="clear-style">
              <X />
            </Button>
          )}
        </div>
        {quickStyles.length > 0 && (
          <div className="flex flex-wrap gap-1 min-w-0" data-testid="quick-style-strip">
            {quickStyles.map(item => {
              const active = form.style?.id === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={active}
                  onClick={() => onEdit(f => ({ ...f, style: active ? null : item }))}
                  data-testid={`quick-style-${item.id}`}
                  className={`max-w-full truncate rounded-full border px-2 py-0.5 text-[11px] transition ${
                    active
                      ? 'border-primary bg-primary/10 text-foreground font-medium'
                      : 'border-border bg-muted/40 text-muted-foreground hover:text-foreground hover:bg-muted'
                  }`}
                >
                  {lang === 'zh-CN' ? item.label_zh : item.label_en}
                </button>
              );
            })}
          </div>
        )}
        {form.style?.recommended_pipeline &&
          form.style.recommended_pipeline !== pipeline &&
          pipelines.includes(form.style.recommended_pipeline) && (
            <button
              type="button"
              onClick={() => pickMethod(form.style!.recommended_pipeline)}
              data-testid="style-switch-engine-pill"
              className="text-left text-[11px] px-2 py-1 rounded-md border border-border bg-muted/60 hover:bg-muted text-foreground flex items-center gap-1.5 transition"
            >
              <Sparkles className="w-3 h-3 shrink-0 text-primary" />
              <span className="truncate">
                {t('style.switchEngine', {
                  name: PIPELINES[form.style.recommended_pipeline]?.name[lang] ?? form.style.recommended_pipeline,
                })}
              </span>
            </button>
          )}
      </div>

      {(props.focusMode === 'pro' || (form.visualBlocks && form.visualBlocks.length > 0)) &&
        state.visual_blocks &&
        (mode === 'concept' || mode === 'style' || mode === 'pose' || mode === 'pixel') && (
          <VisualBlockBar
            lang={lang}
            rails={state.visual_blocks.rails}
            blocks={state.visual_blocks.blocks}
            selected={form.visualBlocks ?? []}
            mode={mode}
            onChange={next => onEdit(f => ({ ...f, visualBlocks: next }))}
          />
        )}

      {(props.focusMode === 'pro' || props.advancedOpen || loraStack.length > 0 || animaArtists.length > 0) &&
        loraFamilies(mode, pipeline).length > 0 && (
          <LoraPedalboard
            lang={lang}
            stack={loraStack}
            installed={state.loras}
            families={loraFamilies(mode, pipeline)}
            autoRoute={Boolean(form.autoRoute)}
            onToggleAutoRoute={v => onEdit(f => ({ ...f, autoRoute: v }))}
            onChange={next => onEdit(f => ({ ...f, values: { ...f.values, 'shared.loras': next } }))}
            onOpenLibrary={props.onOpenLibrary}
            onStrengthSweep={props.onStrengthSweep}
            sweeping={props.sweeping}
            artists={animaArtists}
            onArtistsChange={next => onEdit(f => ({ ...f, values: { ...f.values, 'shared.artists': next } }))}
          />
        )}

      {common.map(row)}
      {pipelines.length > 1 && mode !== 'ui' && <MethodPicker key={mode} t={t} lang={lang} mode={mode} pipelines={pipelines} pipeline={pipeline} onPick={pickMethod} />}

      <AdvancedSettings
        items={advanced}
        groupLabel={group => t(`group.${group}`)}
        open={props.advancedOpen}
        onOpenChange={props.onAdvancedOpenChange}
        onReset={onReset}
        onFind={props.onFind}
        t={t}
      />
    </div>
  );
}

interface MethodPickerProps {
  t: Translate;
  lang: Lang;
  mode: Mode;
  pipelines: string[];
  pipeline: string;
  onPick: (pipeline: string) => void;
}

function MethodPicker({ t, lang, mode, pipelines, pipeline, onPick }: MethodPickerProps) {
  const [open, setOpen] = useState(false);
  const chosen = PIPELINES[pipeline];
  return (
    <div className="setting-row" data-setting-id={`${mode}.pipeline`} data-testid="method">
      <div className="flex items-center gap-2 min-w-0">
        <span className="text-xs font-medium shrink-0">{t('set.pipeline')}</span>
        <span className="text-xs truncate flex-1" title={pipeline} data-testid="method-current" data-pipeline={pipeline}>
          {chosen?.name[lang] ?? pipeline}
        </span>
        <Button id={controlId(`${mode}.pipeline`)} size="xs" variant="ghost" aria-expanded={open} onClick={() => setOpen(!open)} data-testid="method-change">
          {t(open ? 'method.done' : 'method.change')}
        </Button>
      </div>
      {!open && <License t={t} name={pipeline} />}
      {open && <MethodOptions t={t} lang={lang} mode={mode} pipelines={pipelines} pipeline={pipeline} onPick={onPick} label={t('set.pipeline')} />}
    </div>
  );
}

function License({ t, name }: { t: Translate; name: string }) {
  const license = PIPELINES[name]?.license;
  return license ? (
    <span className="license" data-license={license}>
      {t(`license.${license}`)}
    </span>
  ) : null;
}

/** `product`: the options make different things, so none is recommended and the finder leads straight here. */
function MethodOptions({ t, lang, mode, pipelines, pipeline, onPick, label, product }: MethodPickerProps & { label: string; product?: boolean }) {
  return (
    <div className="grid gap-1" role="radiogroup" aria-label={label} data-setting-id={product ? `${mode}.pipeline` : undefined}>
      {pipelines.map((name, index) => (
        <label key={name} className="method-option">
          <input id={product && name === pipeline ? controlId(`${mode}.pipeline`) : undefined} type="radio" name={`method-${mode}`} checked={name === pipeline} onChange={() => onPick(name)} className="accent-primary" data-testid={`method-${name}`} />
          <span className="grid gap-0.5 min-w-0">
            <span className="text-xs font-medium">
              {PIPELINES[name]?.name[lang] ?? name}
              {index === 0 && !product && <span className="recommended">{t('method.recommended')}</span>}
            </span>
            <span className="setting-hint">{PIPELINES[name]?.about[lang]}</span>
            {!product && <code className="setting-raw">{name}</code>}
            <License t={t} name={name} />
          </span>
        </label>
      ))}
    </div>
  );
}
