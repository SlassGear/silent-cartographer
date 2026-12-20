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
  Moon,
  Sun,
} from 'lucide-react';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { NativeSelect } from '@/components/ui/native-select';
import { Textarea } from '@/components/ui/textarea';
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
  const [dark, setDark] = useState(false);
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
  const [batchMode, setBatchMode] = useState(false);
  const [batchPromptsText, setBatchPromptsText] = useState('');
  const [dryCompile, setDryCompile] = useState<any>(null);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
  }, [dark]);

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
      setStatusMsg(
        lang === 'zh-CN'
          ? `編譯完成：${res.stages.length} 階段 / ${res.vram_flush_barriers} 次顯存清理屏障`
          : `Compiled: ${res.stages.length} stage(s)`
      );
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
      if (batchMode && tab === 'concept') {
        const lines = batchPromptsText
          .split('\n')
          .map(s => s.trim())
          .filter(Boolean);
        if (lines.length === 0) throw new Error('Batch prompt list is empty');
        const res = await window.studio.call<{ artifacts: ArtifactRecord[]; state: StudioState }>('job.runBatch', {
          project_id: pid,
          recipe: buildCurrentRecipe(),
          prompts: lines,
        });
        setState(res.state);
        const last = res.artifacts[res.artifacts.length - 1];
        if (last) {
          setSelectedArtifactId(last.id);
          setDryCompile(last.compiled);
        }
        setViewKind('preview');
        setStatusMsg(lang === 'zh-CN' ? `批次完成：共生成 ${res.artifacts.length} 張` : `Batch complete: ${res.artifacts.length} images`);
        return;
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
    <div className="h-screen w-screen flex flex-col bg-background text-foreground overflow-hidden">
      {/* Top Header (ShadcnUI Zinc Default) */}
      <header className="h-12 shrink-0 border-b border-border bg-card px-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex items-center gap-2 shrink-0">
            <div className="w-7 h-7 rounded-md bg-primary text-primary-foreground flex items-center justify-center font-bold text-xs">
              K2
            </div>
            <div className="leading-tight">
              <div className="text-sm font-semibold tracking-tight">Krea Image Studio</div>
              <div className="text-[11px] text-muted-foreground">Krea 2 + MOSS + Z-Image</div>
            </div>
          </div>

          <div className="h-5 w-px bg-border mx-1" />

          <NativeSelect
            size="sm"
            value={activeProject?.id ?? ''}
            onChange={e => e.target.value && loadState(e.target.value)}
            data-testid="project-select"
            className="max-w-[200px]"
          >
            <option value="">{lang === 'zh-CN' ? '— 選擇專案 —' : '— Select Project —'}</option>
            {state?.projects.map(p => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </NativeSelect>

          <Button type="button" size="sm" variant="outline" onClick={handleNewProject} data-testid="new-project-btn">
            <FolderPlus className="w-3.5 h-3.5" /> {t('newProject', lang)}
          </Button>
        </div>

        <div className="flex items-center gap-2 text-xs shrink-0">
          <Badge variant={state?.backend_effective === 'comfyui' ? 'default' : 'secondary'} data-testid="backend-badge" className="gap-1">
            <Cpu className="w-3 h-3" />
            {state?.backend_effective === 'comfyui' ? 'ComfyUI GPU' : 'Fixture (Zero-GPU)'}
          </Badge>

          <Button type="button" size="sm" variant="outline" onClick={handleToggleComfyMode} data-testid="comfy-mode-toggle">
            {state?.comfy_mode === 'native' ? t('comfyNative', lang) : t('comfyStudio', lang)}
            <ExternalLink className="w-3 h-3" />
          </Button>

          <Button type="button" size="icon-sm" variant="outline" onClick={() => setDark(d => !d)} data-testid="theme-toggle" title="Toggle Theme">
            {dark ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
          </Button>

          <Button type="button" size="sm" variant="outline" onClick={() => setLang(l => (l === 'zh-CN' ? 'en' : 'zh-CN'))} data-testid="lang-toggle">
            <Languages className="w-3.5 h-3.5" />
            {lang === 'zh-CN' ? 'EN' : '中文'}
          </Button>
        </div>
      </header>

      {/* Option A: 8 Modular Top Workbench Mode Tabs */}
      <nav className="h-11 shrink-0 border-b border-border bg-muted/40 px-4 flex items-center gap-1 overflow-x-auto">
        {TABS.map(({ id, icon: Icon }) => {
          const active = tab === id;
          return (
            <Button
              key={id}
              type="button"
              size="sm"
              variant={active ? 'default' : 'ghost'}
              onClick={() => handleTabChange(id)}
              data-testid={`tab-${id}`}
              className="whitespace-nowrap"
            >
              <Icon className="w-3.5 h-3.5" />
              {TAB_LABELS[id][lang]}
            </Button>
          );
        })}
      </nav>

      {/* Main Content */}
      {tab === 'loras' ? (
        <main className="flex-1 overflow-y-auto p-6 max-w-6xl mx-auto w-full flex flex-col gap-5" data-testid="lora-model-lab">
          <Card size="sm">
            <CardHeader className="flex-row items-center justify-between gap-4">
              <div>
                <CardTitle>{lang === 'zh-CN' ? '4 層共享模型倉 & 12GB VRAM 防護' : '4-Layer Shared Model Store & 12GB VRAM Profile'}</CardTitle>
                <CardDescription>
                  {lang === 'zh-CN'
                    ? `主目錄：${state?.models.primary_dir ?? '~/Models/shared'} · 國內鏡像優先：${(state?.models.mirrors ?? []).join(' → ')}`
                    : `Primary: ${state?.models.primary_dir ?? '~/Models/shared'} · China Mirrors: ${(state?.models.mirrors ?? []).join(' -> ')}`}
                </CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="outline">
                  GPU: {state?.models.hardware.gpu_name || 'N/A'}
                  {state?.models.hardware.vram_mib ? ` (${state.models.hardware.vram_mib} MiB)` : ''}
                </Badge>
                <Badge variant="outline">RAM: {state?.models.hardware.ram_gib ?? 0} GiB</Badge>
              </div>
            </CardHeader>
          </Card>

          <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {state?.models.groups.map(grp => (
              <Card key={grp.id} size="sm">
                <CardHeader className="flex-row items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <CardTitle className="text-sm">{lang === 'zh-CN' ? grp.label_zh : grp.label}</CardTitle>
                      {grp.nsfw && <Badge variant="destructive">NSFW Opt-In</Badge>}
                      {grp.reused_count > 0 && (
                        <Badge variant="secondary">
                          {lang === 'zh-CN' ? `已複用 ${grp.reused_count} 檔` : `Reused ${grp.reused_count}`}
                        </Badge>
                      )}
                    </div>
                    <CardDescription>
                      {grp.installed_count}/{grp.total_count} · {(grp.total_bytes / 1e9).toFixed(1)} GB
                    </CardDescription>
                  </div>
                  <Button
                    type="button"
                    size="xs"
                    variant={grp.ready ? 'secondary' : 'default'}
                    disabled={busy}
                    onClick={() => handleDownloadGroup(grp.id)}
                  >
                    {grp.ready ? (lang === 'zh-CN' ? '已就緒' : 'Ready') : lang === 'zh-CN' ? '補齊缺項' : 'Sync Group'}
                  </Button>
                </CardHeader>
                <CardContent className="space-y-1">
                  {grp.models.map(m => (
                    <div key={m.id} className="flex items-center justify-between text-xs px-2 py-1 rounded bg-muted/60">
                      <span className="truncate font-mono text-[11px]">{m.filename}</span>
                      <div className="flex items-center gap-1.5 shrink-0 ml-2">
                        <Badge variant={m.commercial_ok ? 'outline' : 'secondary'} className="text-[10px]">
                          {m.license}
                        </Badge>
                        <span className={m.present ? 'text-foreground font-bold' : 'text-muted-foreground'}>
                          {m.present ? '✓' : '○'}
                        </span>
                      </div>
                    </div>
                  ))}
                </CardContent>
              </Card>
            ))}
          </section>

          <Card size="sm">
            <CardHeader className="flex-row items-center justify-between">
              <div>
                <CardTitle>{lang === 'zh-CN' ? '本地 LoRA 資產庫（僅允許安全 .safetensors）' : 'Local LoRA Library (.safetensors verified)'}</CardTitle>
                <CardDescription>
                  {lang === 'zh-CN'
                    ? '自動解析 safetensors 檔頭識別 Krea 2 / MOSS / Z-Image 基底與觸發詞'
                    : 'Inspects safetensors headers safely to auto-detect Krea 2 / MOSS / Z-Image target family & triggers'}
                </CardDescription>
              </div>
              <Button type="button" size="sm" onClick={handleImportLora}>
                <Upload className="w-3.5 h-3.5" /> {lang === 'zh-CN' ? '匯入本地 LoRA' : 'Import Local LoRA'}
              </Button>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
                {(state?.loras ?? []).length === 0 ? (
                  <div className="text-xs text-muted-foreground col-span-3 py-6 text-center border border-dashed border-border rounded-lg">
                    {lang === 'zh-CN' ? '目前尚未掃描到本機 LoRA，點擊右上角匯入或先補齊模型群組。' : 'No local LoRAs detected yet. Import a .safetensors file or sync a pack.'}
                  </div>
                ) : (
                  state?.loras.map(l => (
                    <div key={l.id} className="p-3 rounded-lg bg-muted/40 border border-border flex flex-col gap-1 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold truncate">{l.filename}</span>
                        <Badge variant="secondary">{l.family}</Badge>
                      </div>
                      <div className="text-[11px] text-muted-foreground">
                        {l.category} · str={l.recommended_strength} · {l.license}
                      </div>
                      {l.trigger_word && <div className="text-[11px] font-mono truncate">trigger: {l.trigger_word}</div>}
                    </div>
                  ))
                )}
              </div>
            </CardContent>
          </Card>

          {(state?.models.not_found_on_hf ?? []).length > 0 && (
            <Card size="sm">
              <CardHeader>
                <CardTitle>{lang === 'zh-CN' ? '影片中未在 HuggingFace 找到的第三方網盤權重（已標記）' : 'Video 3rd-Party Weights Not Found on HuggingFace'}</CardTitle>
                <CardDescription>
                  {lang === 'zh-CN'
                    ? '為確保安全僅信任 HuggingFace / 國內鏡像來源；下列網盤專有檔已明確標記為 not_found_on_hf 並提供可信替代方案'
                    : 'Marked as not_found_on_hf with trusted open-source alternatives (or import manually as verified .safetensors)'}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-1.5">
                {state?.models.not_found_on_hf?.map(item => (
                  <div key={item.name} className="flex flex-wrap items-center justify-between gap-2 text-xs px-2.5 py-1.5 rounded bg-muted/40 border border-border">
                    <div className="flex items-center gap-2">
                      <Badge variant="outline">{item.video_ref}</Badge>
                      <span className="font-mono">{item.name}</span>
                      <Badge variant="secondary">not_found_on_hf</Badge>
                    </div>
                    <span className="text-[11px] text-muted-foreground">→ {item.alternative}</span>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </main>
      ) : (
        <main className="flex-1 flex min-h-0 overflow-hidden">
          {/* Left Parameter Inspector */}
          <aside className="w-88 shrink-0 border-r border-border bg-card overflow-y-auto p-4 flex flex-col gap-4">
            {!activeProject && (
              <Card size="sm" className="bg-muted/40">
                <CardHeader>
                  <CardTitle className="text-xs">{t('trySamples', lang)}</CardTitle>
                  <CardDescription className="text-[11px]">{t('noProjectHint', lang)}</CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-1.5">
                  {state?.samples.map(s => (
                    <Button
                      key={s.id}
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={busy}
                      onClick={() => handleSample(s.id)}
                      data-testid={`sample-${s.id}`}
                      className="justify-between bg-card"
                    >
                      <span className="truncate">{s.name}</span>
                      <Badge variant="secondary" className="text-[10px]">
                        {s.mode}
                      </Badge>
                    </Button>
                  ))}
                </CardContent>
              </Card>
            )}

            <div className="flex flex-col gap-1.5">
              <Label className="text-xs text-muted-foreground">{t('pipeline', lang)}</Label>
              <NativeSelect value={pipeline} onChange={e => setPipeline(e.target.value)} data-testid="pipeline-select" className="w-full">
                {availablePipelines.map(p => (
                  <option key={p} value={p}>
                    {PIPELINE_LABELS[p]?.[lang] ?? p}
                  </option>
                ))}
              </NativeSelect>
            </div>

            {['style', 'sheet', 'edit', 'pose', 'upscale'].includes(tab) && (
              <Card size="sm" className="bg-muted/30">
                <CardContent className="flex flex-col gap-2 pt-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium">{lang === 'zh-CN' ? '參考圖 / 串接輸入' : 'Reference / Chained Input'}</span>
                    <Button type="button" size="xs" variant="link" onClick={() => handleImportImage('source')}>
                      <Upload className="w-3 h-3" /> {t('importImage', lang)}
                    </Button>
                  </div>
                  {sourceArtifact ? (
                    <div className="flex items-center gap-2 bg-card p-1.5 rounded-md border border-border">
                      <img src={assetUrl(sourceArtifact.image_path)} alt="Source" className="w-11 h-11 rounded object-cover" />
                      <div className="min-w-0 flex-1 text-[11px]">
                        <div className="font-medium truncate">{sourceArtifact.id}</div>
                        <div className="text-muted-foreground">
                          {sourceArtifact.width}×{sourceArtifact.height}
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="text-[11px] text-muted-foreground">
                      {lang === 'zh-CN' ? '未指定來源圖（可由其他分頁一鍵串接或手動匯入）' : 'No source bound (chain from another tab or import)'}
                    </div>
                  )}

                  {tab === 'edit' && (
                    <div className="flex items-center justify-between pt-1.5 border-t border-border text-[11px]">
                      <span className="text-muted-foreground truncate">{sourceBPath ? `B: ${sourceBPath.split('/').pop()}` : 'Image B (Optional)'}</span>
                      <Button type="button" size="xs" variant="link" onClick={() => handleImportImage('source_b')}>
                        {t('importImageB', lang)}
                      </Button>
                    </div>
                  )}
                </CardContent>
              </Card>
            )}

            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between">
                <Label className="text-xs text-muted-foreground">{lang === 'zh-CN' ? '397 美術風格預設' : '397 Style Preset'}</Label>
                {selectedStyle && (
                  <Button type="button" size="xs" variant="ghost" onClick={() => setSelectedStyle(null)}>
                    {t('clearStyle', lang)}
                  </Button>
                )}
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setStyleModalOpen(true)}
                data-testid="open-style-modal-btn"
                className="w-full justify-between"
              >
                <span className="truncate">
                  {selectedStyle ? `${selectedStyle.label_zh} · ${selectedStyle.label_en}` : t('stylePicker', lang)}
                </span>
                <SlidersHorizontal className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
              </Button>
            </div>

            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between">
                <Label className="text-xs text-muted-foreground">{t('promptEn', lang)}</Label>
                {tab === 'concept' && (
                  <label className="flex items-center gap-1.5 text-[11px] text-muted-foreground cursor-pointer">
                    <input type="checkbox" checked={batchMode} onChange={e => setBatchMode(e.target.checked)} data-testid="batch-mode-toggle" className="accent-primary" />
                    <span>{lang === 'zh-CN' ? '批次佇列' : 'Batch List'}</span>
                  </label>
                )}
              </div>
              {batchMode && tab === 'concept' ? (
                <Textarea
                  rows={4}
                  value={batchPromptsText}
                  onChange={e => setBatchPromptsText(e.target.value)}
                  placeholder={lang === 'zh-CN' ? '每行一條提示詞，自動遞增種子逐張生成...' : 'One prompt per line, auto-incrementing seed...'}
                  data-testid="batch-prompts-input"
                  className="text-xs font-mono"
                />
              ) : (
                <Textarea rows={3} value={promptEn} onChange={e => setPromptEn(e.target.value)} data-testid="prompt-en-input" className="text-xs" />
              )}
            </div>

            <div className="flex flex-col gap-1.5">
              <Label className="text-xs text-muted-foreground">{t('promptZh', lang)}</Label>
              <Textarea rows={2} value={promptZh} onChange={e => setPromptZh(e.target.value)} data-testid="prompt-zh-input" className="text-xs" />
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div className="flex flex-col gap-1">
                <Label className="text-xs text-muted-foreground">{t('aspect', lang)}</Label>
                <NativeSelect size="sm" value={aspect} onChange={e => setAspect(e.target.value)} className="w-full">
                  {['1:1', '2:3', '3:2', '3:4', '4:3', '9:16', '16:9', 'sheet'].map(a => (
                    <option key={a} value={a}>
                      {a}
                    </option>
                  ))}
                </NativeSelect>
              </div>
              <div className="flex flex-col gap-1">
                <Label className="text-xs text-muted-foreground">{t('seed', lang)}</Label>
                <Input type="number" value={seed} onChange={e => setSeed(Number(e.target.value))} className="h-7 text-xs" />
              </div>
            </div>

            {tab === 'pixel' && (
              <Card size="sm" className="bg-muted/30">
                <CardContent className="flex flex-col gap-2 pt-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium">Pixel Grid</span>
                    <div className="flex gap-1">
                      {([32, 64, 128] as const).map(g => (
                        <Button
                          key={g}
                          type="button"
                          size="xs"
                          variant={pixelGrid === g ? 'default' : 'outline'}
                          onClick={() => setPixelGrid(g)}
                          data-testid={`pixel-grid-${g}`}
                        >
                          {g}×{g}
                        </Button>
                      ))}
                    </div>
                  </div>
                  <label className="flex items-center justify-between text-muted-foreground">
                    <span>Max Colors ({maxColors})</span>
                    <input type="range" min={8} max={64} value={maxColors} onChange={e => setMaxColors(Number(e.target.value))} className="w-28 accent-primary" />
                  </label>
                  <label className="flex items-center gap-2">
                    <input type="checkbox" checked={removeBg} onChange={e => setRemoveBg(e.target.checked)} className="accent-primary" />
                    <span>{lang === 'zh-CN' ? '自動去背 + 硬二值透明通道' : 'Auto Cutout + Hard Binary Alpha'}</span>
                  </label>
                </CardContent>
              </Card>
            )}

            {tab === 'edit' && (
              <Card size="sm" className="bg-muted/30">
                <CardContent className="flex flex-col gap-2 pt-3 text-xs">
                  {pipeline === 'krea2_edit_v2' && (
                    <div className="flex gap-1">
                      {(['identity', 'general'] as const).map(k => (
                        <Button
                          key={k}
                          type="button"
                          size="xs"
                          variant={editKind === k ? 'default' : 'outline'}
                          onClick={() => setEditKind(k)}
                          className="flex-1"
                        >
                          {k === 'identity' ? 'Identity V2' : 'General V2'}
                        </Button>
                      ))}
                    </div>
                  )}
                  <label className="flex items-center justify-between text-muted-foreground">
                    <span>ref_boost ({refBoost.toFixed(1)})</span>
                    <input type="range" min={0.5} max={6} step={0.5} value={refBoost} onChange={e => setRefBoost(Number(e.target.value))} className="w-28 accent-primary" />
                  </label>
                  <label className="flex items-center justify-between text-muted-foreground">
                    <span>ref_boost_a ({refBoostA.toFixed(1)})</span>
                    <input type="range" min={0.5} max={4} step={0.5} value={refBoostA} onChange={e => setRefBoostA(Number(e.target.value))} className="w-28 accent-primary" />
                  </label>
                  <label className="flex items-center justify-between text-muted-foreground">
                    <span>grounding_px ({groundingPx})</span>
                    <input type="range" min={0} max={1024} step={128} value={groundingPx} onChange={e => setGroundingPx(Number(e.target.value))} className="w-28 accent-primary" />
                  </label>
                  {maskPath && <Badge variant="secondary">✓ Mask ready for inpainting</Badge>}
                </CardContent>
              </Card>
            )}

            {tab === 'upscale' && (
              <Card size="sm" className="bg-muted/30">
                <CardContent className="flex flex-col gap-2 pt-3 text-xs">
                  <label className="flex items-center justify-between text-muted-foreground">
                    <span>Scale ({scaleBy}x)</span>
                    <input type="range" min={1.25} max={2.5} step={0.25} value={scaleBy} onChange={e => setScaleBy(Number(e.target.value))} className="w-28 accent-primary" />
                  </label>
                  <label className="flex items-center justify-between text-muted-foreground">
                    <span>Target MP ({targetMp} MP)</span>
                    <input type="range" min={4} max={16} step={2} value={targetMp} onChange={e => setTargetMp(Number(e.target.value))} className="w-28 accent-primary" />
                  </label>
                </CardContent>
              </Card>
            )}

            {tab === 'pose' && (
              <Card size="sm" className="bg-muted/30">
                <CardContent className="pt-3 text-xs">
                  <label className="flex items-center justify-between text-muted-foreground">
                    <span>Control Strength ({controlStrength.toFixed(2)})</span>
                    <input type="range" min={0.2} max={1.0} step={0.05} value={controlStrength} onChange={e => setControlStrength(Number(e.target.value))} className="w-28 accent-primary" />
                  </label>
                </CardContent>
              </Card>
            )}

            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between text-xs">
                <Label className="text-xs text-muted-foreground">LoRA Stack ({selectedLoras.length}/5)</Label>
                {selectedLoras.length < 5 && (state?.loras.length ?? 0) > 0 && (
                  <Button
                    type="button"
                    size="xs"
                    variant="ghost"
                    onClick={() => {
                      const first = state!.loras[0];
                      setSelectedLoras(prev => [
                        ...prev,
                        { filename: first.filename, strength: first.recommended_strength, trigger_word: first.trigger_word, family: first.family },
                      ]);
                    }}
                  >
                    <Plus className="w-3 h-3" /> Add
                  </Button>
                )}
              </div>
              {selectedLoras.map((item, idx) => (
                <div key={idx} className="flex items-center gap-1.5 bg-muted/40 p-1.5 rounded-md border border-border text-xs">
                  <NativeSelect
                    size="sm"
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
                    className="flex-1"
                  >
                    {state?.loras.map(l => (
                      <option key={l.filename} value={l.filename}>
                        {l.filename}
                      </option>
                    ))}
                  </NativeSelect>
                  <Input
                    type="number"
                    step={0.05}
                    min={0}
                    max={2}
                    value={item.strength}
                    onChange={e => setSelectedLoras(prev => prev.map((x, i) => (i === idx ? { ...x, strength: Number(e.target.value) } : x)))}
                    className="w-14 h-7 text-xs text-center"
                  />
                  <Button type="button" size="icon-xs" variant="ghost" onClick={() => setSelectedLoras(prev => prev.filter((_, i) => i !== idx))}>
                    <Trash2 className="w-3.5 h-3.5" />
                  </Button>
                </div>
              ))}
            </div>

            <div className="flex flex-col gap-1.5 text-xs border-t border-border pt-3">
              {pipeline.includes('moss') && (
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={fast8Step} onChange={e => setFast8Step(e.target.checked)} className="accent-primary" />
                  <span>{lang === 'zh-CN' ? 'MOSS 8 步 DMD 加速 LoRA' : 'MOSS 8-Step DMD Speed LoRA'}</span>
                </label>
              )}
              <label className="flex items-center gap-2 text-destructive">
                <input type="checkbox" checked={nsfw} onChange={e => setNsfw(e.target.checked)} data-testid="nsfw-toggle" className="accent-destructive" />
                <ShieldAlert className="w-3.5 h-3.5" />
                <span>{t('nsfwToggle', lang)}</span>
              </label>
            </div>

            <div className="flex flex-col gap-2 mt-auto pt-2">
              <Button type="button" disabled={busy} onClick={handleGenerate} data-testid="generate-btn" className="w-full">
                <Play className="w-3.5 h-3.5 fill-current" />
                {busy ? t('running', lang) : t('generate', lang)}
              </Button>
              <Button type="button" variant="outline" size="sm" disabled={busy} onClick={handleDryCompile} data-testid="dry-compile-btn" className="w-full">
                <Code2 className="w-3.5 h-3.5" /> {t('dryCompile', lang)}
              </Button>
            </div>
          </aside>

          {/* Center Stage Viewer */}
          <section className="flex-1 flex flex-col min-w-0 bg-background">
            <div className="h-11 shrink-0 border-b border-border bg-card px-4 flex items-center justify-between gap-2 text-xs">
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
                    <Button
                      key={vk}
                      type="button"
                      size="xs"
                      variant={viewKind === vk ? 'secondary' : 'ghost'}
                      onClick={() => setViewKind(vk)}
                      data-testid={`view-${vk}`}
                    >
                      {t(labelKey, lang)}
                    </Button>
                  );
                })}
              </div>

              {activeArtifact && (
                <div className="flex items-center gap-2">
                  <Badge variant={activeArtifact.qa.passed ? 'secondary' : 'destructive'} data-testid="qa-badge" className="gap-1">
                    <CheckCircle2 className="w-3 h-3" /> QA {activeArtifact.qa.total_score ?? 100}/100
                  </Badge>
                  <Button type="button" size="xs" variant="outline" onClick={handleExportPng}>
                    <Download className="w-3.5 h-3.5" /> {t('exportPng', lang)}
                  </Button>
                </div>
              )}
            </div>

            {(errorMsg || statusMsg) && (
              <div className="px-4 pt-2">
                <Alert variant={errorMsg ? 'destructive' : 'default'} className="py-2">
                  <AlertDescription className="text-xs">{errorMsg || statusMsg}</AlertDescription>
                </Alert>
              </div>
            )}

            <div className="flex-1 overflow-auto p-5 flex items-center justify-center">
              {viewKind === 'graph' && (dryCompile || activeArtifact?.compiled) ? (
                <pre
                  data-testid="compiled-graph-json"
                  className="w-full h-full max-w-4xl bg-card border border-border rounded-lg p-4 text-[11px] font-mono overflow-auto"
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
                    <Card key={name} size="sm">
                      <CardContent className="p-2 flex flex-col gap-1.5">
                        <img src={assetUrl(p)} alt={name} className="w-full h-64 object-contain checker-bg rounded-md" />
                        <div className="text-xs text-center font-semibold uppercase">{name}</div>
                      </CardContent>
                    </Card>
                  ))}
                </div>
              ) : activeArtifact ? (
                <div className="flex flex-col items-center gap-3 max-w-full">
                  <div className="rounded-xl overflow-hidden border border-border checker-bg p-2 bg-card">
                    <img
                      src={assetUrl(activeArtifact.extras?.pixel?.preview_path || activeArtifact.image_path)}
                      alt={activeArtifact.id}
                      data-testid="stage-preview-img"
                      className={`max-h-[540px] max-w-full object-contain rounded-md ${activeArtifact.mode === 'pixel' ? 'pixelated' : ''}`}
                    />
                  </div>
                  <div className="text-xs text-muted-foreground flex flex-wrap items-center gap-2">
                    <Badge variant="outline">
                      {activeArtifact.mode} / {activeArtifact.pipeline}
                    </Badge>
                    <Badge variant="outline">
                      {activeArtifact.width}×{activeArtifact.height}
                    </Badge>
                    {activeArtifact.extras?.pixel && (
                      <Badge variant="secondary">{activeArtifact.extras.pixel.color_count} colors · Hard Binary Alpha</Badge>
                    )}
                    {activeArtifact.extras?.color_matched && <Badge variant="secondary">MKL ColorMatched</Badge>}
                  </div>
                </div>
              ) : (
                <div className="text-center max-w-md flex flex-col items-center gap-3">
                  <Sparkles className="w-9 h-9 text-muted-foreground" />
                  <h2 className="text-base font-semibold">Krea 2 + MOSS-Image + Z-Image</h2>
                  <p className="text-xs text-muted-foreground leading-relaxed">{t('noProjectHint', lang)}</p>
                </div>
              )}
            </div>

            {activeArtifact && (
              <div className="shrink-0 border-t border-border bg-card px-4 py-2.5 flex items-center justify-between gap-2 flex-wrap">
                <span className="text-xs font-medium text-muted-foreground flex items-center gap-1">
                  <ArrowRight className="w-3.5 h-3.5" /> {t('chainTitle', lang)}:
                </span>
                <div className="flex items-center gap-1.5 flex-wrap">
                  {(['style', 'sheet', 'edit', 'pose', 'pixel', 'upscale'] as StudioTab[]).map(target => (
                    <Button
                      key={target}
                      type="button"
                      size="xs"
                      variant="outline"
                      disabled={busy}
                      onClick={() => handleChain(target)}
                      data-testid={`chain-to-${target}`}
                    >
                      → {TAB_LABELS[target][lang]}
                    </Button>
                  ))}
                </div>
              </div>
            )}
          </section>

          {/* Right Lineage & History Strip */}
          <aside className="w-60 shrink-0 border-l border-border bg-card p-3 flex flex-col gap-2.5 overflow-y-auto">
            <div className="text-xs font-semibold text-muted-foreground">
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
                  className={`text-left rounded-lg p-2 border transition flex flex-col gap-1.5 ${
                    selected ? 'bg-muted border-primary' : 'bg-card border-border hover:bg-muted/50'
                  }`}
                >
                  <img
                    src={assetUrl(art.extras?.pixel?.preview_path || art.image_path)}
                    alt={art.id}
                    className={`w-full h-28 object-cover rounded-md checker-bg ${art.mode === 'pixel' ? 'pixelated' : ''}`}
                  />
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold">{art.mode}</span>
                    <span className="text-muted-foreground">
                      {art.width}×{art.height}
                    </span>
                  </div>
                  <div className="text-[11px] text-muted-foreground truncate">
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
