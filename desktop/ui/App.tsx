import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { FolderPlus, Languages, Layers, Moon, Mountain, Sun } from 'lucide-react';
import { SettingsFinder, controlId, revealSetting, useFinderShortcut, useStoredFlag, type FinderEntry, type SettingSpec, type Translate } from '@/components/advanced-settings';
import { DropZone, useFileDrag } from '@/components/drop-zone';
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
  formFromRecipe,
  iconLines,
  isMode,
  loraEntry,
  loraFamilies,
  pipelineIn,
  sourceUse,
  usesSecondSource,
  type Form,
  type Mode,
} from './catalog';
import { environmentOf } from './environment';
import { ARTIFACT_DRAG, History } from './history';
import { PIPELINES, detectSystemLang, reasonOf, t as translate, type Lang } from './i18n';
import { LoraHub } from './LoraHub';
import { MAX_LORAS } from './lora-stack';
import { MaskCanvas } from './MaskCanvas';
import { MODE_ICONS } from './mode-icons';
import { PROMPT_ID, RecipePanel, followsPicture } from './recipe-panel';
import { RunBar } from './run-bar';
import { Stage, type View } from './stage';
import { StartScreen } from './start-screen';
import { StyleBrowserModal } from './StyleBrowserModal';
import type { ArtifactRecord, LoraHubSubtab, LoraRecord, SelectedLoraEntry, StudioState, StudioTab, StyleItem } from './types';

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
    if (tab !== 'loras') lastMode.current = tab;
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

  const mode: Mode = tab === 'loras' ? lastMode.current : tab;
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
    if (next === 'loras' || next === tab || !projectId.current) return;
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
          await window.studio.call('loras.import', { path, category: 'style' });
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

  const run = async (vary = false) => {
    if (busy) return;
    if (vary) edit(f => ({ ...f, values: { ...f.values, 'shared.seed': Math.floor(Math.random() * 2 ** 31) } }));
    setRunningSince(Date.now());
    setNotice(null);
    try {
      if (!(await maskReady())) return;
      const turn = maskTurn.current;
      const pipeline = pipelineIn(currentForm(), mode, pipelines);
      const words = (pipeline === 'ui_icons' ? iconLines(currentForm())[0] : currentForm().prompts[mode]) ?? '';
      const project = await ensureProject(words || batchLines(currentForm())[0] || t(`mode.${mode}`), mode);
      const chosen = currentForm();
      const recipe = buildRecipe(chosen, mode, pipelines, source);
      const batch = mode === 'concept' && chosen.batch;
      const res = await window.studio.call<{ artifact?: ArtifactRecord; artifacts?: ArtifactRecord[]; state: StudioState }>(
        batch ? 'job.runBatch' : 'job.run',
        batch
          ? { project_id: project, recipe, prompts: batchLines(chosen) }
          : { project_id: project, recipe, parent_artifact_id: recipe.source_image ? source?.id : null }
      );
      if (project !== projectId.current) return;
      show(res.state);
      // Someone who went on to other work, or is brushing, is told instead of being moved.
      if (currentTab.current !== mode || drawing.current || turn !== maskTurn.current) return say(t('done.run'));
      setSelectedId((res.artifact ?? res.artifacts?.at(-1))?.id ?? null);
      setWantedView('preview');
    } catch (error) {
      complain('failed.run', error);
    } finally {
      setRunningSince(null);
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
    setAdvancedOpen(true);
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
    else if (tab === 'loras') goTo(mode);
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

  const parent = artifact?.parent_artifact_id ? artifacts.find(a => a.id === artifact.parent_artifact_id) ?? null : null;
  // Only a picture that was really drawn from another one can be compared with it.
  const before = artifact && isMode(artifact.mode) && artifact.mode !== 'ui' && sourceUse(artifact.mode, artifact.pipeline) !== 'none' ? parent : null;
  const views: View[] = [];
  if (artifact) views.push('preview');
  if (artifact?.extras?.ui?.manifest?.parts) views.push('kit');
  if (before) views.push('compare');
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
        <div className="ml-auto">{tabButton('loras', t('nav.library'), Layers)}</div>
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

      {tab === 'loras' ? (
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
              onRun={() => void run()}
              onVary={() => void run(true)}
              onChooseSource={() => void chooseImage('source')}
              onWrite={() => document.getElementById(pipelineIn(form, mode, pipelines) === 'ui_icons' ? controlId('ui.ui_items') : PROMPT_ID)?.focus()}
              onPaint={() => setWantedView('mask')}
            />
          </section>

          {artifacts.length === 0 && !graph ? (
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
                graph={graph}
                busy={busy}
                onExport={() => void exportWork()}
                onRedoPart={id => void redoPart(id)}
                onContinue={target => artifact && useArtifact(artifact.id, 'source', target)}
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
            artifacts={artifacts}
            selectedId={artifact?.id ?? null}
            onSelect={id => {
              setSelectedId(id);
              setWantedView('preview');
            }}
            onDragChange={setArtifactDragging}
          />
        </main>
      )}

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
        onClose={() => setStylesOpen(false)}
        onSelect={(style: StyleItem) => edit(f => ({ ...f, style }))}
      />
    </div>
  );
};
