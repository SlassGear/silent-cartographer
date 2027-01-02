import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Download,
  ExternalLink,
  FlaskConical,
  FolderOpen,
  Globe,
  Grid2x2,
  HardDrive,
  KeyRound,
  Layers,
  Link2,
  Package,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  SplitSquareHorizontal,
  Star,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { NativeSelect } from '@/components/ui/native-select';
import { CompareSlider } from './CompareSlider';
import { ModelsPage } from './environment';
import { t as translate, type Lang } from './i18n';
import { StrengthStripView } from './StrengthStripView';
import {
  assetUrl,
  type CivitaiTokenStatus,
  type LoraHubSubtab,
  type LoraRecord,
  type LoraRegistryPayload,
  type QuickTestResult,
  type RegistryLoraItem,
  type ResolvedLoraUrl,
  type StreamProgress,
  type StrengthSweepResult,
  type StudioState,
} from './types';

const DEFAULT_REGISTRY_URL = 'https://slassgear.com/silent-cartographer/loras-registry.json';

const EXAMPLE_URLS = [
  {
    label_zh: 'Civitai 模型页',
    label_en: 'Civitai Model',
    url: 'https://civitai.com/models/123456',
  },
  {
    label_zh: 'HuggingFace 仓库 (Krea 2)',
    label_en: 'HF Repo (Krea 2)',
    url: 'https://huggingface.co/krea/krea-2-pixel-art-lora',
  },
  {
    label_zh: 'HuggingFace 文件 (Z-Image)',
    label_en: 'HF File (Z-Image)',
    url: 'https://huggingface.co/suayptalha/Z-Image-Turbo-Pixel-Art-LoRA/blob/main/pytorch_lora_weights.safetensors',
  },
  {
    label_zh: '魔搭仓库 (MOSS-Image)',
    label_en: 'ModelScope Repo',
    url: 'https://modelscope.cn/models/OpenMOSS-Team/MOSS-Image-DMD-LoRA',
  },
  {
    label_zh: '直连 .safetensors',
    label_en: 'Direct .safetensors',
    url: 'https://slassgear.com/silent-cartographer/loras/example_style.safetensors',
  },
];

interface LoraHubProps {
  state: StudioState | null;
  lang: Lang;
  busy: boolean;
  subtab: LoraHubSubtab;
  onSubtabChange: (subtab: LoraHubSubtab) => void;
  onRefreshState: (projectId?: string) => Promise<void>;
  onUseLora: (lora: LoraRecord) => void;
  onImportLocalLora: () => Promise<void>;
}

const CATEGORIES: Record<string, { 'zh-CN': string; en: string }> = {
  style: { 'zh-CN': '画风', en: 'Style' },
  pixel: { 'zh-CN': '像素', en: 'Pixel art' },
  realistic: { 'zh-CN': '写实', en: 'Realistic' },
  photo: { 'zh-CN': '写实照片', en: 'Photorealism' },
  anime: { 'zh-CN': '动漫', en: 'Anime' },
  pixiv: { 'zh-CN': '二次元插画', en: 'Anime & Illustration' },
  character: { 'zh-CN': '角色', en: 'Character' },
  sensual: { 'zh-CN': '性感', en: 'Sensual' },
  distinctive: { 'zh-CN': '特色画风', en: 'Distinctive' },
  speed: { 'zh-CN': '加速', en: 'Speed' },
};

const FAMILY_LABELS: Record<string, string> = {
  anima: 'Anima',
  krea2: 'Krea 2',
  zimage: 'Z-Image',
  moss: 'MOSS-Image',
};

const ROLE_SLOT_LABELS: Record<string, { 'zh-CN': string; en: string }> = {
  style: { 'zh-CN': '主画风', en: 'Look' },
  format: { 'zh-CN': '格式', en: 'Format' },
  modifier: { 'zh-CN': '微调', en: 'Modifier' },
  accelerator: { 'zh-CN': '加速', en: 'Speed' },
};

const errorText = (error: any) =>
  String(error?.message || error).replace(/^Error invoking remote method '[^']+': (Error: )?/, '');

function progressPct(step: StreamProgress): number {
  if (typeof step.percent === 'number' && Number.isFinite(step.percent)) {
    return Math.max(0, Math.min(100, Math.round(step.percent)));
  }
  if (step.bytes_total && step.bytes_total > 0 && typeof step.bytes_done === 'number') {
    return Math.max(0, Math.min(100, Math.round((step.bytes_done / step.bytes_total) * 100)));
  }
  if (step.max_steps && step.max_steps > 0 && typeof step.step === 'number') {
    return Math.max(0, Math.min(100, Math.round((step.step / step.max_steps) * 100)));
  }
  return 0;
}

function hasWatermarkRisk(val: boolean | string | undefined): boolean {
  if (!val) return false;
  if (typeof val === 'string') {
    const low = val.trim().toLowerCase();
    return low !== '' && low !== 'false' && low !== 'none' && low !== '0';
  }
  return true;
}

export const LoraHub: React.FC<LoraHubProps> = ({
  state,
  lang,
  busy,
  subtab,
  onSubtabChange: setSubtab,
  onRefreshState,
  onUseLora,
  onImportLocalLora,
}) => {
  const zh = lang === 'zh-CN';
  const [localError, setLocalError] = useState('');
  const [localStatus, setLocalStatus] = useState('');
  const nextStreamCallId = useRef(5000);

  const compareT = (key: string, values?: Record<string, string | number>) =>
    translate(key, lang, values);

  // Tab 1: My Library state
  const [libSearch, setLibSearch] = useState('');
  const [libFamily, setLibFamily] = useState('all');
  const [libFavoritesOnly, setLibFavoritesOnly] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<{
    display_name: string;
    family: string;
    base_variant: string;
    trigger_word: string;
    recommended_strength: number;
    nsfw: boolean;
  } | null>(null);
  const [testPrompt, setTestPrompt] = useState('');
  const [testingId, setTestingId] = useState<string | null>(null);
  const [quickTest, setQuickTest] = useState<QuickTestResult | null>(null);
  const [quickTestSliderMode, setQuickTestSliderMode] = useState(false);

  // 4-Tile Strength Strip state
  const [sweepingId, setSweepingId] = useState<string | null>(null);
  const [sweepProgress, setSweepProgress] = useState<{ callId: number; percent: number; label: string } | null>(null);
  const [strengthStrip, setStrengthStrip] = useState<StrengthSweepResult | null>(null);

  // Training Kit Export (ai-toolkit) state
  const [trainingOpen, setTrainingOpen] = useState(false);
  const [kitName, setKitName] = useState('my_custom_style');
  const [kitFamily, setKitFamily] = useState('anima');
  const [kitTrigger, setKitTrigger] = useState('custom_style');
  const [kitResolution, setKitResolution] = useState(768);
  const [kitSteps, setKitSteps] = useState(1500);
  const [kitImages, setKitImages] = useState<string[]>([]);
  const [kitOutputDir, setKitOutputDir] = useState('');
  const [kitExporting, setKitExporting] = useState(false);
  const [kitResult, setKitResult] = useState<{
    config_yaml: string;
    dataset_dir: string;
    image_count: number;
    warnings?: string[];
  } | null>(null);

  // Tab 2: Online Store (slassgear.com) state
  const [registryUrl, setRegistryUrl] = useState(DEFAULT_REGISTRY_URL);
  const [registry, setRegistry] = useState<LoraRegistryPayload | null>(null);
  const [storeLoading, setStoreLoading] = useState(false);
  const [storeSearch, setStoreSearch] = useState('');
  const [storeFamily, setStoreFamily] = useState('all');
  const [storeCategory, setStoreCategory] = useState('all');
  const [storeCommercialOnly, setStoreCommercialOnly] = useState(false);
  const [storeShowNsfw, setStoreShowNsfw] = useState(false);
  const [installingId, setInstallingId] = useState<string | null>(null);
  const [storeInstallProgress, setStoreInstallProgress] = useState<{
    id: string;
    callId: number;
    percent: number;
    label: string;
  } | null>(null);

  // Civitai Token secure drawer state
  const [civitaiOpen, setCivitaiOpen] = useState(false);
  const [civitaiTokenInput, setCivitaiTokenInput] = useState('');
  const [civitaiSaving, setCivitaiSaving] = useState(false);
  const [civitaiStatus, setCivitaiStatus] = useState<CivitaiTokenStatus | null>(
    state?.civitai_token ?? null
  );

  // Tab 3: URL Installer state
  const [urlInput, setUrlInput] = useState('');
  const [resolving, setResolving] = useState(false);
  const [resolved, setResolved] = useState<ResolvedLoraUrl | null>(null);
  const [urlSelectedFile, setUrlSelectedFile] = useState('');
  const [urlDisplayName, setUrlDisplayName] = useState('');
  const [urlFamily, setUrlFamily] = useState('krea2');
  const [urlVariant, setUrlVariant] = useState('default');
  const [urlCategory, setUrlCategory] = useState('style');
  const [urlTrigger, setUrlTrigger] = useState('');
  const [urlStrength, setUrlStrength] = useState(0.9);
  const [urlNsfw, setUrlNsfw] = useState(false);
  const [urlFavorite, setUrlFavorite] = useState(true);
  const [installingUrl, setInstallingUrl] = useState(false);
  const [urlInstallProgress, setUrlInstallProgress] = useState<{
    callId: number;
    percent: number;
    label: string;
  } | null>(null);
  const [installedResult, setInstalledResult] = useState<{
    lora: LoraRecord;
    used_source?: string;
    source?: string;
    audit?: Record<string, any>;
  } | null>(null);

  const itemLabel = (item: RegistryLoraItem) =>
    (zh ? item.name_zh || item.name || item.name_en : item.name_en || item.name || item.name_zh) ||
    item.filename;

  const loadCivitaiStatus = async () => {
    try {
      const res = await window.studio.call<CivitaiTokenStatus>('loras.civitaiTokenStatus', {});
      setCivitaiStatus(res);
    } catch {
      // Ignore if backend stub does not expose token status yet
    }
  };

  useEffect(() => {
    if (state?.civitai_token) {
      setCivitaiStatus(state.civitai_token);
    }
  }, [state?.civitai_token]);

  useEffect(() => {
    if ((subtab === 'store' || subtab === 'url') && !civitaiStatus) {
      void loadCivitaiStatus();
    }
  }, [subtab]);

  const loadRegistry = async (refresh = false, customUrl?: string) => {
    setStoreLoading(true);
    setLocalError('');
    try {
      const explicitUrl =
        customUrl !== undefined
          ? customUrl.trim()
          : registryUrl !== DEFAULT_REGISTRY_URL
            ? registryUrl.trim()
            : '';
      const res = await window.studio.call<LoraRegistryPayload>('loras.registry', {
        ...(explicitUrl ? { registry_url: explicitUrl } : {}),
        refresh,
      });
      setRegistry(res);
      if (res.registry_url && customUrl === undefined) {
        setRegistryUrl(res.registry_url);
      }
    } catch (e: any) {
      setLocalError(errorText(e));
    } finally {
      setStoreLoading(false);
    }
  };

  useEffect(() => {
    if (subtab === 'store' && !registry && !storeLoading) {
      void loadRegistry(false);
    }
  }, [subtab]);

  const installedLoras = state?.loras ?? [];

  const registryByFile = useMemo(() => {
    const map = new Map<string, RegistryLoraItem>();
    (registry?.loras ?? []).forEach(item => map.set(item.filename, item));
    return map;
  }, [registry]);

  const filteredLibrary = useMemo(() => {
    const q = libSearch.trim().toLowerCase();
    return installedLoras.filter(l => {
      if (libFavoritesOnly && !l.favorite) return false;
      if (libFamily !== 'all' && l.family !== libFamily) return false;
      if (!q) return true;
      return (
        (l.display_name || '').toLowerCase().includes(q) ||
        l.filename.toLowerCase().includes(q) ||
        (l.trigger_word || '').toLowerCase().includes(q) ||
        (l.category || '').toLowerCase().includes(q) ||
        (l.repo || '').toLowerCase().includes(q)
      );
    });
  }, [installedLoras, libSearch, libFamily, libFavoritesOnly]);

  const filteredStore = useMemo(() => {
    const q = storeSearch.trim().toLowerCase();
    return (registry?.loras ?? []).filter(item => {
      if (!storeShowNsfw && item.nsfw) return false;
      if (storeCommercialOnly && !item.commercial_ok) return false;
      if (storeFamily !== 'all' && item.family !== storeFamily) return false;
      if (storeCategory !== 'all' && item.category !== storeCategory) return false;
      if (!q) return true;
      return (
        (item.name || '').toLowerCase().includes(q) ||
        (item.name_zh || '').toLowerCase().includes(q) ||
        (item.name_en || '').toLowerCase().includes(q) ||
        (item.filename || '').toLowerCase().includes(q) ||
        (item.repo || '').toLowerCase().includes(q) ||
        (item.category || '').toLowerCase().includes(q) ||
        (item.trigger_word || '').toLowerCase().includes(q) ||
        (item.summary_zh || '').toLowerCase().includes(q) ||
        (item.summary_en || '').toLowerCase().includes(q)
      );
    });
  }, [registry, storeSearch, storeFamily, storeCategory, storeCommercialOnly, storeShowNsfw]);

  const handleSaveCivitaiToken = async (clear = false) => {
    const nextToken = clear ? '' : civitaiTokenInput.trim();
    if (!clear && !nextToken) return;
    setCivitaiSaving(true);
    setLocalError('');
    try {
      const res = await window.studio.call<CivitaiTokenStatus>('loras.setCivitaiToken', {
        token: nextToken,
      });
      setCivitaiStatus(res);
      setCivitaiTokenInput('');
      setLocalStatus(
        clear
          ? zh
            ? '已清除本地 Civitai 令牌'
            : 'Cleared saved Civitai token'
          : zh
            ? `已安全保存 Civitai 令牌（${res.masked}）`
            : `Saved Civitai token safely (${res.masked})`
      );
    } catch (e: any) {
      setLocalError(errorText(e));
    } finally {
      setCivitaiSaving(false);
    }
  };

  const handleToggleFavorite = async (lora: LoraRecord) => {
    setLocalError('');
    try {
      await window.studio.call('loras.updateMeta', {
        lora_id: lora.id,
        favorite: !lora.favorite,
      });
      await onRefreshState(state?.active_project?.id);
    } catch (e: any) {
      setLocalError(errorText(e));
    }
  };

  const handleStartEdit = (lora: LoraRecord) => {
    setEditingId(lora.id);
    setEditDraft({
      display_name: lora.display_name || lora.filename.replace(/\.safetensors$/i, ''),
      family: lora.family || 'krea2',
      base_variant: lora.base_variant || 'default',
      trigger_word: lora.trigger_word || '',
      recommended_strength: lora.recommended_strength ?? 0.85,
      nsfw: Boolean(lora.nsfw),
    });
  };

  const handleSaveEdit = async (loraId: string) => {
    if (!editDraft) return;
    setLocalError('');
    try {
      await window.studio.call('loras.updateMeta', {
        lora_id: loraId,
        ...editDraft,
      });
      setEditingId(null);
      setEditDraft(null);
      await onRefreshState(state?.active_project?.id);
      setLocalStatus(zh ? '已更新 LoRA 参数与元数据' : 'Updated LoRA metadata');
    } catch (e: any) {
      setLocalError(errorText(e));
    }
  };

  const handleUninstall = async (lora: LoraRecord) => {
    setLocalError('');
    try {
      await window.studio.call('loras.uninstall', { lora_id: lora.id, delete_file: false });
      await onRefreshState(state?.active_project?.id);
      if (registry) await loadRegistry(false);
      setLocalStatus(
        zh
          ? `已从工作库移除 ${lora.display_name || lora.filename}（磁盘缓存文件保留，不重复下载）`
          : `Removed ${lora.display_name || lora.filename} from library (cached file kept)`
      );
    } catch (e: any) {
      setLocalError(errorText(e));
    }
  };

  const handleQuickTest = async (lora: LoraRecord) => {
    setTestingId(lora.id);
    setLocalError('');
    try {
      const res = await window.studio.call<QuickTestResult>('loras.quickTest', {
        lora_id: lora.id,
        project_id: state?.active_project?.id,
        ...(testPrompt.trim() ? { prompt: testPrompt.trim() } : {}),
      });
      setQuickTest(res);
      await onRefreshState(state?.active_project?.id);
      setLocalStatus(
        zh
          ? `A/B 快测完成：${lora.display_name || lora.filename} · 画面差异 ${res.delta_pct}%`
          : `Quick A/B complete: ${lora.display_name || lora.filename} · difference ${res.delta_pct}%`
      );
    } catch (e: any) {
      setLocalError(errorText(e));
    } finally {
      setTestingId(null);
    }
  };

  const handleStrengthSweep = async (lora: LoraRecord) => {
    setSweepingId(lora.id);
    setLocalError('');
    const callId = ++nextStreamCallId.current;
    const params = {
      lora_id: lora.id,
      ...(testPrompt.trim() ? { prompt: testPrompt.trim() } : {}),
    };
    try {
      let res: StrengthSweepResult;
      if (window.studio.stream) {
        setSweepProgress({
          callId,
          percent: 0,
          label: zh ? '正在准备四连强度对比…' : 'Preparing 4-tile strength sweep…',
        });
        res = await window.studio.stream<StrengthSweepResult>(
          callId,
          'loras.strengthSweep',
          params,
          step => {
            setSweepProgress({
              callId,
              percent: progressPct(step),
              label:
                step.stage_label ||
                (zh ? '正在渲染对比画格…' : 'Rendering comparison tiles…'),
            });
          }
        );
      } else {
        res = await window.studio.call<StrengthSweepResult>('loras.strengthSweep', params);
      }
      setStrengthStrip(res);
      setLocalStatus(
        zh
          ? `四连强度条完成：${lora.display_name || lora.filename}，点击画格可直接设为推荐强度`
          : `Strength strip ready for ${lora.display_name || lora.filename}. Click a tile to lock strength.`
      );
    } catch (e: any) {
      setLocalError(errorText(e));
    } finally {
      setSweepingId(null);
      setSweepProgress(null);
    }
  };

  const handlePickStripStrength = async (strength: number) => {
    if (!strengthStrip) return;
    setLocalError('');
    try {
      await window.studio.call('loras.updateMeta', {
        lora_id: strengthStrip.lora.id,
        recommended_strength: strength,
      });
      setStrengthStrip(prev =>
        prev
          ? {
              ...prev,
              lora: { ...prev.lora, recommended_strength: strength },
            }
          : null
      );
      await onRefreshState(state?.active_project?.id);
      setLocalStatus(
        zh
          ? `已将 ${strengthStrip.lora.display_name || strengthStrip.lora.filename} 的推荐强度锁定为 ${strength.toFixed(2)}`
          : `Locked ${strengthStrip.lora.display_name || strengthStrip.lora.filename} strength to ${strength.toFixed(2)}`
      );
    } catch (e: any) {
      setLocalError(errorText(e));
    }
  };

  const handleInstallFromStore = async (item: RegistryLoraItem) => {
    setInstallingId(item.id);
    setLocalError('');
    const callId = ++nextStreamCallId.current;
    const params = {
      registry_id: item.id,
      registry_url: registryUrl.trim() || DEFAULT_REGISTRY_URL,
    };
    try {
      let res: {
        lora: LoraRecord;
        used_source?: string;
        source?: string;
        registry?: LoraRegistryPayload;
      };
      if (window.studio.stream) {
        setStoreInstallProgress({
          id: item.id,
          callId,
          percent: 0,
          label: zh ? '开始下载…' : 'Starting download…',
        });
        res = await window.studio.stream(
          callId,
          'loras.installFromRegistry',
          params,
          step => {
            setStoreInstallProgress({
              id: item.id,
              callId,
              percent: progressPct(step),
              label:
                step.stage_label ||
                (zh ? '正在下载并校验…' : 'Downloading & verifying…'),
            });
          }
        );
      } else {
        res = await window.studio.call('loras.installFromRegistry', params);
      }
      if (res.registry) setRegistry(res.registry);
      await onRefreshState(state?.active_project?.id);
      const rawSrc = (res.used_source || res.source || '').trim();
      const src = !rawSrc || rawSrc.toLowerCase() === 'mirror' ? (zh ? '国内镜像' : 'Mirror') : rawSrc;
      setLocalStatus(
        zh
          ? `已安装 ${itemLabel(item)}（下载源：${src}）`
          : `Installed ${itemLabel(item)} (via ${src})`
      );
    } catch (e: any) {
      setLocalError(errorText(e));
    } finally {
      setInstallingId(null);
      setStoreInstallProgress(null);
    }
  };

  const handleResolveUrl = async (overrideUrl?: string) => {
    const target = (overrideUrl ?? urlInput).trim();
    if (!target) return;
    setResolving(true);
    setLocalError('');
    setInstalledResult(null);
    try {
      const res = await window.studio.call<ResolvedLoraUrl>('loras.resolveUrl', { url: target });
      setResolved(res);
      setUrlSelectedFile(res.selected_file);
      setUrlDisplayName(res.display_name);
      setUrlFamily(res.family || 'krea2');
      setUrlVariant(res.base_variant || 'default');
      setUrlCategory(res.category || 'style');
      setUrlTrigger(res.trigger_word || '');
      setUrlStrength(res.recommended_strength ?? 0.9);
      setUrlNsfw(Boolean(res.nsfw));
      const famName = FAMILY_LABELS[res.family] || res.family;
      setLocalStatus(
        zh
          ? `解析成功（${res.files.length} 个 safetensors 文件，自动识别为 ${famName}${res.base_variant === 'turbo' ? ' 极速版' : ''}）`
          : `Resolved (${res.files.length} safetensors file(s), detected ${famName})`
      );
    } catch (e: any) {
      setResolved(null);
      setLocalError(errorText(e));
    } finally {
      setResolving(false);
    }
  };

  const handleInstallFromUrl = async () => {
    if (!resolved) return;
    setInstallingUrl(true);
    setLocalError('');
    const callId = ++nextStreamCallId.current;
    // Installing it again must not replace the user's settings with what the source says, so only changed fields are sent.
    const changed = <T,>(value: T, found: T) => (value === found ? undefined : value);
    const params = {
      url: resolved.original_url,
      file: urlSelectedFile || resolved.selected_file,
      display_name: changed(urlDisplayName.trim() || resolved.display_name, resolved.display_name),
      family: changed(urlFamily, resolved.family),
      base_variant: changed(urlVariant, resolved.base_variant),
      category: changed(urlCategory, resolved.category),
      trigger_word: changed(urlTrigger.trim(), resolved.trigger_word),
      recommended_strength: changed(Number(urlStrength) || 0.9, resolved.recommended_strength),
      nsfw: changed(urlNsfw, Boolean(resolved.nsfw)),
      favorite: urlFavorite,
    };
    try {
      let res: {
        lora: LoraRecord;
        used_source?: string;
        source?: string;
        audit?: Record<string, any>;
      };
      if (window.studio.stream) {
        setUrlInstallProgress({
          callId,
          percent: 0,
          label: zh ? '开始下载…' : 'Starting download…',
        });
        res = await window.studio.stream(callId, 'loras.installFromUrl', params, step => {
          setUrlInstallProgress({
            callId,
            percent: progressPct(step),
            label:
              step.stage_label ||
              (zh ? '正在下载并校验…' : 'Downloading & auditing…'),
          });
        });
      } else {
        res = await window.studio.call('loras.installFromUrl', params);
      }
      setInstalledResult(res);
      await onRefreshState(state?.active_project?.id);
      setLocalStatus(
        zh
          ? `URL LoRA 安装并兼容性检测完成：${res.lora.display_name || res.lora.filename}`
          : `Installed & audited LoRA: ${res.lora.display_name || res.lora.filename}`
      );
    } catch (e: any) {
      setLocalError(errorText(e));
    } finally {
      setInstallingUrl(false);
      setUrlInstallProgress(null);
    }
  };

  const handleAddKitImage = async () => {
    const picked = await window.studio.choose('image');
    if (picked && !kitImages.includes(picked)) {
      setKitImages(prev => [...prev, picked]);
    }
  };

  const handlePickKitOutputDir = async () => {
    const dir = await window.studio.choose('directory');
    if (dir) setKitOutputDir(dir);
  };

  const handleExportTrainingKit = async () => {
    if (!kitName.trim() || !kitOutputDir.trim()) {
      setLocalError(
        zh ? '请填写训练套件名称并选择导出目录' : 'Please enter a kit name and choose an output directory'
      );
      return;
    }
    setKitExporting(true);
    setLocalError('');
    try {
      const res = await window.studio.call<{
        config_yaml: string;
        dataset_dir: string;
        image_count: number;
        warnings?: string[];
      }>('loras.exportTrainingKit', {
        name: kitName.trim(),
        target_family: kitFamily,
        trigger_word: kitTrigger.trim() || 'custom_style',
        dataset_images: kitImages,
        output_dir: kitOutputDir.trim(),
        resolution: Number(kitResolution) || 768,
        steps: Number(kitSteps) || 1500,
      });
      setKitResult(res);
      setLocalStatus(
        zh
          ? `训练套件导出成功：共整理 ${res.image_count} 张素材与配置清单`
          : `Training kit exported (${res.image_count} image(s) + YAML config)`
      );
    } catch (e: any) {
      setLocalError(errorText(e));
    } finally {
      setKitExporting(false);
    }
  };

  const renderCompatBadge = (lora: LoraRecord) => {
    const st = lora.compat_status || 'ok';
    if (st === 'warning') {
      return (
        <Badge variant="destructive" className="gap-1 text-[10px]" title={lora.compat_note || ''}>
          <AlertTriangle className="w-3 h-3" /> {zh ? '键格式警告' : 'Key Warning'}
        </Badge>
      );
    }
    if (st === 'unknown') {
      return (
        <Badge variant="outline" className="gap-1 text-[10px]" title={lora.compat_note || ''}>
          ? {zh ? '待验证' : 'Unverified'}
        </Badge>
      );
    }
    return (
      <Badge variant="secondary" className="gap-1 text-[10px]" title={lora.compat_note || ''}>
        <ShieldCheck className="w-3 h-3" /> {zh ? 'ComfyUI 兼容' : 'ComfyUI OK'}
      </Badge>
    );
  };

  const renderMetadataBadges = (meta: {
    role_slot?: string;
    pixel_grid_strict?: boolean;
    watermark_risk?: boolean | string;
  }) => {
    const roleInfo = meta.role_slot ? ROLE_SLOT_LABELS[meta.role_slot] : undefined;
    const wmRisk = hasWatermarkRisk(meta.watermark_risk);

    return (
      <>
        {roleInfo && (
          <Badge variant="outline" className="text-[10px]">
            {roleInfo[lang]}
          </Badge>
        )}
        {meta.pixel_grid_strict && (
          <Badge
            variant="outline"
            className="text-[10px] gap-1 border-fuchsia-500/40 bg-fuchsia-500/10 text-fuchsia-700 dark:text-fuchsia-300"
          >
            <Grid2x2 className="w-2.5 h-2.5" />
            {zh ? '真像素网格' : 'True Pixel'}
          </Badge>
        )}
        {wmRisk && (
          <Badge
            variant="outline"
            className="text-[10px] gap-1 border-amber-500/50 bg-amber-500/15 text-amber-700 dark:text-amber-300"
            title={typeof meta.watermark_risk === 'string' ? meta.watermark_risk : undefined}
          >
            <AlertTriangle className="w-2.5 h-2.5" />
            {zh ? '角落签名风险' : 'Watermark risk'}
          </Badge>
        )}
      </>
    );
  };

  const sourceStateBadge = () => {
    const s = registry?.source_state;
    if (s === 'live') {
      return <Badge variant="default">{zh ? '实时在线目录' : 'Live Feed'}</Badge>;
    }
    if (s === 'cached' || s === 'cached_offline') {
      return <Badge variant="secondary">{zh ? '本地缓存目录' : 'Cached Feed'}</Badge>;
    }
    if (s === 'local_seed_preview') {
      return (
        <Badge variant="outline" title={registry?.error || ''}>
          {zh ? '离线预览目录（尚未连接远程）' : 'Offline Seed Preview'}
        </Badge>
      );
    }
    return <Badge variant="destructive">{zh ? '目录离线' : 'Unavailable'}</Badge>;
  };

  const renderCivitaiDrawer = () => (
    <Card size="sm" className="bg-muted/20">
      <CardContent className="py-2.5 flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => setCivitaiOpen(v => !v)}
            data-testid="civitai-token-toggle"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-foreground hover:text-primary transition"
          >
            {civitaiOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
            <KeyRound className="w-3.5 h-3.5" />
            <span>{zh ? 'Civitai 访问令牌（可选，仅存本机）' : 'Civitai API Token (optional, local only)'}</span>
          </button>

          <Badge variant={civitaiStatus?.configured ? 'secondary' : 'outline'} className="text-[10px] font-mono">
            {civitaiStatus?.configured
              ? zh
                ? `已配置：${civitaiStatus.masked}`
                : `Configured: ${civitaiStatus.masked}`
              : zh
                ? '未配置'
                : 'Not set'}
          </Badge>
        </div>

        {civitaiOpen && (
          <div className="flex flex-col gap-2 pt-1.5 border-t border-border">
            <p className="text-[11px] text-muted-foreground">
              {zh
                ? '部分 Civitai 模型下载需要个人令牌。保存后仅用于本机下载鉴权，界面只显示脱敏掩码，绝不明文回显。'
                : 'Some Civitai downloads require a personal API token. Stored locally only and never echoed in plaintext.'}
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <Input
                type="password"
                autoComplete="off"
                value={civitaiTokenInput}
                onChange={e => setCivitaiTokenInput(e.target.value)}
                placeholder={zh ? '粘贴 Civitai 令牌…' : 'Paste Civitai API token…'}
                className="h-8 text-xs font-mono flex-1 min-w-[220px] bg-background"
                data-testid="civitai-token-input"
              />
              <Button
                type="button"
                size="xs"
                disabled={civitaiSaving || !civitaiTokenInput.trim()}
                onClick={() => handleSaveCivitaiToken(false)}
                data-testid="civitai-token-save"
              >
                {civitaiSaving ? (zh ? '保存中…' : 'Saving…') : zh ? '保存令牌' : 'Save Token'}
              </Button>
              {civitaiStatus?.configured && (
                <Button
                  type="button"
                  size="xs"
                  variant="ghost"
                  disabled={civitaiSaving}
                  onClick={() => handleSaveCivitaiToken(true)}
                >
                  {zh ? '清除' : 'Clear'}
                </Button>
              )}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );

  return (
    <main
      className="flex-1 min-w-0 overflow-y-auto p-6 max-w-6xl mx-auto w-full flex flex-col gap-5"
      data-testid="lora-model-lab"
    >
      {/* Top 4-Subtab Hub Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div className="flex items-center gap-1.5 flex-wrap">
          <Button
            type="button"
            size="sm"
            variant={subtab === 'library' ? 'default' : 'outline'}
            onClick={() => setSubtab('library')}
            data-testid="lora-subtab-library"
          >
            <Layers className="w-3.5 h-3.5" />
            {zh ? `已安装 LoRA (${installedLoras.length})` : `My Library (${installedLoras.length})`}
          </Button>
          <Button
            type="button"
            size="sm"
            variant={subtab === 'store' ? 'default' : 'outline'}
            onClick={() => setSubtab('store')}
            data-testid="lora-subtab-store"
          >
            <Globe className="w-3.5 h-3.5" />
            {zh
              ? `精选商店${registry ? ` (${registry.count})` : ''}`
              : `slassgear.com Store${registry ? ` (${registry.count})` : ''}`}
          </Button>
          <Button
            type="button"
            size="sm"
            variant={subtab === 'url' ? 'default' : 'outline'}
            onClick={() => setSubtab('url')}
            data-testid="lora-subtab-url"
          >
            <Link2 className="w-3.5 h-3.5" />
            {zh ? '链接直接安装' : 'Install by URL'}
          </Button>
          <Button
            type="button"
            size="sm"
            variant={subtab === 'models' ? 'default' : 'outline'}
            onClick={() => setSubtab('models')}
            data-testid="lora-subtab-models"
          >
            <HardDrive className="w-3.5 h-3.5" />
            {zh ? '基模与共享仓' : 'Base Models'}
          </Button>
        </div>

        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <Badge variant="outline" className="gap-1">
            <ShieldCheck className="w-3 h-3" />
            {zh ? '默认零预装 · 仅信任 .safetensors' : 'Opt-In Only · .safetensors Verified'}
          </Badge>
        </div>
      </div>

      {(localError || localStatus) && (
        <Alert variant={localError ? 'destructive' : 'default'} className="py-2">
          <AlertDescription className="text-xs flex items-center justify-between gap-2">
            <span>{localError || localStatus}</span>
            <button
              type="button"
              onClick={() => {
                setLocalError('');
                setLocalStatus('');
              }}
              className="text-muted-foreground hover:text-foreground"
              aria-label={zh ? '关闭' : 'Close'}
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </AlertDescription>
        </Alert>
      )}

      {/* ==================== SUBTAB 1: MY LIBRARY ==================== */}
      {subtab === 'library' && (
        <div className="flex flex-col gap-4" data-testid="lora-library-panel">
          {/* Active Strength Sweep streaming progress banner */}
          {sweepProgress && (
            <Card size="sm" data-testid="strength-sweep-progress">
              <CardContent className="py-2.5 flex flex-col gap-1.5">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-medium truncate">
                    {sweepProgress.label} ({sweepProgress.percent}%)
                  </span>
                  <Button
                    type="button"
                    size="xs"
                    variant="outline"
                    onClick={() => window.studio.streamCancel?.(sweepProgress.callId)}
                  >
                    {zh ? '取消' : 'Cancel'}
                  </Button>
                </div>
                <div className="h-1.5 w-full rounded-full bg-muted overflow-hidden">
                  <div
                    className="h-full bg-primary transition-all"
                    style={{ width: `${Math.max(4, sweepProgress.percent)}%` }}
                  />
                </div>
              </CardContent>
            </Card>
          )}

          {/* Inline 4-Tile Strength Strip Result */}
          {strengthStrip && (
            <StrengthStripView
              lang={lang}
              result={strengthStrip}
              activeStrength={strengthStrip.lora.recommended_strength}
              onPickStrength={handlePickStripStrength}
              onClose={() => setStrengthStrip(null)}
            />
          )}

          {/* Quick A/B Test Result Card (Side-by-Side + CompareSlider toggle) */}
          {quickTest && (
            <Card size="sm" data-testid="quick-test-result-card">
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2 flex-wrap">
                    <FlaskConical className="w-4 h-4" />
                    <CardTitle className="text-sm">
                      {zh ? 'A/B 快测结果' : 'Quick A/B Result'}:{' '}
                      {quickTest.lora.display_name || quickTest.lora.filename}
                    </CardTitle>
                    <Badge variant={quickTest.effective_shift ? 'default' : 'destructive'}>
                      {zh ? '画面差异' : 'Difference'} {quickTest.delta_pct}%
                      {!quickTest.effective_shift &&
                        (zh ? '，几乎没有效果' : ', hardly any effect')}
                    </Badge>
                    <Badge variant="outline">
                      {zh ? '种子' : 'Seed'} {quickTest.seed}
                    </Badge>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <Button
                      type="button"
                      size="xs"
                      variant={quickTestSliderMode ? 'secondary' : 'outline'}
                      onClick={() => setQuickTestSliderMode(v => !v)}
                      data-testid="quick-test-compare-toggle"
                    >
                      <SplitSquareHorizontal className="w-3 h-3" />
                      {quickTestSliderMode
                        ? zh
                          ? '切换并排视图'
                          : 'Side by Side'
                        : zh
                          ? '滑块前后对比'
                          : 'Compare Slider'}
                    </Button>
                    <Button type="button" size="xs" onClick={() => onUseLora(quickTest.lora)}>
                      <Plus className="w-3 h-3" /> {zh ? '加载到工作台' : 'Load to Workbench'}
                    </Button>
                    <Button
                      type="button"
                      size="icon-xs"
                      variant="ghost"
                      onClick={() => setQuickTest(null)}
                      aria-label={zh ? '关闭' : 'Close'}
                    >
                      <X className="w-3.5 h-3.5" />
                    </Button>
                  </div>
                </div>
              </CardHeader>
              <CardContent>
                {quickTestSliderMode ? (
                  <div
                    className="h-80 w-full flex items-center justify-center"
                    style={{ containerType: 'size' }}
                  >
                    <CompareSlider
                      t={compareT}
                      before={quickTest.baseline_artifact}
                      after={quickTest.lora_artifact}
                    />
                  </div>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <div className="border border-border rounded-lg p-2 bg-muted/30 flex flex-col gap-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-medium">
                          {zh ? '基线（无 LoRA）' : 'Baseline (No LoRA)'}
                        </span>
                        <Badge variant="secondary" className="text-[10px]">
                          QA {quickTest.baseline_artifact.qa?.total_score ?? 100}/100
                        </Badge>
                      </div>
                      <img
                        src={assetUrl(quickTest.baseline_artifact.image_path)}
                        alt={zh ? '基线对比图' : 'Baseline'}
                        className="w-full h-56 object-contain rounded bg-background"
                      />
                    </div>
                    <div className="border border-border rounded-lg p-2 bg-muted/30 flex flex-col gap-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-medium">
                          + {quickTest.lora.display_name || quickTest.lora.filename}（
                          {zh ? '强度' : 'strength'} {quickTest.lora.recommended_strength}）
                        </span>
                        <Badge variant="secondary" className="text-[10px]">
                          QA {quickTest.lora_artifact.qa?.total_score ?? 100}/100
                        </Badge>
                      </div>
                      <img
                        src={assetUrl(quickTest.lora_artifact.image_path)}
                        alt={zh ? '加载 LoRA 后的对比图' : 'With LoRA'}
                        className="w-full h-56 object-contain rounded bg-background"
                      />
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          )}

          {/* Filter & Action Toolbar */}
          <div className="flex flex-col gap-2.5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[260px]">
                <div className="relative flex-1 max-w-xs">
                  <Search className="w-3.5 h-3.5 absolute left-2.5 top-2 text-muted-foreground" />
                  <Input
                    value={libSearch}
                    onChange={e => setLibSearch(e.target.value)}
                    placeholder={zh ? '搜索名称、文件名、触发词…' : 'Search name, filename, trigger…'}
                    className="pl-8 h-8 text-xs"
                  />
                </div>
                <Button
                  type="button"
                  size="xs"
                  variant={libFavoritesOnly ? 'default' : 'outline'}
                  onClick={() => setLibFavoritesOnly(f => !f)}
                  data-testid="lib-favorites-toggle"
                >
                  <Star className={`w-3 h-3 ${libFavoritesOnly ? 'fill-current' : ''}`} />
                  {zh ? '仅看收藏' : 'Favorites'}
                </Button>
                <div className="flex items-center gap-1 flex-wrap">
                  {(['all', 'anima', 'krea2', 'zimage', 'moss'] as const).map(fam => (
                    <Button
                      key={fam}
                      type="button"
                      size="xs"
                      variant={libFamily === fam ? 'secondary' : 'ghost'}
                      onClick={() => setLibFamily(fam)}
                    >
                      {fam === 'all' ? (zh ? '全部' : 'All') : FAMILY_LABELS[fam]}
                    </Button>
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-2">
                <Button type="button" size="sm" variant="outline" onClick={() => setSubtab('store')}>
                  <Globe className="w-3.5 h-3.5" /> {zh ? '前往商店挑选' : 'Browse Store'}
                </Button>
                <Button type="button" size="sm" variant="outline" onClick={() => setSubtab('url')}>
                  <Link2 className="w-3.5 h-3.5" /> {zh ? '链接安装' : 'URL Install'}
                </Button>
                <Button type="button" size="sm" onClick={onImportLocalLora} disabled={busy}>
                  <Upload className="w-3.5 h-3.5" /> {zh ? '导入本地文件' : 'Import File'}
                </Button>
              </div>
            </div>

            {/* Custom Test Prompt Bar for Quick A/B & 4-Tile Strength Strip */}
            {installedLoras.length > 0 && (
              <div className="flex items-center gap-2 rounded-lg border border-border bg-muted/30 px-3 py-2">
                <FlaskConical className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
                <Label htmlFor="lora-quick-test-prompt" className="text-xs shrink-0 text-muted-foreground">
                  {zh ? '自定义测试词（可选）' : 'Custom test prompt (optional)'}
                </Label>
                <Input
                  id="lora-quick-test-prompt"
                  value={testPrompt}
                  onChange={e => setTestPrompt(e.target.value)}
                  placeholder={
                    zh
                      ? '留空则自动按 LoRA 类别挑选高区分度测试词，可用于 A/B 快测与四连强度条'
                      : 'Leave blank for auto domain prompt; used by Quick A/B and Strength Strip'
                  }
                  className="h-7 text-xs flex-1 bg-background"
                  data-testid="lora-test-prompt-input"
                />
              </div>
            )}
          </div>

          {/* Installed LoRA Grid */}
          {filteredLibrary.length === 0 ? (
            <Card size="sm">
              <CardContent className="py-10 flex flex-col items-center text-center gap-3">
                <Sparkles className="w-7 h-7 text-muted-foreground" />
                <div className="text-sm font-medium">
                  {installedLoras.length === 0
                    ? zh
                      ? '目前尚未安装任何社区 LoRA（软件默认零预装）'
                      : 'No community LoRAs installed yet (zero pre-installed by default)'
                    : zh
                      ? '没有符合筛选条件的 LoRA'
                      : 'No LoRAs match your current filters'}
                </div>
                <div className="text-xs text-muted-foreground max-w-md">
                  {zh
                    ? '你可以从在线精选目录一键下载实测画风，或直接粘贴 Civitai / HuggingFace / 魔搭 / .safetensors 链接安全安装。'
                    : 'Browse GPU-verified styles from slassgear.com or paste any Civitai / HuggingFace / ModelScope / direct .safetensors URL.'}
                </div>
                <div className="flex items-center gap-2 pt-1">
                  <Button type="button" size="sm" onClick={() => setSubtab('store')}>
                    <Globe className="w-3.5 h-3.5" /> {zh ? '打开精选商店' : 'Open slassgear.com Store'}
                  </Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => setSubtab('url')}>
                    <Link2 className="w-3.5 h-3.5" /> {zh ? '粘贴 LoRA 链接' : 'Paste LoRA URL'}
                  </Button>
                </div>
              </CardContent>
            </Card>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {filteredLibrary.map(l => {
                const isEditing = editingId === l.id && editDraft;
                const matchedReg = registryByFile.get(l.filename);
                const extraMeta = l as LoraRecord & {
                  role_slot?: string;
                  pixel_grid_strict?: boolean;
                  watermark_risk?: boolean | string;
                };
                const roleSlot = extraMeta.role_slot || matchedReg?.role_slot;
                const pixelStrict = extraMeta.pixel_grid_strict ?? matchedReg?.pixel_grid_strict;
                const wmRisk = extraMeta.watermark_risk ?? matchedReg?.watermark_risk;

                return (
                  <Card key={l.id} size="sm" data-testid={`installed-lora-${l.id}`}>
                    <CardHeader className="flex-row items-start justify-between gap-2 pb-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <button
                            type="button"
                            onClick={() => handleToggleFavorite(l)}
                            className="text-muted-foreground hover:text-amber-500 transition-colors"
                            title={zh ? '收藏 / 置顶' : 'Toggle Favorite'}
                            data-testid={`fav-lora-${l.id}`}
                          >
                            <Star
                              className={`w-4 h-4 ${l.favorite ? 'fill-amber-400 text-amber-500' : ''}`}
                            />
                          </button>
                          <CardTitle className="text-sm truncate">
                            {l.display_name || l.filename}
                          </CardTitle>
                          <Badge variant="secondary" className="text-[10px]">
                            {FAMILY_LABELS[l.family] || l.family}
                          </Badge>
                          {l.base_variant === 'turbo' && (
                            <Badge variant="outline" className="text-[10px]">
                              {zh ? '极速版' : 'Turbo'}
                            </Badge>
                          )}
                          {renderCompatBadge(l)}
                          {renderMetadataBadges({
                            role_slot: roleSlot,
                            pixel_grid_strict: pixelStrict,
                            watermark_risk: wmRisk,
                          })}
                          {l.nsfw && (
                            <Badge variant="destructive" className="text-[10px]">
                              NSFW
                            </Badge>
                          )}
                        </div>
                        <CardDescription className="text-[11px] font-mono truncate mt-0.5">
                          {l.filename}
                          {l.size_mb ? ` · ${l.size_mb} MB` : ''}
                          {l.rank_hint ? ` · r=${l.rank_hint}` : ''}
                        </CardDescription>
                      </div>
                    </CardHeader>

                    <CardContent className="flex flex-col gap-2.5 text-xs">
                      {isEditing ? (
                        <div className="p-2.5 rounded-md bg-muted/50 border border-border flex flex-col gap-2">
                          <div className="grid grid-cols-2 gap-2">
                            <div>
                              <Label className="text-[11px]">{zh ? '显示名称' : 'Display Name'}</Label>
                              <Input
                                value={editDraft.display_name}
                                onChange={e =>
                                  setEditDraft({ ...editDraft, display_name: e.target.value })
                                }
                                className="h-7 text-xs mt-0.5"
                              />
                            </div>
                            <div>
                              <Label className="text-[11px]">{zh ? '推荐强度' : 'Strength'}</Label>
                              <Input
                                type="number"
                                step={0.05}
                                min={0}
                                max={2}
                                value={editDraft.recommended_strength}
                                onChange={e =>
                                  setEditDraft({
                                    ...editDraft,
                                    recommended_strength: Number(e.target.value),
                                  })
                                }
                                className="h-7 text-xs mt-0.5"
                              />
                            </div>
                            <div>
                              <Label className="text-[11px]">{zh ? '目标基模' : 'Base Family'}</Label>
                              <NativeSelect
                                size="sm"
                                value={editDraft.family}
                                onChange={e =>
                                  setEditDraft({ ...editDraft, family: e.target.value })
                                }
                                className="w-full mt-0.5"
                              >
                                <option value="anima">Anima</option>
                                <option value="krea2">Krea 2</option>
                                <option value="zimage">Z-Image</option>
                                <option value="moss">MOSS-Image</option>
                              </NativeSelect>
                            </div>
                            <div>
                              <Label className="text-[11px]">{zh ? '变体' : 'Variant'}</Label>
                              <NativeSelect
                                size="sm"
                                value={editDraft.base_variant}
                                onChange={e =>
                                  setEditDraft({ ...editDraft, base_variant: e.target.value })
                                }
                                className="w-full mt-0.5"
                              >
                                <option value="default">{zh ? '默认' : 'Default'}</option>
                                <option value="turbo">
                                  {zh ? '极速版（Z-Image 8 步）' : 'Turbo (Z-Image 8-step)'}
                                </option>
                                <option value="raw">{zh ? '原始权重' : 'Raw'}</option>
                              </NativeSelect>
                            </div>
                          </div>
                          <div>
                            <Label className="text-[11px]">
                              {zh ? '触发词（自动注入）' : 'Trigger Word (Auto-injected)'}
                            </Label>
                            <Input
                              value={editDraft.trigger_word}
                              onChange={e =>
                                setEditDraft({ ...editDraft, trigger_word: e.target.value })
                              }
                              placeholder={zh ? '留空表示无需触发词' : 'Leave blank if none'}
                              className="h-7 text-xs mt-0.5"
                            />
                          </div>
                          <div className="flex items-center justify-between pt-1">
                            <label className="flex items-center gap-1.5 text-[11px] text-destructive">
                              <input
                                type="checkbox"
                                checked={editDraft.nsfw}
                                onChange={e =>
                                  setEditDraft({ ...editDraft, nsfw: e.target.checked })
                                }
                              />
                              NSFW
                            </label>
                            <div className="flex items-center gap-1.5">
                              <Button
                                type="button"
                                size="xs"
                                variant="ghost"
                                onClick={() => setEditingId(null)}
                              >
                                {zh ? '取消' : 'Cancel'}
                              </Button>
                              <Button
                                type="button"
                                size="xs"
                                onClick={() => handleSaveEdit(l.id)}
                              >
                                {zh ? '保存' : 'Save'}
                              </Button>
                            </div>
                          </div>
                        </div>
                      ) : (
                        <>
                          <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                            <span>{CATEGORIES[l.category]?.[lang] ?? l.category}</span>
                            <span>·</span>
                            <span>
                              {zh ? '强度' : 'Strength'} {l.recommended_strength}
                            </span>
                            <span>·</span>
                            <span>{l.license}</span>
                            {l.trigger_word && (
                              <Badge variant="outline" className="font-mono text-[10px]">
                                {zh ? '触发词' : 'Trigger'}: {l.trigger_word}
                              </Badge>
                            )}
                          </div>
                          {l.compat_status === 'warning' && l.compat_note && (
                            <div className="text-[11px] text-destructive bg-destructive/10 rounded px-2 py-1">
                              {l.compat_note}
                            </div>
                          )}
                          <div className="flex items-center justify-between gap-2 pt-1 border-t border-border">
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <Button
                                type="button"
                                size="xs"
                                onClick={() => onUseLora(l)}
                                data-testid={`use-lora-${l.id}`}
                              >
                                <Plus className="w-3 h-3" />{' '}
                                {zh ? '加载到工作台' : 'Use in Workbench'}
                              </Button>
                              <Button
                                type="button"
                                size="xs"
                                variant="outline"
                                disabled={testingId === l.id || sweepingId === l.id || busy}
                                onClick={() => handleQuickTest(l)}
                                data-testid={`quick-test-${l.id}`}
                              >
                                <FlaskConical className="w-3 h-3" />
                                {testingId === l.id
                                  ? zh
                                    ? '测试中…'
                                    : 'Testing…'
                                  : zh
                                    ? 'A/B 快测'
                                    : 'Quick A/B'}
                              </Button>
                              <Button
                                type="button"
                                size="xs"
                                variant="outline"
                                disabled={sweepingId === l.id || testingId === l.id || busy}
                                onClick={() => handleStrengthSweep(l)}
                                data-testid={`strength-sweep-${l.id}`}
                              >
                                <SlidersHorizontal className="w-3 h-3" />
                                {sweepingId === l.id
                                  ? zh
                                    ? '对比中…'
                                    : 'Sweeping…'
                                  : zh
                                    ? '四连强度条'
                                    : 'Strength Strip'}
                              </Button>
                            </div>
                            <div className="flex items-center gap-1 shrink-0">
                              <Button
                                type="button"
                                size="icon-xs"
                                variant="ghost"
                                onClick={() => handleStartEdit(l)}
                                title={zh ? '编辑元数据' : 'Edit Metadata'}
                              >
                                <Pencil className="w-3.5 h-3.5" />
                              </Button>
                              <Button
                                type="button"
                                size="icon-xs"
                                variant="ghost"
                                onClick={() => handleUninstall(l)}
                                title={zh ? '从工作库移除' : 'Remove from Library'}
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </Button>
                            </div>
                          </div>
                        </>
                      )}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}

          {/* Collapsible Training Kit Export (ai-toolkit) */}
          <Card size="sm" data-testid="training-kit-section">
            <CardContent className="py-3 flex flex-col gap-3">
              <button
                type="button"
                onClick={() => setTrainingOpen(v => !v)}
                data-testid="training-kit-toggle"
                className="flex items-center justify-between gap-2 text-left w-full"
              >
                <div className="flex items-center gap-2">
                  {trainingOpen ? (
                    <ChevronDown className="w-4 h-4 text-muted-foreground" />
                  ) : (
                    <ChevronRight className="w-4 h-4 text-muted-foreground" />
                  )}
                  <Package className="w-4 h-4 text-primary" />
                  <span className="text-sm font-semibold">
                    {zh ? '导出自训练 LoRA 素材包（ai-toolkit）' : 'Export LoRA Training Kit (ai-toolkit)'}
                  </span>
                </div>
                <Badge variant="outline" className="text-[10px]">
                  {zh ? '带显存防爆护栏' : 'VRAM Guardrails'}
                </Badge>
              </button>

              {trainingOpen && (
                <div className="flex flex-col gap-3 pt-2 border-t border-border text-xs">
                  <p className="text-[11px] text-muted-foreground">
                    {zh
                      ? '一键打包图片数据集、自动生成触发词标注文本与低显存配置清单，可直接交给 ai-toolkit 在本地或云端训练专属画风。'
                      : 'Packages dataset images, caption files, and a low-VRAM YAML config ready for local or cloud ai-toolkit training.'}
                  </p>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
                    <div>
                      <Label className="text-[11px]">{zh ? '套件名称' : 'Kit Name'}</Label>
                      <Input
                        value={kitName}
                        onChange={e => setKitName(e.target.value)}
                        className="h-8 text-xs mt-1 font-mono"
                      />
                    </div>
                    <div>
                      <Label className="text-[11px]">{zh ? '目标基模' : 'Target Base'}</Label>
                      <NativeSelect
                        size="sm"
                        value={kitFamily}
                        onChange={e => setKitFamily(e.target.value)}
                        className="w-full mt-1"
                      >
                        <option value="anima">Anima</option>
                        <option value="moss">MOSS-Image</option>
                        <option value="zimage">Z-Image</option>
                        <option value="krea2">Krea 2</option>
                      </NativeSelect>
                    </div>
                    <div>
                      <Label className="text-[11px]">{zh ? '专属触发词' : 'Trigger Word'}</Label>
                      <Input
                        value={kitTrigger}
                        onChange={e => setKitTrigger(e.target.value)}
                        className="h-8 text-xs mt-1 font-mono"
                      />
                    </div>
                    <div>
                      <Label className="text-[11px]">{zh ? '训练分辨率' : 'Resolution'}</Label>
                      <NativeSelect
                        size="sm"
                        value={String(kitResolution)}
                        onChange={e => setKitResolution(Number(e.target.value))}
                        className="w-full mt-1"
                      >
                        <option value="512">512</option>
                        <option value="768">768</option>
                        <option value="1024">1024</option>
                      </NativeSelect>
                    </div>
                    <div>
                      <Label className="text-[11px]">{zh ? '训练步数' : 'Training Steps'}</Label>
                      <Input
                        type="number"
                        min={100}
                        max={10000}
                        step={100}
                        value={kitSteps}
                        onChange={e => setKitSteps(Number(e.target.value))}
                        className="h-8 text-xs mt-1"
                      />
                    </div>
                    <div>
                      <Label className="text-[11px]">{zh ? '导出目录' : 'Output Folder'}</Label>
                      <div className="flex items-center gap-1.5 mt-1">
                        <Input
                          value={kitOutputDir}
                          onChange={e => setKitOutputDir(e.target.value)}
                          placeholder={zh ? '选择导出文件夹…' : 'Choose output directory…'}
                          className="h-8 text-xs font-mono flex-1"
                        />
                        <Button type="button" size="xs" variant="outline" onClick={handlePickKitOutputDir}>
                          <FolderOpen className="w-3.5 h-3.5" />
                        </Button>
                      </div>
                    </div>
                  </div>

                  {/* Dataset images picker */}
                  <div className="flex flex-col gap-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <Label className="text-[11px]">
                        {zh
                          ? `训练素材图（已选 ${kitImages.length} 张）`
                          : `Dataset Images (${kitImages.length} selected)`}
                      </Label>
                      <div className="flex items-center gap-1.5">
                        <Button type="button" size="xs" variant="outline" onClick={handleAddKitImage}>
                          <Plus className="w-3 h-3" /> {zh ? '添加图片' : 'Add Image'}
                        </Button>
                        {state?.artifacts && state.artifacts.length > 0 && (
                          <Button
                            type="button"
                            size="xs"
                            variant="ghost"
                            onClick={() => {
                              const paths = state.artifacts.map(a => a.image_path).filter(Boolean);
                              setKitImages(prev => Array.from(new Set([...prev, ...paths])));
                            }}
                          >
                            {zh ? '导入本项目作品' : 'Add Project Pictures'}
                          </Button>
                        )}
                        {kitImages.length > 0 && (
                          <Button
                            type="button"
                            size="xs"
                            variant="ghost"
                            onClick={() => setKitImages([])}
                          >
                            {zh ? '清空' : 'Clear'}
                          </Button>
                        )}
                      </div>
                    </div>
                    {kitImages.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 max-h-24 overflow-y-auto p-1.5 rounded bg-muted/30 border border-border">
                        {kitImages.map(imgPath => {
                          const base = imgPath.split(/[/\\]/).pop() || imgPath;
                          return (
                            <Badge key={imgPath} variant="secondary" className="text-[10px] gap-1 font-mono">
                              <span className="max-w-[160px] truncate">{base}</span>
                              <button
                                type="button"
                                onClick={() => setKitImages(prev => prev.filter(p => p !== imgPath))}
                                aria-label={zh ? '移除' : 'Remove'}
                              >
                                <X className="w-2.5 h-2.5" />
                              </button>
                            </Badge>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  <div className="flex items-center justify-end gap-2">
                    <Button
                      type="button"
                      size="sm"
                      disabled={kitExporting || !kitName.trim() || !kitOutputDir.trim()}
                      onClick={handleExportTrainingKit}
                      data-testid="export-training-kit-btn"
                    >
                      <Package className="w-3.5 h-3.5" />
                      {kitExporting
                        ? zh
                          ? '正在导出…'
                          : 'Exporting…'
                        : zh
                          ? '导出训练套件'
                          : 'Export Training Kit'}
                    </Button>
                  </div>

                  {kitResult && (
                    <div className="rounded-md border border-border bg-muted/40 p-2.5 flex flex-col gap-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-foreground">
                          {zh
                            ? `已导出 ${kitResult.image_count} 张素材与配置清单`
                            : `Exported ${kitResult.image_count} image(s) + config YAML`}
                        </span>
                        <Button
                          type="button"
                          size="xs"
                          variant="outline"
                          onClick={() => window.studio.reveal(kitResult.dataset_dir)}
                        >
                          <FolderOpen className="w-3 h-3" /> {zh ? '打开目录' : 'Reveal Folder'}
                        </Button>
                      </div>
                      <div className="text-[11px] font-mono text-muted-foreground truncate">
                        {kitResult.config_yaml}
                      </div>
                      {kitResult.warnings && kitResult.warnings.length > 0 && (
                        <div className="text-[11px] text-amber-700 dark:text-amber-300 bg-amber-500/10 rounded px-2 py-1 space-y-0.5">
                          {kitResult.warnings.map((w, idx) => (
                            <div key={idx}>{w}</div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* ==================== SUBTAB 2: SLASSGEAR.COM STORE ==================== */}
      {subtab === 'store' && (
        <div className="flex flex-col gap-4" data-testid="lora-store-panel">
          {/* Registry URL & Status Card */}
          <Card size="sm">
            <CardContent className="pt-3 flex flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 flex-wrap">
                  <Globe className="w-4 h-4" />
                  <span className="text-sm font-semibold">
                    {zh ? '在线 LoRA 精选商店' : 'Online Curated LoRA Store'}
                  </span>
                  {registry && sourceStateBadge()}
                  {registry && (
                    <span className="text-xs text-muted-foreground">
                      {zh
                        ? `共 ${registry.count} 款实测 LoRA · 已安装 ${registry.installed_count}`
                        : `${registry.count} GPU-verified LoRAs · ${registry.installed_count} installed`}
                    </span>
                  )}
                </div>
                <Button
                  type="button"
                  size="xs"
                  variant="outline"
                  disabled={storeLoading}
                  onClick={() => loadRegistry(true)}
                  data-testid="refresh-store-btn"
                >
                  <RefreshCw className={`w-3 h-3 ${storeLoading ? 'animate-spin' : ''}`} />
                  {zh ? '刷新目录' : 'Refresh Feed'}
                </Button>
              </div>

              <details className="text-xs">
                <summary className="cursor-pointer text-muted-foreground w-fit">
                  {zh ? '高级：换一个目录地址' : 'Advanced: use another catalogue address'}
                </summary>
                <div className="flex flex-wrap items-center gap-2 pt-2">
                  <Input
                    value={registryUrl}
                    onChange={e => setRegistryUrl(e.target.value)}
                    className="h-8 text-xs font-mono flex-1 min-w-[260px]"
                    aria-label={zh ? '目录地址' : 'Catalogue address'}
                    data-testid="registry-url-input"
                  />
                  <Button
                    type="button"
                    size="xs"
                    variant="secondary"
                    disabled={storeLoading}
                    onClick={() => loadRegistry(true, registryUrl)}
                  >
                    {zh ? '读取' : 'Load'}
                  </Button>
                </div>
              </details>
            </CardContent>
          </Card>

          {/* Civitai Token Secure Drawer */}
          {renderCivitaiDrawer()}

          {/* Active streaming install progress bar */}
          {storeInstallProgress && (
            <Card size="sm" data-testid="store-install-progress">
              <CardContent className="py-2.5 flex flex-col gap-1.5">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-medium truncate">
                    {storeInstallProgress.label} ({storeInstallProgress.percent}%)
                  </span>
                  <Button
                    type="button"
                    size="xs"
                    variant="outline"
                    onClick={() => window.studio.streamCancel?.(storeInstallProgress.callId)}
                    data-testid="store-install-cancel"
                  >
                    {zh ? '取消下载' : 'Cancel'}
                  </Button>
                </div>
                <div className="h-1.5 w-full rounded-full bg-muted overflow-hidden">
                  <div
                    className="h-full bg-primary transition-all"
                    style={{ width: `${Math.max(4, storeInstallProgress.percent)}%` }}
                  />
                </div>
              </CardContent>
            </Card>
          )}

          {/* Store Filters */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative flex-1 min-w-[200px] max-w-xs">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-2 text-muted-foreground" />
              <Input
                value={storeSearch}
                onChange={e => setStoreSearch(e.target.value)}
                placeholder={
                  zh ? '搜索画风、像素、画师、触发词…' : 'Search style, pixel, artist, trigger…'
                }
                className="pl-8 h-8 text-xs"
                data-testid="store-search-input"
              />
            </div>

            <div className="flex items-center gap-1 flex-wrap">
              {(['all', 'anima', 'krea2', 'zimage', 'moss'] as const).map(fam => (
                <Button
                  key={fam}
                  type="button"
                  size="xs"
                  variant={storeFamily === fam ? 'secondary' : 'ghost'}
                  onClick={() => setStoreFamily(fam)}
                >
                  {fam === 'all' ? (zh ? '全部' : 'All') : FAMILY_LABELS[fam]}
                </Button>
              ))}
            </div>

            <NativeSelect
              size="sm"
              value={storeCategory}
              onChange={e => setStoreCategory(e.target.value)}
              className="w-36"
            >
              <option value="all">{zh ? '全部分类' : 'All Categories'}</option>
              {(registry?.categories ?? []).map(cat => (
                <option key={cat.id} value={cat.id}>
                  {zh ? cat.label_zh : cat.label_en}
                </option>
              ))}
            </NativeSelect>

            <label className="flex items-center gap-1.5 text-xs px-2">
              <input
                type="checkbox"
                checked={storeCommercialOnly}
                onChange={e => setStoreCommercialOnly(e.target.checked)}
                className="accent-primary"
              />
              <span>{zh ? '仅看商用友好' : 'Commercial OK'}</span>
            </label>

            <label className="flex items-center gap-1.5 text-xs text-destructive px-2">
              <input
                type="checkbox"
                checked={storeShowNsfw}
                onChange={e => setStoreShowNsfw(e.target.checked)}
                data-testid="store-nsfw-toggle"
                className="accent-destructive"
              />
              <ShieldAlert className="w-3.5 h-3.5" />
              <span>{zh ? '显示成人向' : 'Show NSFW'}</span>
            </label>
          </div>

          {/* Store Grid */}
          {storeLoading && !registry ? (
            <div className="py-12 text-center text-xs text-muted-foreground">
              {zh ? '正在加载精选 LoRA 目录…' : 'Loading slassgear.com LoRA catalog…'}
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {filteredStore.map(item => {
                const installedObj = installedLoras.find(x => x.filename === item.filename);
                const isInstallingThis = installingId === item.id;
                const itemPct =
                  storeInstallProgress && storeInstallProgress.id === item.id
                    ? storeInstallProgress.percent
                    : null;

                return (
                  <Card
                    key={item.id}
                    size="sm"
                    className="flex flex-col justify-between"
                    data-testid={`store-card-${item.id}`}
                  >
                    <CardHeader className="pb-2">
                      <div className="flex items-start justify-between gap-2">
                        <CardTitle className="text-sm leading-snug">{itemLabel(item)}</CardTitle>
                        <div className="flex items-center gap-1 shrink-0">
                          <Badge variant="secondary" className="text-[10px]">
                            {FAMILY_LABELS[item.family] || item.family}
                          </Badge>
                          {item.base_variant === 'turbo' && (
                            <Badge variant="outline" className="text-[10px]">
                              {zh ? '极速版' : 'Turbo'}
                            </Badge>
                          )}
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 flex-wrap pt-1">
                        {renderMetadataBadges({
                          role_slot: item.role_slot,
                          pixel_grid_strict: item.pixel_grid_strict,
                          watermark_risk: item.watermark_risk,
                        })}
                        {typeof item.verified_delta_pct === 'number' && (
                          <Badge variant="outline" className="text-[10px]">
                            Δ {item.verified_delta_pct}%
                          </Badge>
                        )}
                        <Badge
                          variant={item.commercial_ok ? 'outline' : 'secondary'}
                          className="text-[10px]"
                        >
                          {item.license}
                        </Badge>
                        {item.size_mb && (
                          <span className="text-[10px] text-muted-foreground">
                            {item.size_mb} MB
                          </span>
                        )}
                        {item.nsfw && (
                          <Badge variant="destructive" className="text-[10px]">
                            NSFW
                          </Badge>
                        )}
                      </div>
                    </CardHeader>

                    <CardContent className="flex flex-col gap-2 text-xs flex-1 justify-between">
                      <div className="space-y-1.5">
                        <p className="text-[11px] text-muted-foreground leading-relaxed">
                          {zh
                            ? item.summary_zh || item.summary_en
                            : item.summary_en || item.summary_zh}
                        </p>
                        {item.trigger_word && (
                          <div
                            className="text-[11px] font-mono bg-muted/60 rounded px-1.5 py-0.5 truncate"
                            title={item.trigger_word}
                          >
                            {zh ? '触发词' : 'Trigger'}: {item.trigger_word}
                          </div>
                        )}
                      </div>

                      <div className="flex items-center justify-between gap-2 pt-2 border-t border-border mt-1">
                        <button
                          type="button"
                          onClick={() => window.studio.openExternal(item.source_url)}
                          className="text-[11px] text-muted-foreground hover:text-foreground inline-flex items-center gap-1 truncate"
                        >
                          <ExternalLink className="w-3 h-3 shrink-0" />
                          <span className="truncate">{item.repo}</span>
                        </button>

                        {installedObj ? (
                          <Button
                            type="button"
                            size="xs"
                            variant="secondary"
                            onClick={() => onUseLora(installedObj)}
                            className="shrink-0"
                          >
                            <CheckCircle2 className="w-3 h-3" />{' '}
                            {zh ? '已安装 · 使用' : 'Installed · Use'}
                          </Button>
                        ) : isInstallingThis && storeInstallProgress ? (
                          <div className="flex items-center gap-1 shrink-0">
                            <span className="text-[11px] font-mono text-primary">
                              {itemPct !== null ? `${itemPct}%` : '…'}
                            </span>
                            <Button
                              type="button"
                              size="xs"
                              variant="outline"
                              onClick={() =>
                                window.studio.streamCancel?.(storeInstallProgress.callId)
                              }
                            >
                              {zh ? '取消' : 'Cancel'}
                            </Button>
                          </div>
                        ) : (
                          <Button
                            type="button"
                            size="xs"
                            disabled={Boolean(installingId) || busy}
                            onClick={() => handleInstallFromStore(item)}
                            data-testid={`store-install-${item.id}`}
                            className="shrink-0"
                          >
                            <Download className="w-3 h-3" />
                            {isInstallingThis
                              ? zh
                                ? '安装中…'
                                : 'Installing…'
                              : zh
                                ? '下载安装'
                                : 'Install'}
                          </Button>
                        )}
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ==================== SUBTAB 3: URL DIRECT INSTALLER ==================== */}
      {subtab === 'url' && (
        <div className="flex flex-col gap-4 max-w-3xl" data-testid="lora-url-panel">
          {/* Civitai Token Secure Drawer */}
          {renderCivitaiDrawer()}

          <Card size="sm">
            <CardHeader>
              <CardTitle className="text-sm">
                {zh ? '步骤 1：粘贴 LoRA 链接并自动解析' : 'Step 1: Paste LoRA URL to Inspect'}
              </CardTitle>
              <CardDescription className="text-xs">
                {zh
                  ? '支持 Civitai、HuggingFace、魔搭（ModelScope）模型页与文件链接，或任意直连 .safetensors 链接。自动拦截不安全格式，并优先经高速镜像下载。'
                  : 'Supports Civitai, HuggingFace, ModelScope repo/file URLs, or direct .safetensors HTTPS links. Blocks unsafe pickle formats (.ckpt/.pt/.bin) and uses fast mirrors with fallback.'}
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <div className="flex items-center gap-2">
                <Input
                  value={urlInput}
                  onChange={e => setUrlInput(e.target.value)}
                  placeholder={
                    zh
                      ? '粘贴 Civitai / HuggingFace / 魔搭（ModelScope）或 .safetensors 直链…'
                      : 'Paste Civitai / HuggingFace / ModelScope URL or direct .safetensors link…'
                  }
                  className="font-mono text-xs flex-1"
                  data-testid="lora-url-input"
                  onKeyDown={e => e.key === 'Enter' && handleResolveUrl()}
                />
                <Button
                  type="button"
                  size="sm"
                  disabled={resolving || !urlInput.trim()}
                  onClick={() => handleResolveUrl()}
                  data-testid="resolve-url-btn"
                >
                  {resolving ? (zh ? '解析中…' : 'Resolving…') : zh ? '解析链接' : 'Resolve URL'}
                </Button>
              </div>

              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="text-muted-foreground">{zh ? '示例格式：' : 'Examples:'}</span>
                {EXAMPLE_URLS.map(ex => (
                  <Button
                    key={ex.url}
                    type="button"
                    size="xs"
                    variant="outline"
                    onClick={() => setUrlInput(ex.url)}
                  >
                    {zh ? ex.label_zh : ex.label_en}
                  </Button>
                ))}
              </div>
            </CardContent>
          </Card>

          {resolved && (
            <Card size="sm" data-testid="resolved-url-card">
              <CardHeader>
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <CardTitle className="text-sm">
                    {zh
                      ? '步骤 2：确认权重文件与自动检测参数'
                      : 'Step 2: Confirm Weight File & Auto-Detected Params'}
                  </CardTitle>
                  <div className="flex items-center gap-1.5">
                    <Badge variant="outline">{resolved.platform}</Badge>
                    {resolved.stars_hint && (
                      <Badge variant="secondary">{resolved.stars_hint}</Badge>
                    )}
                    <Badge variant={resolved.commercial_ok ? 'outline' : 'secondary'}>
                      {resolved.license}
                    </Badge>
                  </div>
                </div>
                <CardDescription className="text-xs font-mono truncate">
                  {resolved.repo} · {zh ? '解析通道：' : 'via '}
                  {resolved.resolved_via}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-3 text-xs">
                <div>
                  <Label className="text-xs">
                    {zh
                      ? '选择 .safetensors 文件（已优先排序 ComfyUI 兼容版）'
                      : 'Select .safetensors file (ComfyUI variants prioritized)'}
                  </Label>
                  <NativeSelect
                    size="sm"
                    value={urlSelectedFile}
                    onChange={e => setUrlSelectedFile(e.target.value)}
                    className="w-full mt-1 font-mono"
                    data-testid="url-file-select"
                  >
                    {resolved.files.map(f => (
                      <option key={f} value={f}>
                        {f}
                      </option>
                    ))}
                  </NativeSelect>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <div>
                    <Label className="text-xs">{zh ? '显示名称' : 'Display Name'}</Label>
                    <Input
                      value={urlDisplayName}
                      onChange={e => setUrlDisplayName(e.target.value)}
                      className="h-8 text-xs mt-1"
                    />
                  </div>
                  <div>
                    <Label className="text-xs">{zh ? '分类' : 'Category'}</Label>
                    <NativeSelect
                      size="sm"
                      value={urlCategory}
                      onChange={e => setUrlCategory(e.target.value)}
                      className="w-full mt-1"
                    >
                      {Object.entries(CATEGORIES).map(([id, label]) => (
                        <option key={id} value={id}>
                          {label[lang]}
                        </option>
                      ))}
                    </NativeSelect>
                  </div>
                  <div>
                    <Label className="text-xs">{zh ? '目标基模' : 'Target Base Family'}</Label>
                    <NativeSelect
                      size="sm"
                      value={urlFamily}
                      onChange={e => setUrlFamily(e.target.value)}
                      className="w-full mt-1"
                    >
                      <option value="anima">Anima</option>
                      <option value="krea2">Krea 2</option>
                      <option value="zimage">Z-Image</option>
                      <option value="moss">MOSS-Image</option>
                    </NativeSelect>
                  </div>
                  <div>
                    <Label className="text-xs">{zh ? '基模变体' : 'Base Variant'}</Label>
                    <NativeSelect
                      size="sm"
                      value={urlVariant}
                      onChange={e => setUrlVariant(e.target.value)}
                      className="w-full mt-1"
                    >
                      <option value="default">{zh ? '默认' : 'Default'}</option>
                      <option value="turbo">
                        {zh ? '极速版（Z-Image 8 步）' : 'Turbo (uses Z-Image-Turbo, 8 steps)'}
                      </option>
                      <option value="raw">{zh ? '原始权重' : 'Raw'}</option>
                    </NativeSelect>
                  </div>
                  <div>
                    <Label className="text-xs">
                      {zh ? '触发词（可留空）' : 'Trigger Word (Optional)'}
                    </Label>
                    <Input
                      value={urlTrigger}
                      onChange={e => setUrlTrigger(e.target.value)}
                      className="h-8 text-xs mt-1"
                    />
                  </div>
                  <div>
                    <Label className="text-xs">{zh ? '推荐强度' : 'Recommended Strength'}</Label>
                    <Input
                      type="number"
                      step={0.05}
                      min={0}
                      max={2}
                      value={urlStrength}
                      onChange={e => setUrlStrength(Number(e.target.value))}
                      className="h-8 text-xs mt-1"
                    />
                  </div>
                </div>

                {/* Live URL Install Streaming Progress */}
                {urlInstallProgress && (
                  <div className="flex flex-col gap-1.5 rounded-md border border-border bg-muted/40 p-2">
                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="truncate font-medium">
                        {urlInstallProgress.label} ({urlInstallProgress.percent}%)
                      </span>
                      <Button
                        type="button"
                        size="xs"
                        variant="outline"
                        onClick={() => window.studio.streamCancel?.(urlInstallProgress.callId)}
                        data-testid="url-install-cancel"
                      >
                        {zh ? '取消下载' : 'Cancel'}
                      </Button>
                    </div>
                    <div className="h-1.5 w-full rounded-full bg-muted overflow-hidden">
                      <div
                        className="h-full bg-primary transition-all"
                        style={{ width: `${Math.max(4, urlInstallProgress.percent)}%` }}
                      />
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-border">
                  <div className="flex items-center gap-4">
                    <label className="flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={urlFavorite}
                        onChange={e => setUrlFavorite(e.target.checked)}
                        className="accent-primary"
                      />
                      <span>{zh ? '安装后加入收藏' : 'Add to Favorites'}</span>
                    </label>
                    <label className="flex items-center gap-1.5 text-destructive">
                      <input
                        type="checkbox"
                        checked={urlNsfw}
                        onChange={e => setUrlNsfw(e.target.checked)}
                        className="accent-destructive"
                      />
                      <span>NSFW</span>
                    </label>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    disabled={installingUrl || busy}
                    onClick={handleInstallFromUrl}
                    data-testid="install-url-btn"
                  >
                    <Download className="w-3.5 h-3.5" />
                    {installingUrl
                      ? zh
                        ? '正在下载并校验…'
                        : 'Downloading & auditing…'
                      : zh
                        ? '安全下载并安装'
                        : 'Download & Install Safely'}
                  </Button>
                </div>
              </CardContent>
            </Card>
          )}

          {installedResult && (
            <Card size="sm" data-testid="url-installed-card">
              <CardHeader>
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <CardTitle className="text-sm flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4" />
                    {zh ? '安装并验证完成' : 'Installed & Audited'}:{' '}
                    {installedResult.lora.display_name || installedResult.lora.filename}
                  </CardTitle>
                  {renderCompatBadge(installedResult.lora)}
                </div>
                <CardDescription className="text-xs">
                  {zh ? '下载来源：' : 'Source: '}
                  <span className="font-mono">
                    {(() => {
                      const rawSrc = (installedResult.used_source || installedResult.source || '').trim();
                      return !rawSrc || rawSrc.toLowerCase() === 'mirror' ? (zh ? '国内镜像' : 'Mirror') : rawSrc;
                    })()}
                  </span>
                  {installedResult.lora.compat_note ? ` · ${installedResult.lora.compat_note}` : ''}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex items-center gap-2 flex-wrap">
                <Button type="button" size="sm" onClick={() => onUseLora(installedResult.lora)}>
                  <Plus className="w-3.5 h-3.5" /> {zh ? '立即加载到工作台' : 'Load to Workbench'}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setSubtab('library');
                    void handleQuickTest(installedResult.lora);
                  }}
                >
                  <FlaskConical className="w-3.5 h-3.5" />{' '}
                  {zh ? '立即执行 A/B 快测' : 'Run Quick A/B Test'}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setSubtab('library');
                    void handleStrengthSweep(installedResult.lora);
                  }}
                >
                  <SlidersHorizontal className="w-3.5 h-3.5" />{' '}
                  {zh ? '执行四连强度条' : 'Run Strength Strip'}
                </Button>
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {subtab === 'models' && state && (
        <ModelsPage state={state} lang={lang} busy={busy} onChanged={onRefreshState} />
      )}
    </main>
  );
};
