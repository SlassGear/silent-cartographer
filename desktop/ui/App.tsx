import React, { useEffect, useMemo, useState } from 'react';
import {
  Sparkles,
  Palette,
  UserSquare2,
  Wand2,
  PersonStanding,
  Grid2X2,
  Maximize2,
  Layers,
  Play,
  Download,
  FolderPlus,
  Languages,
  ArrowRight,
  ShieldAlert,
  CheckCircle2,
  Cpu,
  Code2,
  Upload,
  Plus,
  Trash2,
  ExternalLink,
  SlidersHorizontal,
} from 'lucide-react';
import { CompareSlider } from './CompareSlider';
import { MaskCanvas } from './MaskCanvas';
import { StyleBrowserModal } from './StyleBrowserModal';
import { PIPELINE_LABELS, TAB_LABELS, t, type Lang } from './i18n';
import {
  assetUrl,
  type ArtifactRecord,
  type StudioState,
  type StudioTab,
  type StyleItem,
} from './types';

const TABS: Array<{ id: StudioTab; icon: React.FC<{ className?: string }> }> = [
  { id: 'concept', icon: Sparkles },
  { id: 'style', icon: Palette },
  { id: 'sheet', icon: UserSquare2 },
  { id: 'edit', icon: Wand2 },
  { id: 'pose', icon: PersonStanding },
  { id: 'pixel', icon: Grid2X2 },
  { id: 'upscale', icon: Maximize2 },
  { id: 'loras', icon: Layers },
];

type ViewKind = 'preview' | 'compare' | 'mask' | 'panels' | 'graph';

export const App: React.FC = () => {
  const [lang, setLang] = useState<Lang>('zh-CN');
  const [state, setState] = useState<StudioState | null>(null);
  const [tab, setTab] = useState<StudioTab>('concept');
  const [selectedArtifactId, setSelectedArtifactId] = useState<string | null>(null);
  const [viewKind, setViewKind] = useState<ViewKind>('preview');
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string>('');
  const [errorMsg, setErrorMsg] = useState<string>('');
  const [styleModalOpen, setStyleModalOpen] = useState(false);

  // Recipe form state
  const [pipeline, setPipeline] = useState('moss+krea2');
  const [promptEn, setPromptEn] = useState('silver-haired swordswoman holding a longsword with both hands, dramatic golden light');
  const [promptZh, setPromptZh] = useState('白髮女劍士雙手持長劍立於雪崖之上，史詩金色逆光');
  const [selectedStyle, setSelectedStyle] = useState<StyleItem | null>(null);
  const [aspect, setAspect] = useState('16:9');
  const [seed, setSeed] = useState(42);
  const [nsfw, setNsfw] = useState(false);
  const [fast8Step, setFast8Step] = useState(false);
  const [editKind, setEditKind] = useState<'identity' | 'general'>('identity');
  const [refBoost, setRefBoost] = useState(4.0);
  const [refBoostA, setRefBoostA] = useState(1.0);
  const [groundingPx, setGroundingPx] = useState(1024);
  const [pixelGrid, setPixelGrid] = useState<32 | 64 | 128>(64);
  const [maxColors, setMaxColors] = useState(32);
  const [removeBg, setRemoveBg] = useState(true);
  const [scaleBy, setScaleBy] = useState(1.5);
  const [targetMp, setTargetMp] = useState(12.0);
  const [controlStrength, setControlStrength] = useState(0.85);
  const [sourceBPath, setSourceBPath] = useState<string | null>(null);
  const [maskPath, setMaskPath] = useState<string | null>(null);
  const [selectedLoras, setSelectedLoras] = useState<Array<{ filename: string; strength: number; trigger_word: string; family: string }>>([]);
  const [dryCompile, setDryCompile] = useState<any>(null);

  const loadState = async (projectId?: string) => {
    try {
      const s = await window.studio.call<StudioState>('state', projectId ? { project_id: projectId } : {});
      setState(s);
      if (s.active_project && s.modes.includes(s.active_project.active_mode)) {
        const m = s.active_project.active_mode as StudioTab;
        setTab(m);
        const pipes = s.pipelines[m] || [];
        if (pipes.length > 0) setPipeline(pipes[0]);
      }
      if (s.artifacts.length > 0) {
        setSelectedArtifactId(prev => (prev && s.artifacts.some(a => a.id === prev) ? prev : s.artifacts[0].id));
      } else {
        setSelectedArtifactId(null);
      }
    } catch (e: any) {
      setErrorMsg(String(e?.message || e));
    }
  };

  useEffect(() => {
    loadState();
  }, []);

  const activeProject = state?.active_project ?? null;
  const artifacts = state?.artifacts ?? [];

  const activeArtifact: ArtifactRecord | null = useMemo(
    () => artifacts.find(a => a.id === selectedArtifactId) ?? artifacts[0] ?? null,
    [artifacts, selectedArtifactId]
  );

  const sourceArtifact: ArtifactRecord | null = useMemo(() => {
    if (!activeProject?.active_source_artifact_id) return null;
    return artifacts.find(a => a.id === activeProject.active_source_artifact_id) ?? null;
  }, [artifacts, activeProject]);

  const parentArtifact: ArtifactRecord | null = useMemo(() => {
    if (!activeArtifact?.parent_artifact_id) return sourceArtifact;
    return artifacts.find(a => a.id === activeArtifact.parent_artifact_id) ?? sourceArtifact;
  }, [artifacts, activeArtifact, sourceArtifact]);

  const handleTabChange = async (nextTab: StudioTab) => {
    setTab(nextTab);
    setErrorMsg('');
    if (nextTab !== 'loras') {
      const pipes = state?.pipelines[nextTab] || [];
      if (pipes.length > 0) setPipeline(pipes[0]);
      if (nextTab === 'sheet') {
        setAspect('sheet');
        setGroundingPx(0);
      } else if (nextTab === 'edit') {
        setGroundingPx(1024);
      }
      if (activeProject) {
        const s = await window.studio.call<StudioState>('project.setMode', {
          project_id: activeProject.id,
          mode: nextTab,
        });
        setState(s);
      }
    }
    setViewKind(nextTab === 'edit' && sourceArtifact ? 'mask' : 'preview');
  };

  const buildCurrentRecipe = () => {
    const mode = tab === 'loras' ? 'concept' : tab;
    const recipe: Record<string, any> = {
      mode,
      pipeline,
      prompt: promptEn,
      prompt_zh: promptZh,
      style_id: selectedStyle?.id ?? null,
      aspect,
      seed,
      nsfw,
      fast_8step: fast8Step,
      loras: selectedLoras,
      edit_kind: editKind,
      ref_boost: refBoost,
      ref_boost_a: refBoostA,
      grounding_px: groundingPx,
      pixel_grid: pixelGrid,
      max_colors: maxColors,
      remove_bg: removeBg,
      scale_by: scaleBy,
      target_mp: targetMp,
      control_strength: controlStrength,
    };
    if (sourceArtifact) recipe.source_image = sourceArtifact.image_path;
    if (sourceBPath) recipe.source_image_b = sourceBPath;
    if (maskPath) recipe.mask_image = maskPath;
    return recipe;
  };

  const handleNewProject = async () => {
    setBusy(true);
    setErrorMsg('');
    try {
      const res = await window.studio.call<{ state: StudioState }>('project.new', {
        name: `Studio Project ${(state?.projects.length ?? 0) + 1}`,
        mode: tab === 'loras' ? 'concept' : tab,
      });
      setState(res.state);
      setSelectedArtifactId(null);
      setStatusMsg(lang === 'zh-CN' ? '已建立新專案' : 'Created new project');
    } catch (e: any) {
      setErrorMsg(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  };

  const handleSample = async (sampleId: string) => {
    setBusy(true);
    setErrorMsg('');
    try {
      const res = await window.studio.call<{ artifact: ArtifactRecord; state: StudioState }>('project.sample', {
        sample_id: sampleId,
      });
      setState(res.state);
      setSelectedArtifactId(res.artifact.id);
      const m = res.artifact.mode as StudioTab;
      setTab(m);
      setPipeline(res.artifact.pipeline);
      setViewKind('preview');
      setStatusMsg(lang === 'zh-CN' ? `已載入零 GPU 示例：${sampleId}` : `Loaded Zero-GPU sample: ${sampleId}`);
    } catch (e: any) {
      setErrorMsg(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  };

  const handleDryCompile = async () => {
    setErrorMsg('');
    try {
      const res = await window.studio.call('recipe.compile', { recipe: buildCurrentRecipe() });
      setDryCompile(res);
      setViewKind('graph');
      setStatusMsg(lang === 'zh-CN' ? `編譯完成：${res.stages.length} 階段 / ${res.vram_flush_barriers} 次顯存清理屏障` : `Compiled: ${res.stages.length} stage(s)`);
    } catch (e: any) {
      setErrorMsg(String(e?.message || e));
    }
  };

  const handleGenerate = async () => {
    setBusy(true);
    setErrorMsg('');
    try {
      let pid = activeProject?.id;
      if (!pid) {
        const created = await window.studio.call<{ project: { id: string }; state: StudioState }>('project.new', {
          name: 'Quick Studio Project',
          mode: tab === 'loras' ? 'concept' : tab,
        });
        pid = created.project.id;
        setState(created.state);
      }
      const res = await window.studio.call<{ artifact: ArtifactRecord; state: StudioState }>('job.run', {
        project_id: pid,
        recipe: buildCurrentRecipe(),
        parent_artifact_id: sourceArtifact?.id ?? null,
      });
      setState(res.state);
      setSelectedArtifactId(res.artifact.id);
      setDryCompile(res.artifact.compiled);
      setViewKind('preview');
      setStatusMsg(
        lang === 'zh-CN'
          ? `生成完成 (${res.artifact.width}×${res.artifact.height}) · QA ${res.artifact.qa.total_score ?? 100}/100`
          : `Generated (${res.artifact.width}x${res.artifact.height}) · QA ${res.artifact.qa.total_score ?? 100}/100`
      );
    } catch (e: any) {
      setErrorMsg(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  };

  const handleChain = async (targetMode: StudioTab) => {
    if (!activeProject || !activeArtifact) return;
    setBusy(true);
    try {
      const s = await window.studio.call<StudioState>('pipeline.chain', {
        project_id: activeProject.id,
        artifact_id: activeArtifact.id,
        target_mode: targetMode,
      });
      setState(s);
      setTab(targetMode);
      const pipes = s.pipelines[targetMode] || [];
      if (pipes.length > 0) setPipeline(pipes[0]);
      if (targetMode === 'sheet') {
        setAspect('sheet');
        setGroundingPx(0);
      } else if (targetMode === 'edit') {
        setGroundingPx(1024);
        setViewKind('mask');
      } else {
        setViewKind('preview');
      }
      setStatusMsg(
        lang === 'zh-CN'
          ? `已將產物 ${activeArtifact.id} 串接至「${TAB_LABELS[targetMode]['zh-CN']}」`
          : `Chained ${activeArtifact.id} -> ${TAB_LABELS[targetMode].en}`
      );
    } catch (e: any) {
      setErrorMsg(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  };

  const handleImportImage = async (role: 'source' | 'source_b') => {
    if (!activeProject) return;
    const chosen = await window.studio.choose('image');
    if (!chosen) return;
    if (role === 'source_b') {
      setSourceBPath(chosen);
      return;
    }
    const res = await window.studio.call<{ state: StudioState }>('project.importImage', {
      project_id: activeProject.id,
      path: chosen,
      role: 'source',
    });
    setState(res.state);
  };

  const handleSaveMask = async (dataUrl: string) => {
    if (!activeProject) return;
    const res = await window.studio.call<{ mask_path: string }>('mask.save', {
      project_id: activeProject.id,
      data_url: dataUrl,
    });
    setMaskPath(res.mask_path);
    setStatusMsg(lang === 'zh-CN' ? '局部重繪遮罩已套用' : 'Inpaint mask applied');
  };

  const handleExportPng = async () => {
    if (!activeArtifact) return;
    const dst = await window.studio.saveAs({ defaultPath: `${activeArtifact.mode}_${activeArtifact.id}.png` });
    if (!dst) return;
    await window.studio.call('artifact.export', { artifact_id: activeArtifact.id, dest_path: dst });
    setStatusMsg(lang === 'zh-CN' ? `已匯出至 ${dst}` : `Exported to ${dst}`);
  };

  const handleImportLora = async () => {
    const chosen = await window.studio.choose('lora');
    if (!chosen) return;
    setBusy(true);
    try {
      await window.studio.call('loras.import', { path: chosen, category: 'style' });
      await loadState(activeProject?.id);
      setStatusMsg(lang === 'zh-CN' ? '已安全匯入 .safetensors LoRA' : 'Safely imported .safetensors LoRA');
    } catch (e: any) {
      setErrorMsg(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  };

  const handleDownloadGroup = async (groupId: string) => {
    setBusy(true);
    setErrorMsg('');
    try {
      const res = await window.studio.call<{ results: Array<{ id: string; status: string }> }>('models.downloadGroup', {
        group_id: groupId,
        dry_run: state?.backend_effective === 'fixture',
      });
      await loadState(activeProject?.id);
      const reused = res.results.filter(r => r.status === 'reused' || r.status === 'present').length;
      setStatusMsg(
        lang === 'zh-CN'
          ? `群組 ${groupId} 處理完成（複用既有權重 ${reused}/${res.results.length}）`
          : `Group ${groupId} checked (reused ${reused}/${res.results.length})`
      );
    } catch (e: any) {
      setErrorMsg(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  };

  const handleToggleComfyMode = async () => {
    if (!state) return;
    const next = state.comfy_mode === 'studio' ? 'native' : 'studio';
    await window.studio.call('comfy.setMode', { mode: next });
    await loadState(activeProject?.id);
    if (next === 'native' && state.comfy_alive) {
      await window.studio.openExternal(state.comfy_url);
    }
  };

  const availablePipelines = tab === 'loras' ? [] : state?.pipelines[tab] ?? [];

  return (
    <div className="h-screen w-screen flex flex-col bg-[#0b0e14] text-slate-100 overflow-hidden">
      {/* Top Bar */}
      <header className="h-13 shrink-0 border-b border-slate-800/90 bg-[#0f131d] px-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex items-center gap-2 shrink-0">
            <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-amber-400 to-orange-600 flex items-center justify-center text-slate-950 font-black text-xs shadow">
              K2
            </div>
            <div className="leading-tight">
              <div className="text-sm font-bold tracking-tight">Krea Image Studio</div>
              <div className="text-[10px] text-slate-400">Krea 2 + MOSS + Z-Image</div>
            </div>
          </div>

          <div className="h-5 w-px bg-slate-800 mx-1" />

          {/* Project selector */}
          <select
            value={activeProject?.id ?? ''}
            onChange={e => e.target.value && loadState(e.target.value)}
            data-testid="project-select"
            className="bg-[#161c2b] border border-slate-700 rounded-lg px-2.5 py-1 text-xs text-slate-200 max-w-[200px]"
          >
            <option value="">{lang === 'zh-CN' ? '— 選擇專案 —' : '— Select Project —'}</option>
            {state?.projects.map(p => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={handleNewProject}
            data-testid="new-project-btn"
            className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 border border-slate-700"
          >
            <FolderPlus className="w-3.5 h-3.5 text-amber-400" /> {t('newProject', lang)}
          </button>
        </div>

        {/* Right engine & language controls */}
        <div className="flex items-center gap-2 text-xs shrink-0">
          <span
            data-testid="backend-badge"
            className={`px-2 py-1 rounded-md border flex items-center gap-1.5 ${
              state?.backend_effective === 'comfyui'
                ? 'bg-emerald-500/10 border-emerald-500/40 text-emerald-300'
                : 'bg-cyan-500/10 border-cyan-500/40 text-cyan-300'
            }`}
          >
            <Cpu className="w-3.5 h-3.5" />
            {state?.backend_effective === 'comfyui' ? 'ComfyUI GPU' : 'Fixture (Zero-GPU)'}
          </span>

          <button
            type="button"
            onClick={handleToggleComfyMode}
            data-testid="comfy-mode-toggle"
            className="px-2.5 py-1 rounded-md bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 flex items-center gap-1"
          >
            {state?.comfy_mode === 'native' ? t('comfyNative', lang) : t('comfyStudio', lang)}
            <ExternalLink className="w-3 h-3 text-slate-400" />
          </button>

          <button
            type="button"
            onClick={() => setLang(l => (l === 'zh-CN' ? 'en' : 'zh-CN'))}
            data-testid="lang-toggle"
            className="px-2 py-1 rounded-md bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 flex items-center gap-1"
          >
            <Languages className="w-3.5 h-3.5 text-amber-400" />
            {lang === 'zh-CN' ? 'EN' : '中文'}
          </button>
        </div>
      </header>

      {/* Option A: 8 Modular Top Workbench Mode Tabs */}
      <nav className="h-11 shrink-0 border-b border-slate-800 bg-[#0d111a] px-4 flex items-center gap-1 overflow-x-auto">
        {TABS.map(({ id, icon: Icon }) => {
          const active = tab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => handleTabChange(id)}
              data-testid={`tab-${id}`}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition ${
                active
                  ? 'bg-amber-500 text-slate-950 font-semibold shadow-sm'
                  : 'text-slate-300 hover:bg-slate-800/80 hover:text-white'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {TAB_LABELS[id][lang]}
            </button>
          );
        })}
      </nav>

      {/* Main Content */}
      {tab === 'loras' ? (
        <main className="flex-1 overflow-y-auto p-6 max-w-6xl mx-auto w-full flex flex-col gap-6" data-testid="lora-model-lab">
          {/* Hardware & Shared Model Store Header */}
          <section className="rounded-2xl bg-[#111622] border border-slate-800 p-5 flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-bold text-slate-100">
                {lang === 'zh-CN' ? '4 層共享模型倉 & 12GB VRAM 防護' : '4-Layer Shared Model Store & 12GB VRAM Profile'}
              </h2>
              <p className="text-xs text-slate-400 mt-1">
                {lang === 'zh-CN'
                  ? `主目錄：${state?.models.primary_dir ?? '~/Models/shared'} · 自動複用既有權重，絕不重複下載`
                  : `Primary: ${state?.models.primary_dir ?? '~/Models/shared'} · Auto-reuses existing weights without redownloading`}
              </p>
            </div>
            <div className="flex items-center gap-3 text-xs">
              <div className="px-3 py-1.5 rounded-lg bg-[#0b0e14] border border-slate-700">
                GPU: <span className="text-amber-300 font-semibold">{state?.models.hardware.gpu_name || 'N/A'}</span>
                {state?.models.hardware.vram_mib ? ` (${state.models.hardware.vram_mib} MiB)` : ''}
              </div>
              <div className="px-3 py-1.5 rounded-lg bg-[#0b0e14] border border-slate-700">
                RAM: <span className="text-cyan-300 font-semibold">{state?.models.hardware.ram_gib ?? 0} GiB</span>
              </div>
            </div>
          </section>

          {/* 7 Modular Model Groups */}
          <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {state?.models.groups.map(grp => (
              <div key={grp.id} className="rounded-xl bg-[#111622] border border-slate-800 p-4 flex flex-col gap-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-semibold text-slate-100">
                        {lang === 'zh-CN' ? grp.label_zh : grp.label}
                      </span>
                      {grp.nsfw && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 border border-rose-500/30">
                          NSFW Opt-In
                        </span>
                      )}
                      {grp.reused_count > 0 && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                          {lang === 'zh-CN' ? `已複用 ${grp.reused_count} 檔` : `Reused ${grp.reused_count}`}
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-400 mt-0.5">
                      {grp.installed_count}/{grp.total_count} · {(grp.total_bytes / 1e9).toFixed(1)} GB
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleDownloadGroup(grp.id)}
                    className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-amber-500 hover:text-slate-950 text-xs font-medium transition shrink-0"
                  >
                    {grp.ready ? (lang === 'zh-CN' ? '已就緒' : 'Ready') : lang === 'zh-CN' ? '補齊缺項' : 'Sync Group'}
                  </button>
                </div>
                <div className="space-y-1">
                  {grp.models.map(m => (
                    <div key={m.id} className="flex items-center justify-between text-[11px] px-2 py-1 rounded bg-[#0b0e14]/70">
                      <span className="truncate text-slate-300">{m.filename}</span>
                      <div className="flex items-center gap-1.5 shrink-0 ml-2">
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] ${
                            m.commercial_ok ? 'bg-slate-800 text-slate-300' : 'bg-amber-500/20 text-amber-300'
                          }`}
                        >
                          {m.license}
                        </span>
                        <span className={m.present ? 'text-emerald-400' : 'text-slate-500'}>
                          {m.present ? '✓' : '○'}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </section>

          {/* Local LoRA Library Manager */}
          <section className="rounded-2xl bg-[#111622] border border-slate-800 p-5 flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-slate-100">
                  {lang === 'zh-CN' ? '本地 LoRA 資產庫（僅允許安全 .safetensors）' : 'Local LoRA Library (.safetensors verified)'}
                </h3>
                <p className="text-xs text-slate-400">
                  {lang === 'zh-CN'
                    ? '自動解析 safetensors 檔頭識別 Krea 2 / MOSS / Z-Image 基底與觸發詞'
                    : 'Inspects safetensors headers safely to auto-detect Krea 2 / MOSS / Z-Image target family & triggers'}
                </p>
              </div>
              <button
                type="button"
                onClick={handleImportLora}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500 text-slate-950 font-semibold text-xs hover:bg-amber-400"
              >
                <Upload className="w-3.5 h-3.5" /> {lang === 'zh-CN' ? '匯入本地 LoRA' : 'Import Local LoRA'}
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
              {(state?.loras ?? []).length === 0 ? (
                <div className="text-xs text-slate-500 col-span-3 py-4 text-center border border-dashed border-slate-800 rounded-xl">
                  {lang === 'zh-CN' ? '目前尚未掃描到本機 LoRA，點擊右上角匯入或先補齊模型群組。' : 'No local LoRAs detected yet. Import a .safetensors file or sync a pack.'}
                </div>
              ) : (
                state?.loras.map(l => (
                  <div key={l.id} className="p-3 rounded-xl bg-[#0b0e14] border border-slate-800 flex flex-col gap-1 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-200 truncate">{l.filename}</span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-amber-300">{l.family}</span>
                    </div>
                    <div className="text-[11px] text-slate-400">
                      {l.category} · str={l.recommended_strength} · {l.license}
                    </div>
                    {l.trigger_word && <div className="text-[11px] text-cyan-300 truncate">trigger: {l.trigger_word}</div>}
                  </div>
                ))
              )}
            </div>
          </section>
        </main>
      ) : (
        <main className="flex-1 flex min-h-0 overflow-hidden">
          {/* Left Parameter Inspector */}
          <aside className="w-88 shrink-0 border-r border-slate-800 bg-[#0f131d] overflow-y-auto p-4 flex flex-col gap-4">
            {/* Zero-GPU Onboarding Samples when no project is open */}
            {!activeProject && (
              <div className="rounded-xl bg-[#151b2b] border border-amber-500/30 p-3.5 flex flex-col gap-2">
                <div className="text-xs font-semibold text-amber-300">{t('trySamples', lang)}</div>
                <p className="text-[11px] text-slate-400">{t('noProjectHint', lang)}</p>
                <div className="flex flex-col gap-1.5 mt-1">
                  {state?.samples.map(s => (
                    <button
                      key={s.id}
                      type="button"
                      disabled={busy}
                      onClick={() => handleSample(s.id)}
                      data-testid={`sample-${s.id}`}
                      className="text-left px-3 py-2 rounded-lg bg-[#0b0e14] hover:bg-slate-800 border border-slate-700 text-xs flex items-center justify-between"
                    >
                      <span className="font-medium text-slate-200 truncate">{s.name}</span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300">{s.mode}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Pipeline Selector */}
            <div className="flex flex-col gap-1.5">
              <label className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">{t('pipeline', lang)}</label>
              <select
                value={pipeline}
                onChange={e => setPipeline(e.target.value)}
                data-testid="pipeline-select"
                className="bg-[#161c2b] border border-slate-700 rounded-lg px-2.5 py-2 text-xs text-slate-100"
              >
                {availablePipelines.map(p => (
                  <option key={p} value={p}>
                    {PIPELINE_LABELS[p]?.[lang] ?? p}
                  </option>
                ))}
              </select>
            </div>

            {/* Reference Image Slot for reference-driven modes */}
            {['style', 'sheet', 'edit', 'pose', 'upscale'].includes(tab) && (
              <div className="rounded-xl bg-[#141a28] border border-slate-800 p-3 flex flex-col gap-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-300">
                    {lang === 'zh-CN' ? '參考圖 / 串接輸入' : 'Reference / Chained Input'}
                  </span>
                  <button
                    type="button"
                    onClick={() => handleImportImage('source')}
                    className="text-[11px] text-amber-300 hover:underline flex items-center gap-1"
                  >
                    <Upload className="w-3 h-3" /> {t('importImage', lang)}
                  </button>
                </div>
                {sourceArtifact ? (
                  <div className="flex items-center gap-2 bg-[#0b0e14] p-1.5 rounded-lg border border-slate-700">
                    <img src={assetUrl(sourceArtifact.image_path)} alt="Source" className="w-12 h-12 rounded object-cover" />
                    <div className="min-w-0 flex-1 text-[11px]">
                      <div className="text-slate-200 font-medium truncate">{sourceArtifact.id}</div>
                      <div className="text-slate-400">
                        {sourceArtifact.width}×{sourceArtifact.height}
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="text-[11px] text-slate-500">
                    {lang === 'zh-CN' ? '未指定來源圖（可由其他分頁一鍵串接或手動匯入）' : 'No source bound (chain from another tab or import)'}
                  </div>
                )}

                {tab === 'edit' && (
                  <div className="flex items-center justify-between pt-1 border-t border-slate-800 text-[11px]">
                    <span className="text-slate-400 truncate">{sourceBPath ? `B: ${sourceBPath.split('/').pop()}` : 'Image B (Optional)'}</span>
                    <button
                      type="button"
                      onClick={() => handleImportImage('source_b')}
                      className="text-cyan-300 hover:underline shrink-0"
                    >
                      {t('importImageB', lang)}
                    </button>
                  </div>
                )}
              </div>
            )}

            {/* 397 Style Picker */}
            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
                  {lang === 'zh-CN' ? '397 美術風格預設' : '397 Style Preset'}
                </span>
                {selectedStyle && (
                  <button type="button" onClick={() => setSelectedStyle(null)} className="text-[11px] text-slate-400 hover:text-rose-300">
                    {t('clearStyle', lang)}
                  </button>
                )}
              </div>
              <button
                type="button"
                onClick={() => setStyleModalOpen(true)}
                data-testid="open-style-modal-btn"
                className="w-full px-3 py-2 rounded-lg bg-[#161c2b] hover:bg-[#1d2538] border border-slate-700 text-xs text-left flex items-center justify-between"
              >
                <span className="truncate text-amber-300 font-medium">
                  {selectedStyle ? `${selectedStyle.label_zh} · ${selectedStyle.label_en}` : t('stylePicker', lang)}
                </span>
                <SlidersHorizontal className="w-3.5 h-3.5 text-slate-400 shrink-0" />
              </button>
            </div>

            {/* Bilingual Prompts */}
            <div className="flex flex-col gap-1.5">
              <label className="text-[11px] font-semibold text-slate-400">{t('promptEn', lang)}</label>
              <textarea
                rows={3}
                value={promptEn}
                onChange={e => setPromptEn(e.target.value)}
                data-testid="prompt-en-input"
                className="bg-[#0b0e14] border border-slate-700 rounded-lg p-2 text-xs text-slate-100 resize-y focus:outline-none focus:border-amber-500"
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <label className="text-[11px] font-semibold text-slate-400">{t('promptZh', lang)}</label>
              <textarea
                rows={2}
                value={promptZh}
                onChange={e => setPromptZh(e.target.value)}
                data-testid="prompt-zh-input"
                className="bg-[#0b0e14] border border-slate-700 rounded-lg p-2 text-xs text-slate-100 resize-y focus:outline-none focus:border-amber-500"
              />
            </div>

            {/* Mode-Specific Controls */}
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="text-[11px] text-slate-400 block mb-1">{t('aspect', lang)}</label>
                <select
                  value={aspect}
                  onChange={e => setAspect(e.target.value)}
                  className="w-full bg-[#161c2b] border border-slate-700 rounded-lg px-2 py-1.5 text-xs"
                >
                  {['1:1', '2:3', '3:2', '3:4', '4:3', '9:16', '16:9', 'sheet'].map(a => (
                    <option key={a} value={a}>
                      {a}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block mb-1">{t('seed', lang)}</label>
                <input
                  type="number"
                  value={seed}
                  onChange={e => setSeed(Number(e.target.value))}
                  className="w-full bg-[#161c2b] border border-slate-700 rounded-lg px-2 py-1.5 text-xs"
                />
              </div>
            </div>

            {tab === 'pixel' && (
              <div className="rounded-xl bg-[#141a28] border border-slate-800 p-3 flex flex-col gap-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-slate-300">Pixel Grid</span>
                  <div className="flex gap-1">
                    {([32, 64, 128] as const).map(g => (
                      <button
                        key={g}
                        type="button"
                        onClick={() => setPixelGrid(g)}
                        data-testid={`pixel-grid-${g}`}
                        className={`px-2 py-0.5 rounded ${pixelGrid === g ? 'bg-amber-500 text-slate-950 font-semibold' : 'bg-slate-800 text-slate-300'}`}
                      >
                        {g}×{g}
                      </button>
                    ))}
                  </div>
                </div>
                <label className="flex items-center justify-between text-slate-300">
                  <span>Max Palette Colors ({maxColors})</span>
                  <input type="range" min={8} max={64} value={maxColors} onChange={e => setMaxColors(Number(e.target.value))} className="w-28 accent-amber-500" />
                </label>
                <label className="flex items-center gap-2 text-slate-300">
                  <input type="checkbox" checked={removeBg} onChange={e => setRemoveBg(e.target.checked)} className="accent-amber-500" />
                  <span>{lang === 'zh-CN' ? '自動去背 + 硬二值透明通道' : 'Auto Cutout + Hard Binary Alpha'}</span>
                </label>
              </div>
            )}

            {tab === 'edit' && (
              <div className="rounded-xl bg-[#141a28] border border-slate-800 p-3 flex flex-col gap-2 text-xs">
                {pipeline === 'krea2_edit_v2' && (
                  <div className="flex gap-1">
                    {(['identity', 'general'] as const).map(k => (
                      <button
                        key={k}
                        type="button"
                        onClick={() => setEditKind(k)}
                        className={`flex-1 py-1 rounded ${editKind === k ? 'bg-amber-500 text-slate-950 font-semibold' : 'bg-slate-800 text-slate-300'}`}
                      >
                        {k === 'identity' ? 'Identity V2' : 'General V2'}
                      </button>
                    ))}
                  </div>
                )}
                <label className="flex items-center justify-between text-slate-300">
                  <span>ref_boost ({refBoost.toFixed(1)})</span>
                  <input type="range" min={0.5} max={6} step={0.5} value={refBoost} onChange={e => setRefBoost(Number(e.target.value))} className="w-28 accent-amber-500" />
                </label>
                <label className="flex items-center justify-between text-slate-300">
                  <span>ref_boost_a ({refBoostA.toFixed(1)})</span>
                  <input type="range" min={0.5} max={4} step={0.5} value={refBoostA} onChange={e => setRefBoostA(Number(e.target.value))} className="w-28 accent-amber-500" />
                </label>
                <label className="flex items-center justify-between text-slate-300">
                  <span>grounding_px ({groundingPx})</span>
                  <input type="range" min={0} max={1024} step={128} value={groundingPx} onChange={e => setGroundingPx(Number(e.target.value))} className="w-28 accent-amber-500" />
                </label>
                {maskPath && <div className="text-[11px] text-emerald-400">✓ Mask ready for inpainting</div>}
              </div>
            )}

            {tab === 'upscale' && (
              <div className="rounded-xl bg-[#141a28] border border-slate-800 p-3 flex flex-col gap-2 text-xs">
                <label className="flex items-center justify-between text-slate-300">
                  <span>Scale ({scaleBy}x)</span>
                  <input type="range" min={1.25} max={2.5} step={0.25} value={scaleBy} onChange={e => setScaleBy(Number(e.target.value))} className="w-28 accent-amber-500" />
                </label>
                <label className="flex items-center justify-between text-slate-300">
                  <span>Target MP ({targetMp} MP)</span>
                  <input type="range" min={4} max={16} step={2} value={targetMp} onChange={e => setTargetMp(Number(e.target.value))} className="w-28 accent-amber-500" />
                </label>
              </div>
            )}

            {tab === 'pose' && (
              <div className="rounded-xl bg-[#141a28] border border-slate-800 p-3 text-xs">
                <label className="flex items-center justify-between text-slate-300">
                  <span>Control Strength ({controlStrength.toFixed(2)})</span>
                  <input type="range" min={0.2} max={1.0} step={0.05} value={controlStrength} onChange={e => setControlStrength(Number(e.target.value))} className="w-28 accent-amber-500" />
                </label>
              </div>
            )}

            {/* Multi-LoRA Stacker (up to 5 slots) */}
            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between text-[11px]">
                <span className="font-semibold text-slate-400 uppercase tracking-wider">LoRA Stack ({selectedLoras.length}/5)</span>
                {selectedLoras.length < 5 && (state?.loras.length ?? 0) > 0 && (
                  <button
                    type="button"
                    onClick={() => {
                      const first = state!.loras[0];
                      setSelectedLoras(prev => [
                        ...prev,
                        { filename: first.filename, strength: first.recommended_strength, trigger_word: first.trigger_word, family: first.family },
                      ]);
                    }}
                    className="text-amber-300 flex items-center gap-0.5 hover:underline"
                  >
                    <Plus className="w-3 h-3" /> Add
                  </button>
                )}
              </div>
              {selectedLoras.map((item, idx) => (
                <div key={idx} className="flex items-center gap-1.5 bg-[#141a28] p-1.5 rounded-lg border border-slate-800 text-[11px]">
                  <select
                    value={item.filename}
                    onChange={e => {
                      const found = state?.loras.find(l => l.filename === e.target.value);
                      setSelectedLoras(prev =>
                        prev.map((x, i) =>
                          i === idx
                            ? {
                                filename: e.target.value,
                                strength: found?.recommended_strength ?? x.strength,
                                trigger_word: found?.trigger_word ?? '',
                                family: found?.family ?? 'krea2',
                              }
                            : x
                        )
                      );
                    }}
                    className="flex-1 bg-[#0b0e14] border border-slate-700 rounded px-1.5 py-1 truncate"
                  >
                    {state?.loras.map(l => (
                      <option key={l.filename} value={l.filename}>
                        {l.filename}
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    step={0.05}
                    min={0}
                    max={2}
                    value={item.strength}
                    onChange={e => setSelectedLoras(prev => prev.map((x, i) => (i === idx ? { ...x, strength: Number(e.target.value) } : x)))}
                    className="w-14 bg-[#0b0e14] border border-slate-700 rounded px-1 py-1 text-center"
                  />
                  <button type="button" onClick={() => setSelectedLoras(prev => prev.filter((_, i) => i !== idx))} className="text-slate-400 hover:text-rose-400">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>

            {/* Opt-In Switches */}
            <div className="flex flex-col gap-1.5 text-xs border-t border-slate-800 pt-3">
              {pipeline.includes('moss') && (
                <label className="flex items-center gap-2 text-slate-300">
                  <input type="checkbox" checked={fast8Step} onChange={e => setFast8Step(e.target.checked)} className="accent-amber-500" />
                  <span>{lang === 'zh-CN' ? 'MOSS 8 步 DMD 加速 LoRA' : 'MOSS 8-Step DMD Speed LoRA'}</span>
                </label>
              )}
              <label className="flex items-center gap-2 text-rose-300">
                <input
                  type="checkbox"
                  checked={nsfw}
                  onChange={e => setNsfw(e.target.checked)}
                  data-testid="nsfw-toggle"
                  className="accent-rose-500"
                />
                <ShieldAlert className="w-3.5 h-3.5" />
                <span>{t('nsfwToggle', lang)}</span>
              </label>
            </div>

            {/* Action Buttons */}
            <div className="flex flex-col gap-2 mt-auto pt-2">
              <button
                type="button"
                disabled={busy}
                onClick={handleGenerate}
                data-testid="generate-btn"
                className="w-full py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 font-bold text-sm flex items-center justify-center gap-2 shadow-lg shadow-amber-500/20"
              >
                <Play className="w-4 h-4 fill-current" />
                {busy ? t('running', lang) : t('generate', lang)}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={handleDryCompile}
                data-testid="dry-compile-btn"
                className="w-full py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs flex items-center justify-center gap-1.5"
              >
                <Code2 className="w-3.5 h-3.5 text-cyan-400" /> {t('dryCompile', lang)}
              </button>
            </div>
          </aside>

          {/* Center Stage Viewer */}
          <section className="flex-1 flex flex-col min-w-0 bg-[#0b0e14]">
            {/* View Toolbar */}
            <div className="h-11 shrink-0 border-b border-slate-800/80 px-4 flex items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-1">
                {(['preview', 'compare', 'mask', 'panels', 'graph'] as ViewKind[]).map(vk => {
                  if (vk === 'mask' && tab !== 'edit') return null;
                  if (vk === 'panels' && !activeArtifact?.extras?.sheet) return null;
                  if (vk === 'compare' && (!activeArtifact || !parentArtifact)) return null;
                  const labelKey =
                    vk === 'preview'
                      ? 'viewOutput'
                      : vk === 'compare'
                        ? 'viewCompare'
                        : vk === 'mask'
                          ? 'viewMask'
                          : vk === 'panels'
                            ? 'viewPanels'
                            : 'viewGraph';
                  return (
                    <button
                      key={vk}
                      type="button"
                      onClick={() => setViewKind(vk)}
                      data-testid={`view-${vk}`}
                      className={`px-2.5 py-1 rounded-md ${viewKind === vk ? 'bg-slate-800 text-amber-300 font-semibold' : 'text-slate-400 hover:text-slate-200'}`}
                    >
                      {t(labelKey, lang)}
                    </button>
                  );
                })}
              </div>

              {activeArtifact && (
                <div className="flex items-center gap-2">
                  <span
                    data-testid="qa-badge"
                    className={`px-2 py-0.5 rounded-full text-[11px] flex items-center gap-1 ${
                      activeArtifact.qa.passed
                        ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                        : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                    }`}
                  >
                    <CheckCircle2 className="w-3 h-3" /> QA {activeArtifact.qa.total_score ?? 100}/100
                  </span>
                  <button
                    type="button"
                    onClick={handleExportPng}
                    className="px-2.5 py-1 rounded-md bg-slate-800 hover:bg-slate-700 text-slate-200 flex items-center gap-1"
                  >
                    <Download className="w-3.5 h-3.5" /> {t('exportPng', lang)}
                  </button>
                </div>
              )}
            </div>

            {/* Error / Status Banner */}
            {(errorMsg || statusMsg) && (
              <div
                className={`px-4 py-1.5 text-xs border-b ${
                  errorMsg
                    ? 'bg-rose-950/60 border-rose-800 text-rose-200'
                    : 'bg-slate-900/80 border-slate-800 text-slate-300'
                }`}
              >
                {errorMsg || statusMsg}
              </div>
            )}

            {/* Main Canvas Stage */}
            <div className="flex-1 overflow-auto p-5 flex items-center justify-center">
              {viewKind === 'graph' && (dryCompile || activeArtifact?.compiled) ? (
                <pre
                  data-testid="compiled-graph-json"
                  className="w-full h-full max-w-4xl bg-[#111622] border border-slate-800 rounded-xl p-4 text-[11px] text-cyan-200 overflow-auto"
                >
                  {JSON.stringify(dryCompile || activeArtifact?.compiled, null, 2)}
                </pre>
              ) : viewKind === 'mask' && (sourceArtifact || activeArtifact) ? (
                <MaskCanvas
                  sourceImagePath={(sourceArtifact ?? activeArtifact)!.image_path}
                  onSaveMask={handleSaveMask}
                  saveLabel={t('saveMask', lang)}
                  clearLabel={t('clearMask', lang)}
                />
              ) : viewKind === 'compare' && activeArtifact && parentArtifact ? (
                <CompareSlider
                  beforePath={parentArtifact.image_path}
                  afterPath={activeArtifact.image_path}
                  beforeLabel={`${parentArtifact.mode} (${parentArtifact.id})`}
                  afterLabel={`${activeArtifact.mode} (${activeArtifact.id})`}
                />
              ) : viewKind === 'panels' && activeArtifact?.extras?.sheet?.panels ? (
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3 w-full max-w-5xl" data-testid="sheet-panels-grid">
                  {Object.entries(activeArtifact.extras.sheet.panels as Record<string, string>).map(([name, p]) => (
                    <div key={name} className="rounded-xl bg-[#111622] border border-slate-800 p-2 flex flex-col gap-1.5">
                      <img src={assetUrl(p)} alt={name} className="w-full h-64 object-contain checker-bg rounded-lg" />
                      <div className="text-xs text-center font-semibold uppercase text-amber-300">{name}</div>
                    </div>
                  ))}
                </div>
              ) : activeArtifact ? (
                <div className="flex flex-col items-center gap-3 max-w-full">
                  <div className="rounded-2xl overflow-hidden border border-slate-800 checker-bg shadow-2xl p-2">
                    <img
                      src={assetUrl(activeArtifact.extras?.pixel?.preview_path || activeArtifact.image_path)}
                      alt={activeArtifact.id}
                      data-testid="stage-preview-img"
                      className={`max-h-[540px] max-w-full object-contain rounded-lg ${activeArtifact.mode === 'pixel' ? 'pixelated' : ''}`}
                    />
                  </div>
                  <div className="text-xs text-slate-400 flex flex-wrap items-center gap-3">
                    <span>
                      {activeArtifact.mode} / <strong className="text-slate-200">{activeArtifact.pipeline}</strong>
                    </span>
                    <span>
                      {activeArtifact.width}×{activeArtifact.height}
                    </span>
                    {activeArtifact.extras?.pixel && (
                      <span className="text-amber-300">
                        {activeArtifact.extras.pixel.color_count} colors · Hard Binary Alpha
                      </span>
                    )}
                    {activeArtifact.extras?.color_matched && <span className="text-emerald-300">MKL ColorMatched</span>}
                  </div>
                </div>
              ) : (
                <div className="text-center max-w-md flex flex-col items-center gap-3">
                  <Sparkles className="w-10 h-10 text-amber-400/80" />
                  <h2 className="text-lg font-bold text-slate-100">Krea 2 + MOSS-Image + Z-Image</h2>
                  <p className="text-xs text-slate-400 leading-relaxed">{t('noProjectHint', lang)}</p>
                </div>
              )}
            </div>

            {/* One-Click Cross-Mode Pipeline Chaining Bar */}
            {activeArtifact && (
              <div className="shrink-0 border-t border-slate-800 bg-[#0f131d] px-4 py-2.5 flex items-center justify-between gap-2 flex-wrap">
                <span className="text-[11px] font-semibold text-slate-400 flex items-center gap-1">
                  <ArrowRight className="w-3.5 h-3.5 text-amber-400" /> {t('chainTitle', lang)}:
                </span>
                <div className="flex items-center gap-1.5 flex-wrap">
                  {(['style', 'sheet', 'edit', 'pose', 'pixel', 'upscale'] as StudioTab[]).map(target => (
                    <button
                      key={target}
                      type="button"
                      disabled={busy}
                      onClick={() => handleChain(target)}
                      data-testid={`chain-to-${target}`}
                      className="px-2.5 py-1 rounded-lg bg-[#182032] hover:bg-amber-500 hover:text-slate-950 border border-slate-700 text-xs transition"
                    >
                      → {TAB_LABELS[target][lang]}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </section>

          {/* Right Lineage & History Strip */}
          <aside className="w-60 shrink-0 border-l border-slate-800 bg-[#0f131d] p-3 flex flex-col gap-2.5 overflow-y-auto">
            <div className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
              {t('history', lang)} ({artifacts.length})
            </div>
            {artifacts.map(art => {
              const selected = art.id === activeArtifact?.id;
              return (
                <button
                  key={art.id}
                  type="button"
                  onClick={() => {
                    setSelectedArtifactId(art.id);
                    setViewKind('preview');
                  }}
                  data-testid={`artifact-card-${art.id}`}
                  className={`text-left rounded-xl p-2 border transition flex flex-col gap-1.5 ${
                    selected
                      ? 'bg-[#1a2235] border-amber-500/80'
                      : 'bg-[#121724] border-slate-800 hover:border-slate-700'
                  }`}
                >
                  <img
                    src={assetUrl(art.extras?.pixel?.preview_path || art.image_path)}
                    alt={art.id}
                    className={`w-full h-28 object-cover rounded-lg checker-bg ${art.mode === 'pixel' ? 'pixelated' : ''}`}
                  />
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-semibold text-amber-300">{art.mode}</span>
                    <span className="text-slate-400">
                      {art.width}×{art.height}
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-400 truncate">
                    {art.pipeline}
                    {art.parent_artifact_id ? ` ← ${art.parent_artifact_id.slice(-6)}` : ''}
                  </div>
                </button>
              );
            })}
          </aside>
        </main>
      )}

      <StyleBrowserModal
        open={styleModalOpen}
        lang={lang}
        categories={state?.style_categories ?? []}
        onClose={() => setStyleModalOpen(false)}
        onSelect={st => setSelectedStyle(st)}
      />
    </div>
  );
};
