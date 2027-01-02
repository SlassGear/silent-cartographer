import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { FolderPlus, Languages, Layers, Moon, Mountain, ScanEye, SlidersHorizontal, Sun } from 'lucide-react';
import { SettingsFinder, controlId, revealSetting, useFinderShortcut, useStoredFlag, type FinderEntry, type SettingSpec, type Translate } from '@/components/advanced-settings';
import { DropZone, useFileDrag } from '@/components/drop-zone';
import { StatusBar } from '@/components/StatusBar';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { NativeSelect } from '@/components/ui/native-select';
import { AboutDialog } from './about-dialog';
import { BrandLockup } from './brand';
import { CartridgeLoading } from './cartridge-loading';
import {
  EMPTY_FORM,
  MODE_GROUPS,
  TAKES_IMAGE,
  allSettings,
  batchLines,
  buildRecipe,
  familyOf,
  formFromRecipe,
  iconLines,
  isMode,
  loraEntry,
  loraFamilies,
  pipelineIn,
  promptKey,
  settingsFor,
  sourceUse,
  usesSecondSource,
  valueOf,
  type Form,
  type Mode,
} from './catalog';
import { environmentOf } from './environment';
import { ARTIFACT_DRAG, History } from './history';
import { PIPELINES, detectSystemLang, reasonOf, t as translate, type Lang } from './i18n';
import { LoraHub } from './LoraHub';
import { MAX_LORAS } from './LoraPedalboard';
import { MaskCanvas } from './MaskCanvas';
import { MODE_ICONS } from './mode-icons';
import { PROMPT_ID, RecipePanel, followsPicture } from './recipe-panel';
import { RunBar } from './run-bar';
import { Stage, type View } from './stage';
import { StartScreen } from './start-screen';
import { StrengthStripView } from './StrengthStripView';
import { StyleBrowserModal } from './StyleBrowserModal';
import { StyleReverseView } from './StyleReverseView';
import type {
  ArtifactRecord,
  CuratedPreset,
  CustomPresetRecord,
  LoraHubSubtab,
  LoraRecord,
  QaFixAction,
  SelectedLoraEntry,
  StreamProgress,
  StrengthSweepResult,
  StudioState,
  StudioTab,
  StyleItem,
  StyleReverseAnalysis,
} from './types';

type Theme = 'light' | 'dark' | 'slassgear';
type Role = 'source' | 'source_b';

const THEME_KEY = 'silent-cartographer.theme';
const THEMES: Theme[] = ['light', 'dark', 'slassgear'];
const THEME_LABEL = { light: 'themeLight', dark: 'themeDark', slassgear: 'themeSlassgear' };
const THEME_ICON = { light: Sun, dark: Moon, slassgear: Mountain };

const IMAGE_FILE = /\.(png|jpe?g|webp)$/i;
const LORA_FILE = /\.safetensors$/i;
const UNSAFE_MODEL = /\.(ckpt|pt|pth|bin|pkl|pickle)$/i;

function savedTheme(): Theme {
  try {
    const value = localStorage.getItem(THEME_KEY);
    return value === 'dark' || value === 'slassgear' ? value : 'light';
  } catch {
    return 'light';
  }
}

const fileName = (path: string) => path.split(/[\\/]/).pop() ?? path;
const reason = (error: unknown) => String((error as Error)?.message ?? error).replace(/^Error invoking remote method '[^']+': (Error: )?/, '');

export const App: React.FC = () => {
  const [lang, setLang] = useState<Lang>(detectSystemLang);
  const [theme, setTheme] = useState<Theme>(savedTheme);
  const currentTab = useRef<StudioTab>('concept');
  const lastMode = useRef<Mode>('concept');
  const [aboutOpen, setAboutOpen] = useState(false);
  const [state, setState] = useState<StudioState | null>(null);
  const [bootError, setBootError] = useState('');
  const [tab, setTab] = useState<StudioTab>('concept');
  const [loraSubtab, setLoraSubtab] = useState<LoraHubSubtab>('library');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [wantedView, setWantedView] = useState<View>('preview');
  const [graph, setGraph] = useState<unknown>(null);
  const [working, setWorking] = useState(false);
  const [runningSince, setRunningSince] = useState<number | null>(null);
  const [notice, setNotice] = useState<{ text: string; error?: boolean; install?: boolean } | null>(null);
  const [stylesOpen, setStylesOpen] = useState(false);
  const [finderOpen, setFinderOpen] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useStoredFlag('silent-cartographer.advanced-open');
  const [revealId, setRevealId] = useState<string | null>(null);
  const [artifactDragging, setArtifactDragging] = useState(false);
  const [maskEpoch, setMaskEpoch] = useState(0);
  const [focusMode, setFocusMode] = useState<'concise' | 'pro'>('concise');
  const [takeCount, setTakeCount] = useState<1 | 2 | 4>(1);
  const [runProgress, setRunProgress] = useState<StreamProgress | null>(null);
  const streamSeq = useRef(0);
  const activeStreamCall = useRef<number | null>(null);
  const [compareId, setCompareId] = useState<string | null>(null);
  const [sweepResult, setSweepResult] = useState<StrengthSweepResult | null>(null);
  const [sweeping, setSweeping] = useState(false);
  const [reverseAnalysis, setReverseAnalysis] = useState<StyleReverseAnalysis | null>(null);
  const [reverseAnalyzing, setReverseAnalyzing] = useState(false);
  const [vlmProfile, setVlmProfile] = useState('qwen3_vl_4b');

  const t = useCallback<Translate>((key, values) => translate(key, lang, values), [lang]);
  const say = (text: string) => setNotice({ text });
  const complain = (key: string, error?: unknown) => {
    const missing = /Not installed yet: ([\w-]+(?:, [\w-]+)*)/.exec(error ? reason(error) : '')?.[1]?.split(', ');
    if (missing) {
      const names = missing.map(id => state?.models.groups.find(g => g.id === id)).map((g, i) => (g ? (lang === 'zh-CN' ? g.label_zh : g.label) : missing[i]));
      return setNotice({ text: t('failed.missing', { names: names.join(lang === 'zh-CN' ? '、' : ', ') }), error: true, install: true });
    }
    setNotice({ text: error ? `${t(key)}: ${reasonOf(error, lang)}` : t(key), error: true });
  };

  useEffect(() => {
    // The SlassGear theme is a dark theme too, so Tailwind's dark: variants apply to it.
    document.documentElement.classList.toggle('dark', theme !== 'light');
    if (theme === 'slassgear') document.documentElement.dataset.theme = 'slassgear';
    else delete document.documentElement.dataset.theme;
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      // Private storage may be unavailable; the theme then lasts for this window only.
    }
  }, [theme]);
  useEffect(() => {
    currentTab.current = tab;
    if (tab !== 'loras' && tab !== 'reverse') lastMode.current = tab;
  }, [tab]);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  // --- What the person has chosen: one form per project, '' before there is one ---

  const forms = useRef<Record<string, Form>>({});
  const projectId = useRef('');
  const [form, setForm] = useState<Form>(EMPTY_FORM);
  const edit = (change: (form: Form) => Form, project = projectId.current) => {
    const next = change(forms.current[project] ?? EMPTY_FORM);
    forms.current[project] = next;
    if (project === projectId.current) setForm(next);
  };
  const currentForm = () => forms.current[projectId.current] ?? EMPTY_FORM;

  // --- Projects ---

  /** Replies about a project that is no longer on screen must not bring it back. */
  const show = (next: StudioState) => {
    if ((next.active_project?.id ?? '') === projectId.current) setState(next);
  };

  /** Hydrates `form.style` via styles.search when `formFromRecipe()` could not find `recipe.style_id` locally. */
  const hydrateFormStyle = async (
    recipe: Record<string, any> | null | undefined,
    formSnapshot: Form,
    targetProject = projectId.current,
  ) => {
    const sid = recipe?.style_id ? String(recipe.style_id) : '';
    if (!sid || formSnapshot.style?.id === sid) return;
    try {
      const sr = await window.studio.call<{ styles: StyleItem[] }>('styles.search', { query: sid, limit: 10 });
      const matched = sr.styles.find(s => s.id === sid) ?? null;
      if (!matched) return;
      edit(f => (f.style ? f : { ...f, style: matched }), targetProject);
    } catch {
      // Non-fatal: keep recipe usable even if lookup fails.
    }
  };

  /** Puts a project on screen. `keepForm` carries the choices made before it existed. */
  const enter = (next: StudioState, keepForm = false) => {
    const id = next.active_project?.id ?? '';
    if (keepForm) {
      forms.current[id] = currentForm();
      delete forms.current[''];
    } else if (!forms.current[id]) {
      const recipe = next.active_project?.config?.last_recipe ?? {};
      forms.current[id] = formFromRecipe(recipe, next.pipelines, next.artifacts);
      const painted = recipe.mask_image && next.artifacts.find(a => a.image_path === recipe.source_image);
      if (painted) restoreMask(id, painted.id, String(recipe.mask_image));
      void hydrateFormStyle(recipe, forms.current[id], id);
    }
    projectId.current = id;
    setForm(forms.current[id]);
    setState(next);
    setSelectedId(next.artifacts[0]?.id ?? null);
    setGraph(null);
  };

  const openProject = async (id?: string) => {
    try {
      const next = await window.studio.call<StudioState>('state', id ? { project_id: id } : {});
      enter(next);
      const mode = next.active_project?.active_mode ?? 'concept';
      if (isMode(mode)) {
        setTab(mode);
        setWantedView('preview');
      }
    } catch (error) {
      if (state) complain('failed.load', error);
      else setBootError(reasonOf(error, lang));
    }
  };
  useEffect(() => {
    void openProject();
  }, []);

  const refresh = async () => {
    const id = projectId.current;
    const next = await window.studio.call<StudioState>('state', id ? { project_id: id } : {});
    // Without a project on screen the reply is about the newest one; take everything but its work.
    if (id) show(next);
    else setState(now => now && { ...next, active_project: now.active_project, artifacts: now.artifacts });
  };

  // Installing goes on while the person is elsewhere; what the app can do changes when it ends.
  const environment = state && environmentOf(state);
  const latest = useRef(refresh);
  latest.current = refresh;
  useEffect(() => {
    if (!environment) return;
    let running = environment.snapshot.task;
    return environment.subscribe(() => {
      const task = environment.snapshot.task;
      if (running && !task) void latest.current();
      running = task;
    });
  }, [environment]);

  const mode: Mode = tab === 'loras' || tab === 'reverse' ? lastMode.current : tab;
  const createProject = async (name: string, forMode: Mode, keepForm: boolean) => {
    const res = await window.studio.call<{ state: StudioState }>('project.new', { name, mode: forMode });
    enter(res.state, keepForm);
    return res.state;
  };
  const ensureProject = async (name: string, forMode: Mode) => {
    if (!projectId.current) await createProject(name.trim().slice(0, 32) || t('project.untitled'), forMode, true);
    return projectId.current;
  };

  /** One change at a time; `key` names what failed. */
  const attempt = async (key: string, work: () => Promise<void>) => {
    if (working) return setNotice({ text: t('drop.busy'), error: true });
    setWorking(true);
    setNotice(null);
    try {
      await work();
    } catch (error) {
      complain(key, error);
    } finally {
      setWorking(false);
    }
  };

  const artifacts = state?.artifacts ?? [];
  const artifact = artifacts.find(a => a.id === selectedId) ?? artifacts[0] ?? null;
  const source = artifacts.find(a => a.id === state?.active_project?.active_source_artifact_id) ?? null;
  const pipelines = state?.pipelines ?? {};
  const mask = form.mask && form.mask.sourceId === source?.id ? form.mask : null;
  const busy = working || runningSince !== null;

  // --- Navigation ---

  const goTo = (next: StudioTab, view: View = next === 'edit' ? 'mask' : 'preview') => {
    setTab(next);
    setWantedView(view);
    if (artifacts.length === 0) setGraph(null);
    if (next === 'loras' || next === 'reverse' || next === tab || !projectId.current) return;
    window.studio
      .call<StudioState>('project.setMode', { project_id: projectId.current, mode: next })
      .then(show)
      .catch(error => complain('failed.other', error));
  };

  const openLibrary = (subtab: LoraHubSubtab) => {
    setLoraSubtab(subtab);
    setTab('loras');
  };

  // --- Pictures to work on ---

  /** Icons are drawn from words alone, so a picture brought to the UI tab is meant for a kit. */
  const followPicture = (always = false) => {
    if (always || pipelineIn(currentForm(), 'ui', pipelines) === 'ui_icons') edit(f => ({ ...f, values: { ...f.values, 'ui.pipeline': 'ui_kit' } }));
  };

  /** Brings an image file into the project, as the main picture or as the second one. */
  const useImageFile = (path: string, role: Role, target: Mode) =>
    attempt('failed.image', async () => {
      if (target === 'ui') followPicture();
      const name = fileName(path);
      const known = projectId.current;
      const res = await window.studio.call<{ artifact: ArtifactRecord; state: StudioState }>('project.importImage', {
        ...(known ? { project_id: known } : { name: name.replace(/\.[^.]+$/, '').slice(0, 32), mode: target }),
        path,
        role,
        make_active: role === 'source',
      });
      if (known !== projectId.current) return;
      if (!known) enter(res.state, true);
      if (role === 'source_b') edit(f => ({ ...f, sourceB: { id: res.artifact.id, path: res.artifact.image_path } }));
      show(res.state);
      if (role === 'source') setSelectedId(res.artifact.id);
      goTo(target);
    });

  const useArtifact = (id: string, role: Role, target: Mode) => {
    setArtifactDragging(false);
    const picture = artifacts.find(a => a.id === id);
    if (!picture) return;
    if (role === 'source_b') {
      edit(f => ({ ...f, sourceB: { id, path: picture.image_path } }));
      return;
    }
    void attempt('failed.other', async () => {
      show(await window.studio.call<StudioState>('pipeline.chain', { project_id: projectId.current, artifact_id: id, target_mode: target }));
      // Pixel art draws from words alone, and an upscale is better with them, so the words come along.
      if (target === 'pixel' || target === 'upscale') {
        edit(f => {
          const words = String(picture.recipe?.prompt ?? '');
          const now = f.prompts[target]?.trim() ? f.prompts[target] : '';
          // Never replace what the person typed; words that came with an earlier picture may go.
          if (now && now !== f.filled[target]) return f;
          return { ...f, prompts: { ...f.prompts, [target]: words }, filled: { ...f.filled, [target]: words } };
        });
      }
      // A finished screen goes on as the pieces to build it from.
      if (target === 'ui') followPicture(picture.mode === 'ui');
      setSelectedId(id);
      setTab(target);
      setWantedView(target === 'edit' ? 'mask' : 'preview');
    });
  };

  const chooseImage = async (role: Role) => {
    const path = await window.studio.choose('image');
    if (path) void useImageFile(path, role, mode);
  };

  const removeSource = (role: Role) => {
    if (role === 'source_b') return edit(f => ({ ...f, sourceB: null }));
    void attempt('failed.other', async () => {
      show(await window.studio.call<StudioState>('pipeline.clearSource', { project_id: projectId.current }));
    });
  };

  const importLoras = (paths: string[]) =>
    attempt('failed.lora', async () => {
      const added: string[] = [];
      const failed: string[] = [];
      for (const path of paths) {
        try {
          await window.studio.call('loras.import', { path });
          added.push(fileName(path));
        } catch (error) {
          failed.push(`${fileName(path)} (${reasonOf(error, lang)})`);
        }
      }
      if (added.length > 0) {
        await refresh();
        openLibrary('library');
      }
      const parts = [added.length > 0 && t('done.lora', { name: added.join(', ') }), failed.length > 0 && `${t('failed.lora')}: ${failed.join(', ')}`];
      setNotice({ text: parts.filter(Boolean).join(' · '), error: failed.length > 0 });
    });

  const dropFiles = async (files: File[], role: Role, target: Mode | null) => {
    if (working) return setNotice({ text: t('drop.busy'), error: true });
    const file = files.find(f => IMAGE_FILE.test(f.name) || LORA_FILE.test(f.name));
    if (!file) {
      const name = files[0]?.name ?? '';
      setNotice({ text: t(UNSAFE_MODEL.test(name) ? 'drop.unsafe' : 'drop.unsupported', { name }), error: true });
      return;
    }
    const path = window.studio.getDroppedFilePath(file);
    if (!path) {
      setNotice({ text: t('drop.noPath', { name: file.name }), error: true });
      return;
    }
    if (LORA_FILE.test(file.name)) {
      return importLoras(files.filter(f => LORA_FILE.test(f.name)).map(f => window.studio.getDroppedFilePath(f)).filter(Boolean));
    }
    if (!target) return setNotice({ text: t('drop.loraOnly'), error: true });
    await useImageFile(path, role, target);
    if (files.length > 1) setNotice(now => now ?? { text: t('drop.first', { name: file.name }) });
  };
  const fileDragging = useFileDrag(() => setNotice({ text: t('drop.missed'), error: true }));

  // --- Brushed area. It saves itself, so a run first waits for the last save ---

  /** Resolves to false when the area could not be saved. */
  const maskSave = useRef<Promise<boolean>>(Promise.resolve(true));
  const maskTurn = useRef(0);
  const drawing = useRef(false);
  const saveMask = (sourceId: string, dataUrl: string | null) => {
    maskTurn.current++;
    // On the form at once: the save may have to wait for a run, and the strokes must survive a change of tab.
    edit(f => ({ ...f, mask: dataUrl ? { sourceId, path: '', dataUrl } : null }));
    if (!dataUrl) {
      maskSave.current = Promise.resolve(true);
      return;
    }
    const project = projectId.current;
    const still = () => forms.current[project]?.mask?.dataUrl === dataUrl;
    maskSave.current = window.studio
      .call<{ mask_path: string }>('mask.save', { project_id: project, data_url: dataUrl })
      .then(({ mask_path }) => {
        if (still()) edit(f => ({ ...f, mask: { sourceId, path: mask_path, dataUrl } }), project);
        return true;
      })
      .catch(error => {
        if (!still()) return true;
        // Take the strokes away too: a run would silently ignore an area that was not saved.
        edit(f => ({ ...f, mask: null }), project);
        setMaskEpoch(n => n + 1);
        complain('failed.mask', error);
        return false;
      });
  };

  /** Brings back the area of the last run, so that running again still changes only that part. */
  function restoreMask(project: string, sourceId: string, path: string) {
    const turn = maskTurn.current;
    maskSave.current = window.studio
      .call<{ data_url: string }>('mask.load', { project_id: project, path })
      .then(({ data_url }) => {
        if (turn !== maskTurn.current) return true;
        edit(f => ({ ...f, mask: { sourceId, path, dataUrl: data_url } }), project);
        if (project === projectId.current) setMaskEpoch(n => n + 1);
        return true;
      })
      .catch(error => {
        // Told once; the form has no area now, so nothing is left for a run to miss.
        complain('failed.maskLoad', error);
        return true;
      });
  }

  /** Waits for the newest save, also when another stroke ends meanwhile. */
  const maskReady = async () => {
    for (;;) {
      const save = maskSave.current;
      const ok = await save;
      if (save !== maskSave.current) continue;
      if (!ok) maskSave.current = Promise.resolve(true);
      return ok;
    }
  };

  // --- Runs ---

  const cancelActiveRun = () => {
    if (activeStreamCall.current !== null && window.studio.streamCancel) {
      window.studio.streamCancel(activeStreamCall.current);
    } else {
      void window.studio.call('job.cancel', {});
    }
  };

  const run = async (vary = false, takesOverride?: 1 | 2 | 4, modeOverride?: Mode) => {
    if (busy) return;
    if (vary) edit(f => ({ ...f, values: { ...f.values, 'shared.seed': Math.floor(Math.random() * 2 ** 31) } }));
    setRunningSince(Date.now());
    setRunProgress(null);
    setNotice(null);
    try {
      if (!(await maskReady())) return;
      const turn = maskTurn.current;
      const activeMode = modeOverride ?? mode;
      const effectiveTakes = takesOverride ?? takeCount;
      const pipeline = pipelineIn(currentForm(), activeMode, pipelines);
      const words = (pipeline === 'ui_icons' ? iconLines(currentForm())[0] : currentForm().prompts[activeMode]) ?? '';
      const project = await ensureProject(words || batchLines(currentForm())[0] || t(`mode.${activeMode}`), activeMode);
      const chosen = currentForm();
      const recipe = buildRecipe(chosen, activeMode, pipelines, source);
      const batch = activeMode === 'concept' && chosen.batch;
      const multiTake = !batch && activeMode === 'concept' && effectiveTakes > 1;
      const rpcMethod = batch ? 'job.runBatch' : multiTake ? 'job.vary' : 'job.run';
      const rpcParams = batch
        ? { project_id: project, recipe, prompts: batchLines(chosen) }
        : multiTake
          ? { project_id: project, recipe, count: effectiveTakes, strategy: 'safe_creative' }
          : { project_id: project, recipe, parent_artifact_id: recipe.source_image ? source?.id : null };
      let res: { artifact?: ArtifactRecord; artifacts?: ArtifactRecord[]; state: StudioState };
      if (!batch && window.studio.stream) {
        const callId = ++streamSeq.current;
        activeStreamCall.current = callId;
        try {
          res = await window.studio.stream(callId, rpcMethod, rpcParams, p => setRunProgress(p));
        } finally {
          if (activeStreamCall.current === callId) activeStreamCall.current = null;
        }
      } else {
        res = await window.studio.call(rpcMethod, rpcParams);
      }
      if (project !== projectId.current) return;
      show(res.state);
      // Someone who went on to other work, or is brushing, is told instead of being moved.
      if (currentTab.current !== activeMode || drawing.current || turn !== maskTurn.current) return say(t('done.run'));
      setSelectedId((res.artifact ?? res.artifacts?.at(-1))?.id ?? null);
      setWantedView('preview');
    } catch (error) {
      if (String((error as Error)?.message ?? '').toLowerCase().includes('cancel')) {
        say(t('done.cancelled'));
      } else {
        complain('failed.run', error);
      }
    } finally {
      setRunningSince(null);
      setRunProgress(null);
    }
  };

  const redoPart = async (partId: string) => {
    if (busy || !artifact) return;
    const project = projectId.current;
    setRunningSince(Date.now());
    setNotice(null);
    try {
      const recipe = { ...artifact.recipe, ui_from: artifact.id, ui_parts: [partId], seed: Math.floor(Math.random() * 2 ** 31) };
      const res = await window.studio.call<{ artifact: ArtifactRecord; state: StudioState }>('job.run', { project_id: project, recipe, parent_artifact_id: artifact.id });
      if (project !== projectId.current) return;
      show(res.state);
      if (currentTab.current !== mode) return say(t('done.run'));
      setSelectedId(res.artifact.id);
    } catch (error) {
      complain('failed.run', error);
    } finally {
      setRunningSince(null);
    }
  };

  const compile = () =>
    attempt('failed.other', async () => {
      if (!(await maskReady())) return;
      setGraph(await window.studio.call('recipe.compile', { recipe: buildRecipe(currentForm(), mode, pipelines, source) }));
      setWantedView('graph');
    });

  const loadSample = (id: string) =>
    attempt('failed.other', async () => {
      const res = await window.studio.call<{ artifact: ArtifactRecord; state: StudioState }>('project.sample', { sample_id: id });
      enter(res.state);
      setTab(isMode(res.artifact.mode) ? res.artifact.mode : 'concept');
      setWantedView('preview');
    });

  const exportWork = async () => {
    if (!artifact) return;
    try {
      if (artifact.extras?.ui?.folder) {
        const dest = await window.studio.choose('directory');
        if (!dest) return;
        const res = await window.studio.call<{ exported_to: string }>('artifact.exportFolder', { artifact_id: artifact.id, dest_dir: dest });
        return say(t('done.export', { path: res.exported_to }));
      }
      const path = await window.studio.saveAs({ defaultPath: `${artifact.mode}_${artifact.id}.png` });
      if (!path) return;
      await window.studio.call('artifact.export', { artifact_id: artifact.id, dest_path: path });
      say(t('done.export', { path }));
    } catch (error) {
      complain('failed.export', error);
    }
  };

  // --- V2.1 Presets, Style Reverse, QA Auto-Fix, Strength Sweep & History Actions ---

  const applyCuratedPreset = async (preset: CuratedPreset, variantId: string, mixOnly = false) => {
    try {
      const ref = variantId && variantId !== 'default' ? `${preset.id}@${variantId}` : preset.id;
      const resolved = await window.studio.call<Record<string, any>>('presets.resolve', { preset_ref: ref });
      const targetMode: Mode = isMode(String(resolved.mode ?? preset.mode)) ? (String(resolved.mode ?? preset.mode) as Mode) : 'concept';
      const targetPipe = String(resolved.pipeline ?? preset.pipeline ?? '');
      let matchedStyle: StyleItem | null = null;
      if (resolved.style_id) {
        const sr = await window.studio.call<{ styles: StyleItem[] }>('styles.search', { query: String(resolved.style_id), limit: 10 });
        matchedStyle = sr.styles.find(s => s.id === resolved.style_id) ?? null;
      }
      const installedLoras = state?.loras ?? [];
      const mappedLoras: SelectedLoraEntry[] =
        Array.isArray(resolved.loras) && resolved.loras.length > 0
          ? resolved.loras
              .map((item: any) => {
                const matched = installedLoras.find(
                  inst =>
                    (item.filename && inst.filename === item.filename) ||
                    (item.id && inst.id === item.id) ||
                    (item.registry_id && inst.id === item.registry_id),
                );
                const filename = String(item.filename || matched?.filename || item.id || item.registry_id || '');
                if (!filename) return null;
                return {
                  filename,
                  display_name: matched?.display_name || item.display_name || item.name || filename,
                  strength: typeof item.strength === 'number' ? item.strength : (matched?.recommended_strength ?? 0.85),
                  trigger_word: item.trigger_word || matched?.trigger_word || '',
                  family: familyOf({ family: item.family || matched?.family || targetPipe }),
                  base_variant: item.base_variant || matched?.base_variant || 'default',
                } as SelectedLoraEntry;
              })
              .filter((x: SelectedLoraEntry | null): x is SelectedLoraEntry => x !== null)
          : [];
      edit(f => {
        const nextValues = { ...f.values };
        const availablePipes = pipelines[targetMode] ?? [];
        const effectivePipe =
          targetPipe && availablePipes.includes(targetPipe) ? targetPipe : pipelineIn(f, targetMode, pipelines);
        if (targetPipe && availablePipes.includes(targetPipe)) nextValues[`${targetMode}.pipeline`] = targetPipe;
        const modeSettings = settingsFor(targetMode, effectivePipe, availablePipes);
        const setParam = (param: string, val: unknown) => {
          if (val === undefined || val === null) return;
          const spec = modeSettings.find(s => s.param === param);
          if (spec) nextValues[spec.key] = val;
          else nextValues[`${targetMode}.${param}`] = val;
        };
        if (!mixOnly && resolved.aspect !== undefined) setParam('aspect', resolved.aspect);
        for (const param of [
          'fast_8step',
          'pixel_grid',
          'max_colors',
          'steps',
          'cfg',
          'ui_look',
          'full_image_polish',
          'remove_bg',
        ] as const) {
          if (resolved[param] !== undefined) setParam(param, resolved[param]);
        }
        if (mappedLoras.length > 0) nextValues['shared.loras'] = mappedLoras;
        const nextPrompts = { ...f.prompts };
        if (!mixOnly) {
          const skel = lang === 'zh-CN' ? resolved.prompt_skeleton?.['zh-CN'] || resolved.prompt_skeleton?.en : resolved.prompt_skeleton?.en;
          const subj = lang === 'zh-CN' ? resolved.example_subject?.['zh-CN'] || resolved.example_subject?.en : resolved.example_subject?.en;
          const pk = promptKey(targetMode, effectivePipe);
          if (!nextPrompts[pk]?.trim() && (subj || skel)) nextPrompts[pk] = subj || skel;
        }
        return {
          ...f,
          values: nextValues,
          prompts: nextPrompts,
          style: matchedStyle ?? f.style,
          presetId: ref,
          visualBlocks: Array.isArray(resolved.default_blocks) ? resolved.default_blocks.map(String) : f.visualBlocks,
        };
      });
      if (!mixOnly && targetMode !== mode) goTo(targetMode);
      say(`${lang === 'zh-CN' ? '已套用配方' : 'Applied preset'}: ${preset.name[lang]}`);
    } catch (error) {
      complain('failed.other', error);
    }
  };

  const applyCustomPreset = (preset: CustomPresetRecord) => {
    const next = formFromRecipe(preset.recipe, pipelines, artifacts);
    edit(() => next);
    void hydrateFormStyle(preset.recipe, next);
    const targetMode = String(preset.recipe?.mode ?? mode);
    if (isMode(targetMode) && targetMode !== mode) goTo(targetMode);
    say(`${lang === 'zh-CN' ? '已加载我的预设' : 'Loaded preset'}: ${preset.name}`);
  };

  const saveCurrentAsCustomPreset = () =>
    attempt('failed.other', async () => {
      const recipe = buildRecipe(currentForm(), mode, pipelines, source);
      const label =
        (form.style ? (lang === 'zh-CN' ? form.style.label_zh : form.style.label_en) : '') ||
        String(recipe.prompt ?? '').trim().slice(0, 24) ||
        `${t(`mode.${mode}`)} ${(state?.my_presets?.length ?? 0) + 1}`;
      await window.studio.call('presets.saveCustom', { name: label, category: mode, recipe });
      await refresh();
      say(t('done.presetSaved', { name: label }));
    });

  const deleteCustomPreset = (presetId: string) =>
    attempt('failed.other', async () => {
      await window.studio.call('presets.deleteCustom', { preset_id: presetId });
      await refresh();
    });

  const runStrengthSweepFromPedal = async (loraId: string) => {
    if (sweeping || busy) return;
    setSweeping(true);
    setRunningSince(Date.now());
    setRunProgress(null);
    setNotice(null);
    try {
      let res: StrengthSweepResult;
      if (window.studio.stream) {
        const callId = ++streamSeq.current;
        activeStreamCall.current = callId;
        try {
          res = await window.studio.stream<StrengthSweepResult>(
            callId,
            'loras.strengthSweep',
            { lora_id: loraId },
            p => setRunProgress(p),
          );
        } finally {
          if (activeStreamCall.current === callId) activeStreamCall.current = null;
        }
      } else {
        res = await window.studio.call<StrengthSweepResult>('loras.strengthSweep', { lora_id: loraId });
      }
      setSweepResult(res);
    } catch (error) {
      if (String((error as Error)?.message ?? '').toLowerCase().includes('cancel')) {
        say(t('done.cancelled'));
      } else {
        complain('failed.run', error);
      }
    } finally {
      setSweeping(false);
      setRunningSince(null);
      setRunProgress(null);
    }
  };

  const applyQaFixAction = (fix: QaFixAction) =>
    attempt('failed.other', async () => {
      const recipe = buildRecipe(currentForm(), mode, pipelines, source);
      const res = await window.studio.call<{ recipe: Record<string, any> }>('qa.applyFix', { recipe, fix_action: fix });
      const next = formFromRecipe(res.recipe, pipelines, artifacts);
      edit(() => next);
      await hydrateFormStyle(res.recipe, next);
      say(t('done.qaFixed'));
    });

  const analyzeReverseImage = async (imagePath: string) => {
    setReverseAnalyzing(true);
    setNotice(null);
    try {
      const res = await window.studio.call<StyleReverseAnalysis>('reverse.analyze', { image_path: imagePath, vlm_profile: vlmProfile });
      setReverseAnalysis(res);
    } catch (error) {
      complain('failed.image', error);
    } finally {
      setReverseAnalyzing(false);
    }
  };

  const applyReverseRecipe = async (compiledRecipe: Record<string, any>, runNow: boolean, takes?: 1 | 2 | 4) => {
    const targetMode: Mode = isMode(String(compiledRecipe.mode ?? 'concept')) ? (String(compiledRecipe.mode) as Mode) : 'concept';
    let nextForm = formFromRecipe(compiledRecipe, pipelines, artifacts);
    if (compiledRecipe.style_id && !nextForm.style) {
      try {
        const sr = await window.studio.call<{ styles: StyleItem[] }>('styles.search', { query: String(compiledRecipe.style_id), limit: 10 });
        const matched = sr.styles.find(s => s.id === compiledRecipe.style_id) ?? null;
        if (matched) nextForm = { ...nextForm, style: matched };
      } catch {
        // Non-fatal
      }
    }
    edit(() => nextForm);
    if (takes) setTakeCount(takes);
    const srcPath = typeof compiledRecipe.source_image === 'string' ? compiledRecipe.source_image.trim() : '';
    if (srcPath && source?.image_path !== srcPath) {
      const existing = artifacts.find(a => a.image_path === srcPath);
      try {
        if (existing && projectId.current) {
          show(await window.studio.call<StudioState>('pipeline.chain', { project_id: projectId.current, artifact_id: existing.id, target_mode: targetMode }));
        } else {
          const known = projectId.current;
          const res = await window.studio.call<{ artifact: ArtifactRecord; state: StudioState }>('project.importImage', {
            ...(known ? { project_id: known } : { name: fileName(srcPath).replace(/\.[^.]+$/, '').slice(0, 32), mode: targetMode }),
            path: srcPath,
            role: 'source',
            make_active: true,
          });
          if (!known) enter(res.state, true);
          show(res.state);
        }
      } catch {
        // Non-fatal: still switch to targetMode with compiled form
      }
    }
    goTo(targetMode);
    if (runNow) {
      requestAnimationFrame(() => void run(false, takes, targetMode));
    }
  };

  const loadRecipeFromArtifact = (art: ArtifactRecord) => {
    const next = formFromRecipe(art.recipe, pipelines, artifacts);
    edit(() => next);
    void hydrateFormStyle(art.recipe, next);
    if (isMode(art.mode) && art.mode !== mode) goTo(art.mode);
    say(t('done.recipeLoaded'));
  };

  const toggleStarArtifact = (id: string, starred: boolean) =>
    attempt('failed.other', async () => {
      const res = await window.studio.call<{ state: StudioState }>('artifact.star', { artifact_id: id, starred });
      show(res.state);
    });

  const deleteArtifact = (id: string) =>
    attempt('failed.other', async () => {
      const res = await window.studio.call<{ state: StudioState }>('artifact.delete', { artifact_id: id });
      if (compareId === id) setCompareId(null);
      if (selectedId === id) setSelectedId(res.state.artifacts[0]?.id ?? null);
      show(res.state);
    });

  const pinProjectStyleLock = (art: ArtifactRecord) =>
    attempt('failed.other', async () => {
      if (!projectId.current) return;
      const curLock = state?.active_project?.config?.style_lock;
      const nextLock = curLock?.artifact_id === art.id ? null : { artifact_id: art.id, image_path: art.image_path, style_id: art.recipe?.style_id ?? null, pipeline: art.pipeline };
      const res = await window.studio.call<{ state: StudioState }>('project.setStyleLock', { project_id: projectId.current, style_lock: nextLock });
      show(res.state);
      if (nextLock) say(t('done.styleLocked'));
    });

  const setRemoteEndpoint = async (url: string) => {
    await window.studio.call('runtime.setEndpoint', { remote_url: url });
    await refresh();
  };

  const modifiedCount = useMemo(() => {
    const pipe = pipelineIn(form, mode, pipelines);
    const specs = settingsFor(mode, pipe, pipelines[mode] ?? []);
    let n = 0;
    for (const s of specs) {
      if (s.param === 'compile') continue;
      if (JSON.stringify(valueOf(form, s)) !== JSON.stringify(s.defaultValue)) n++;
    }
    return n;
  }, [form, mode, pipelines]);

  const routingNote = useMemo(() => {
    const currentPipe = pipelineIn(form, mode, pipelines);
    const families = loraFamilies(mode, currentPipe);
    const stack = (form.values['shared.loras'] as SelectedLoraEntry[] | undefined) ?? [];
    if (form.autoRoute && stack.length > 0) {
      const foreign = stack.find(l => !families.includes(l.family));
      if (foreign) {
        const targetLabel =
          foreign.family === 'anima'
            ? 'Anima'
            : foreign.family === 'moss'
              ? 'MOSS-Image'
              : foreign.family === 'zimage'
                ? 'Z-Image'
                : 'Krea 2';
        return lang === 'zh-CN'
          ? `自动匹配引擎：将切换至 ${targetLabel} 加载已选 LoRA`
          : `Auto-route active: switching to ${targetLabel} for stacked LoRA`;
      }
    }
    const extraNote = artifact?.extras?.routing_note;
    if (typeof extraNote === 'string' && extraNote.trim()) return extraNote.trim();
    return null;
  }, [form, mode, pipelines, artifact, lang]);

  // --- LoRA library ---

  const useLora = (lora: LoraRecord) => {
    const stack = (currentForm().values['shared.loras'] as SelectedLoraEntry[] | undefined) ?? [];
    const present = stack.some(x => x.filename === lora.filename);
    if (!present && stack.length >= MAX_LORAS) return setNotice({ text: t('lora.full'), error: true });
    const entry = loraEntry(lora);
    const back = lastMode.current;
    const fits = loraFamilies(back, pipelineIn(currentForm(), back, pipelines)).includes(entry.family);
    edit(f => ({
      ...f,
      values: {
        ...f.values,
        // Used again after a correction in the library: take the new facts, keep the chosen strength.
        'shared.loras': present ? stack.map(x => (x.filename === entry.filename ? { ...entry, strength: x.strength } : x)) : [...stack, entry],
        // Nothing here loads this family: use the concept method that does.
        ...(fits || loraFamilies('concept', pipelineIn(f, 'concept', pipelines)).includes(entry.family) ? {} : { 'concept.pipeline': entry.family }),
      },
    }));
    goTo(fits ? back : 'concept');
    setRevealId('shared.loras');
    say(t('done.loraUsed', { name: entry.display_name ?? entry.filename }));
  };

  // --- Settings ---

  const resetSettings = (specs: SettingSpec[]) =>
    edit(f => {
      const values = { ...f.values };
      for (const spec of specs) delete values[(spec as SettingSpec & { key: string }).key];
      return { ...f, values };
    });

  const openFinder = useCallback(() => setFinderOpen(true), []);
  useFinderShortcut(openFinder);
  const finderEntries = useMemo((): FinderEntry[] => {
    if (!state) return [];
    return allSettings(mode, m => pipelineIn(form, m, state.pipelines), state.pipelines)
      .filter(s => s.param !== 'pipeline' || (state.pipelines[s.scope]?.length ?? 0) > 1)
      .map(spec => {
        const at = spec.scope === 'shared' ? mode : spec.scope;
        if (!spec.applies) {
          if (spec.usedBy.length === 0) return null;
          const names = spec.usedBy.map(name => PIPELINES[name]?.name[lang] ?? name).join(lang === 'zh-CN' ? '、' : ', ');
          return { spec, blocked: { note: t('finder.needsMethod', { names }), revealId: `${at}.pipeline` } };
        }
        if (followsPicture(spec, form, pipelineIn(form, at as Mode, state.pipelines), source)) {
          return { spec, blocked: { note: t('finder.followsPicture'), revealId: `${at}.source` } };
        }
        return { spec };
      })
      .filter(entry => entry !== null);
  }, [state, mode, form, source, lang, t]);

  const goToSetting = (id: string, scope: string) => {
    if (scope !== 'shared' && scope !== tab) goTo(scope as Mode);
    else if (tab === 'loras' || tab === 'reverse') goTo(mode);
    if (finderEntries.find(e => e.spec.id === id)?.spec.group) setAdvancedOpen(true);
    setRevealId(id);
  };
  useEffect(() => {
    if (revealId && revealSetting(revealId)) setRevealId(null);
  }, [revealId, tab, advancedOpen, form]);

  if (!state) {
    return (
      <div className="h-screen w-screen flex flex-col bg-background text-foreground overflow-hidden">
        <div className="boot-screen">
          <div className="grid justify-items-center gap-3">
            <CartridgeLoading state={bootError ? 'failed' : 'loading'} label={t(bootError ? 'failedTitle' : 'loadingTitle')} detail={bootError || t('loadingDetail')} />
            {bootError && (
              <Button
                size="sm"
                variant="outline"
                data-testid="boot-retry"
                onClick={() => {
                  setBootError('');
                  void openProject();
                }}
              >
                {t('retry')}
              </Button>
            )}
          </div>
        </div>
      </div>
    );
  }

  const compareOther = compareId && compareId !== artifact?.id ? artifacts.find(a => a.id === compareId) ?? null : null;
  const parent = artifact?.parent_artifact_id ? artifacts.find(a => a.id === artifact.parent_artifact_id) ?? null : null;
  // Only a picture that was really drawn from another one can be compared with it (unless user pinned an arbitrary A/B).
  const before = artifact && isMode(artifact.mode) && artifact.mode !== 'ui' && sourceUse(artifact.mode, artifact.pipeline) !== 'none' ? parent : null;
  const views: View[] = [];
  if (artifact) views.push('preview');
  if (artifact?.extras?.ui?.manifest?.parts) views.push('kit');
  if (before || compareOther) views.push('compare');
  if (artifact?.extras?.sheet?.panels) views.push('panels');
  if (tab === 'edit' && source) views.push('mask');
  if (graph) views.push('graph');
  const view = views.includes(wantedView) ? wantedView : 'preview';

  const backend = state.backend_effective === 'comfyui' ? 'comfyui' : 'fixture';
  const ThemeIcon = THEME_ICON[theme];
  // What a picture dropped on the stage becomes: the picture of this mode, or one to edit when the mode takes none.
  const stageTarget: Mode = sourceUse(mode, pipelineIn(form, mode, pipelines)) === 'none' ? 'edit' : mode;
  const tabButton = (id: StudioTab, label: string, Icon: React.ComponentType<{ className?: string }>) => (
    <Button size="sm" variant="ghost" className="tab-button" aria-current={tab === id ? 'page' : undefined} onClick={() => goTo(id)} data-testid={`tab-${id}`}>
      <Icon />
      {label}
    </Button>
  );

  return (
    <div className="h-screen w-screen flex flex-col bg-background text-foreground overflow-hidden">
      <header className="topbar" data-testid="topbar">
        <div className="flex items-center gap-2 min-w-0">
          <BrandLockup onOpenAbout={() => setAboutOpen(true)} aboutLabel={t('aboutOpen')} />
          <NativeSelect
            size="sm"
            value={state.active_project?.id ?? ''}
            onChange={e => {
              const id = e.target.value;
              if (id) void attempt('failed.load', () => openProject(id));
            }}
            disabled={busy}
            title={busy ? t('project.wait') : undefined}
            aria-label={t('project.label')}
            data-testid="project-select"
            className="max-w-[220px]"
          >
            {!state.active_project && <option value="">{t('project.none')}</option>}
            {state.projects.map(p => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </NativeSelect>
          <Button
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={() =>
              void attempt('failed.other', async () => {
                await createProject(`${t('project.untitled')} ${state.projects.length + 1}`, mode, !projectId.current);
                setTab(mode);
              })
            }
            data-testid="new-project-btn"
          >
            <FolderPlus /> {t('newProject')}
          </Button>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <Button
            size="xs"
            variant={focusMode === 'pro' ? 'secondary' : 'ghost'}
            onClick={() => setFocusMode(m => (m === 'concise' ? 'pro' : 'concise'))}
            title={t('focus.hint')}
            data-testid="focus-view-toggle"
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />
            {t(`focus.${focusMode}`)}
          </Button>
          <span className="backend-status" data-backend={backend} title={t(`backend.${backend}.hint`)} data-testid="backend-badge">
            <i />
            {t(`backend.${backend}`)}
          </span>
          <Button
            size="icon-sm"
            variant="ghost"
            onClick={() => setTheme(now => THEMES[(THEMES.indexOf(now) + 1) % THEMES.length])}
            data-testid="theme-toggle"
            data-theme-value={theme}
            title={t(THEME_LABEL[theme])}
            aria-label={t(THEME_LABEL[theme])}
          >
            <ThemeIcon />
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setLang(now => (now === 'zh-CN' ? 'en' : 'zh-CN'))} title={t('lang.switch')} data-testid="lang-toggle">
            <Languages />
            {lang === 'zh-CN' ? 'EN' : '中文'}
          </Button>
        </div>
      </header>

      <nav className="tabs" aria-label={t('nav.label')} data-testid="tabs">
        {MODE_GROUPS.map(group => (
          <div key={group.id} className="tab-group" role="group" aria-label={t(`nav.${group.id}`)}>
            <span className="tab-group-name">{t(`nav.${group.id}`)}</span>
            {group.modes.map(id => (
              <DropZone
                key={id}
                armed={id !== 'concept' && (artifactDragging || (fileDragging && TAKES_IMAGE.includes(id)))}
                hint={t('drop.tab')}
                itemType={ARTIFACT_DRAG}
                onItem={id === 'concept' ? undefined : art => useArtifact(art, 'source', id)}
                onFiles={TAKES_IMAGE.includes(id) ? files => void dropFiles(files, 'source', id) : undefined}
              >
                {tabButton(id, t(`mode.${id}`), MODE_ICONS[id])}
              </DropZone>
            ))}
          </div>
        ))}
        <div className="ml-auto flex items-center gap-1 shrink-0">
          <DropZone
            armed={artifactDragging || fileDragging}
            hint={t('drop.tab')}
            itemType={ARTIFACT_DRAG}
            onItem={artId => {
              setArtifactDragging(false);
              const pic = artifacts.find(a => a.id === artId);
              if (pic?.image_path) {
                setTab('reverse');
                void analyzeReverseImage(pic.image_path);
              }
            }}
            onFiles={files => {
              const first = files.find(f => IMAGE_FILE.test(f.name));
              if (!first) {
                const name = files[0]?.name ?? '';
                setNotice({ text: t(UNSAFE_MODEL.test(name) ? 'drop.unsafe' : 'drop.unsupported', { name }), error: true });
                return;
              }
              const path = window.studio.getDroppedFilePath(first);
              if (!path) {
                setNotice({ text: t('drop.noPath', { name: first.name }), error: true });
                return;
              }
              setTab('reverse');
              void analyzeReverseImage(path);
            }}
          >
            {tabButton('reverse', t('nav.reverse'), ScanEye)}
          </DropZone>
          {tabButton('loras', t('nav.library'), Layers)}
        </div>
      </nav>

      {notice && (
        <Alert variant={notice.error ? 'destructive' : 'default'} className="notice" data-testid="notice">
          <AlertDescription className="text-xs min-w-0 break-words">{notice.text}</AlertDescription>
          {notice.install && (
            <Button size="xs" className="shrink-0" data-testid="notice-install" onClick={() => { setNotice(null); openLibrary('models'); }}>
              {t('openModels')}
            </Button>
          )}
          <Button size="xs" variant="ghost" className="shrink-0" onClick={() => setNotice(null)}>
            {t('close')}
          </Button>
        </Alert>
      )}

      {tab === 'reverse' ? (
        <div className="flex-1 min-h-0 flex overflow-hidden">
          <StyleReverseView
            lang={lang}
            artifacts={artifacts}
            analysis={reverseAnalysis}
            analyzing={reverseAnalyzing}
            vlmProfile={vlmProfile}
            onVlmProfileChange={setVlmProfile}
            onAnalyzeImage={analyzeReverseImage}
            onChooseImage={() => window.studio.choose('image')}
            onApplyRecipe={(recipe, runNow, takes) => void applyReverseRecipe(recipe, runNow, takes)}
            onApplyStyleId={async sid => {
              const sr = await window.studio.call<{ styles: StyleItem[] }>('styles.search', { query: sid, limit: 5 });
              const st = sr.styles.find(x => x.id === sid);
              if (st) {
                edit(f => ({ ...f, style: st }));
                goTo('concept');
              }
            }}
          />
        </div>
      ) : tab === 'loras' ? (
        <DropZone armed={fileDragging} hint={t('drop.lora')} onFiles={files => void dropFiles(files, 'source', null)} className="flex-1 min-h-0 flex" data-testid="library-drop">
          <LoraHub
            state={state}
            lang={lang}
            busy={busy}
            subtab={loraSubtab}
            onSubtabChange={setLoraSubtab}
            onRefreshState={refresh}
            onUseLora={useLora}
            onImportLocalLora={async () => {
              const path = await window.studio.choose('lora');
              if (path) await importLoras([path]);
            }}
          />
        </DropZone>
      ) : (
        <main className="workbench">
          <section className="side-panel" aria-label={t(`mode.${mode}`)}>
            <RecipePanel
              t={t}
              lang={lang}
              mode={mode}
              state={state}
              form={form}
              source={source}
              armed={fileDragging || artifactDragging}
              advancedOpen={advancedOpen}
              onAdvancedOpenChange={setAdvancedOpen}
              onEdit={edit}
              onReset={resetSettings}
              onFind={openFinder}
              onReveal={id => goToSetting(id, mode)}
              onChooseSource={role => void chooseImage(role)}
              onRemoveSource={removeSource}
              onDropFiles={(files, role) => void dropFiles(files, role, mode)}
              onUseArtifact={(id, role) => useArtifact(id, role, mode)}
              onBrowseStyles={() => setStylesOpen(true)}
              onOpenLibrary={() => openLibrary(state.loras.length > 0 ? 'library' : 'store')}
              onCompile={() => void compile()}
              onOpenComfy={() => void window.studio.openExternal(state.comfy_url)}
              focusMode={focusMode}
              onSaveCustomPreset={() => void saveCurrentAsCustomPreset()}
              onStrengthSweep={id => void runStrengthSweepFromPedal(id)}
              sweeping={sweeping}
            />
            <RunBar
              t={t}
              lang={lang}
              mode={mode}
              state={state}
              form={form}
              source={source}
              masked={mask !== null}
              runningSince={runningSince}
              busy={busy}
              canVary={artifacts.some(a => a.mode === mode)}
              progress={runProgress}
              takeCount={takeCount}
              onTakeCountChange={setTakeCount}
              onCancel={cancelActiveRun}
              routingNote={routingNote}
              onRun={() => void run()}
              onVary={() => void run(true)}
              onChooseSource={() => void chooseImage('source')}
              onWrite={() => document.getElementById(pipelineIn(form, mode, pipelines) === 'ui_icons' ? controlId('ui.ui_items') : PROMPT_ID)?.focus()}
              onPaint={() => setWantedView('mask')}
            />
          </section>

          {sweepResult ? (
            <div className="stage overflow-y-auto p-3">
              <StrengthStripView
                lang={lang}
                result={sweepResult}
                onPickStrength={strength => {
                  edit(f => {
                    const stack = ((f.values['shared.loras'] as SelectedLoraEntry[] | undefined) ?? []).map(item =>
                      item.filename === sweepResult.lora.filename ? { ...item, strength } : item
                    );
                    return { ...f, values: { ...f.values, 'shared.loras': stack } };
                  });
                  setSweepResult(null);
                  say(`${sweepResult.lora.display_name || sweepResult.lora.filename}: ${strength.toFixed(2)}`);
                }}
                onClose={() => setSweepResult(null)}
              />
            </div>
          ) : artifacts.length === 0 && !graph ? (
            <div className="stage overflow-y-auto">
              <StartScreen
                t={t}
                mode={mode}
                samples={state.samples}
                fileDragging={fileDragging}
                busy={busy}
                onPick={id => {
                  goTo(id);
                  requestAnimationFrame(() => document.getElementById(PROMPT_ID)?.focus());
                }}
                onDropFiles={(files, target) => void dropFiles(files, 'source', target)}
                onSample={id => void loadSample(id)}
              />
            </div>
          ) : (
            <DropZone
              armed={fileDragging}
              hint={t('drop.stage', { use: t(`source.${stageTarget}`) })}
              onFiles={files => void dropFiles(files, 'source', stageTarget)}
              className="stage"
              data-testid="stage-drop"
            >
              <Stage
                t={t}
                lang={lang}
                views={views}
                view={view}
                onViewChange={setWantedView}
                artifact={artifact}
                before={before}
                compareOther={compareOther}
                graph={graph}
                busy={busy}
                onExport={() => void exportWork()}
                onRedoPart={id => void redoPart(id)}
                onContinue={target => artifact && useArtifact(artifact.id, 'source', target)}
                onApplyQaFix={fix => void applyQaFixAction(fix)}
                maskEditor={
                  source && (
                    <MaskCanvas
                      key={`${source.id}:${maskEpoch}`}
                      t={t}
                      imagePath={source.image_path}
                      initial={mask?.dataUrl ?? null}
                      onStroke={active => (drawing.current = active)}
                      onChange={dataUrl => saveMask(source.id, dataUrl)}
                    />
                  )
                }
              />
            </DropZone>
          )}

          <History
            t={t}
            lang={lang}
            artifacts={artifacts}
            selectedId={artifact?.id ?? null}
            compareId={compareId}
            styleLockArtifactId={state.active_project?.config?.style_lock?.artifact_id ?? null}
            onSelect={id => {
              setSelectedId(id);
              setWantedView('preview');
            }}
            onToggleStar={(id, starred) => void toggleStarArtifact(id, starred)}
            onLoadRecipe={loadRecipeFromArtifact}
            onToggleCompare={id => {
              setCompareId(prev => (prev === id ? null : id));
              setWantedView('compare');
            }}
            onPinStyleLock={art => void pinProjectStyleLock(art)}
            onDeleteArtifact={id => void deleteArtifact(id)}
            onDragChange={setArtifactDragging}
          />
        </main>
      )}

      <StatusBar
        lang={lang}
        state={state}
        runningSince={runningSince}
        progress={runProgress}
        modifiedCount={modifiedCount}
        styleLocked={Boolean(state.active_project?.config?.style_lock)}
        onCancelJob={cancelActiveRun}
        onOpenFinder={openFinder}
        onOpenModels={() => openLibrary('models')}
        onSetRemoteEndpoint={setRemoteEndpoint}
        onClearStyleLock={() => {
          if (!projectId.current) return;
          void window.studio.call<{ state: StudioState }>('project.setStyleLock', { project_id: projectId.current, style_lock: null }).then(r => show(r.state));
        }}
      />

      <AboutDialog open={aboutOpen} onOpenChange={setAboutOpen} lang={lang} />
      <SettingsFinder
        open={finderOpen}
        onOpenChange={setFinderOpen}
        entries={finderEntries}
        scope={mode}
        scopeLabel={scope => t(`mode.${scope}`)}
        groupLabel={group => t(`group.${group}`)}
        onPick={goToSetting}
        t={t}
      />
      <StyleBrowserModal
        open={stylesOpen}
        lang={lang}
        categories={state.style_categories}
        currentPipeline={pipelineIn(form, mode, pipelines)}
        myPresets={state.my_presets ?? []}
        onClose={() => setStylesOpen(false)}
        onSelect={(style: StyleItem) => edit(f => ({ ...f, style }))}
        onSelectPreset={(preset, variantId, mixOnly) => void applyCuratedPreset(preset, variantId, mixOnly)}
        onApplyExample={subject => {
          const pk = promptKey(mode, pipelineIn(form, mode, pipelines));
          edit(f => ({ ...f, prompts: { ...f.prompts, [pk]: subject } }));
        }}
        onSwitchPipeline={pipe => edit(f => ({ ...f, values: { ...f.values, [`${mode}.pipeline`]: pipe } }))}
        onSelectCustomPreset={applyCustomPreset}
        onDeleteCustomPreset={id => void deleteCustomPreset(id)}
      />
    </div>
  );
};
