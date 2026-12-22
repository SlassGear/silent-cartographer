import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  ExternalLink,
  FlaskConical,
  Globe,
  HardDrive,
  Layers,
  Link2,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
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
import type { Lang } from './i18n';
import {
  assetUrl,
  type LoraHubSubtab,
  type LoraRecord,
  type LoraRegistryPayload,
  type QuickTestResult,
  type RegistryLoraItem,
  type ResolvedLoraUrl,
  type StudioState,
} from './types';

const DEFAULT_REGISTRY_URL = 'https://slassgear.com/silent-cartographer/loras-registry.json';

const EXAMPLE_URLS = [
  {
    label_zh: 'HF 仓库 (Krea 2)',
    label_en: 'HF Repo (Krea 2)',
    url: 'https://huggingface.co/krea/krea-2-pixel-art-lora',
  },
  {
    label_zh: 'HF 文件 (Z-Image-Turbo)',
    label_en: 'HF File (Z-Image-Turbo)',
    url: 'https://huggingface.co/suayptalha/Z-Image-Turbo-Pixel-Art-LoRA/blob/main/pytorch_lora_weights.safetensors',
  },
  {
    label_zh: '魔搭仓库 (ModelScope)',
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
  onDownloadGroup: (groupId: string) => Promise<void>;
  onImportLocalLora: () => Promise<void>;
}

const CATEGORIES: Record<string, { 'zh-CN': string; en: string }> = {
  style: { 'zh-CN': '画风', en: 'Style' },
  pixel: { 'zh-CN': '像素', en: 'Pixel art' },
  realistic: { 'zh-CN': '写实', en: 'Realistic' },
  anime: { 'zh-CN': '动漫', en: 'Anime' },
  character: { 'zh-CN': '角色', en: 'Character' },
  sensual: { 'zh-CN': '性感', en: 'Sensual' },
  speed: { 'zh-CN': '加速', en: 'Speed' },
};

const errorText = (error: any) => String(error?.message || error).replace(/^Error invoking remote method '[^']+': (Error: )?/, '');

const FAMILY_LABELS: Record<string, string> = {
  krea2: 'Krea 2',
  zimage: 'Z-Image',
  moss: 'MOSS',
};

export const LoraHub: React.FC<LoraHubProps> = ({
  state,
  lang,
  busy,
  subtab,
  onSubtabChange: setSubtab,
  onRefreshState,
  onUseLora,
  onDownloadGroup,
  onImportLocalLora,
}) => {
  const zh = lang === 'zh-CN';
  const [localError, setLocalError] = useState('');
  const [localStatus, setLocalStatus] = useState('');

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
  const [testingId, setTestingId] = useState<string | null>(null);
  const [quickTest, setQuickTest] = useState<QuickTestResult | null>(null);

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
  const [installedResult, setInstalledResult] = useState<{
    lora: LoraRecord;
    used_source?: string;
    source?: string;
    audit?: Record<string, any>;
  } | null>(null);

  const itemLabel = (item: RegistryLoraItem) =>
    (zh ? item.name_zh || item.name || item.name_en : item.name_en || item.name || item.name_zh) || item.filename;

  const loadRegistry = async (refresh = false, customUrl?: string) => {
    setStoreLoading(true);
    setLocalError('');
    try {
      const explicitUrl = customUrl !== undefined ? customUrl.trim() : registryUrl !== DEFAULT_REGISTRY_URL ? registryUrl.trim() : '';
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
      loadRegistry(false);
    }
  }, [subtab]);

  const installedLoras = state?.loras ?? [];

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

  const handleInstallFromStore = async (item: RegistryLoraItem) => {
    setInstallingId(item.id);
    setLocalError('');
    try {
      const res = await window.studio.call<{ lora: LoraRecord; used_source?: string; source?: string; registry?: LoraRegistryPayload }>(
        'loras.installFromRegistry',
        {
          registry_id: item.id,
          registry_url: registryUrl.trim() || DEFAULT_REGISTRY_URL,
        }
      );
      if (res.registry) setRegistry(res.registry);
      await onRefreshState(state?.active_project?.id);
      const src = res.used_source || res.source || 'mirror';
      setLocalStatus(
        zh
          ? `已安装 ${itemLabel(item)}（来源：${src}）`
          : `Installed ${itemLabel(item)} (via ${src})`
      );
    } catch (e: any) {
      setLocalError(errorText(e));
    } finally {
      setInstallingId(null);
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
      setLocalStatus(
        zh
          ? `解析成功（${res.files.length} 个 safetensors 文件，自动识别为 ${res.family}${res.base_variant === 'turbo' ? ' Turbo' : ''}）`
          : `Resolved (${res.files.length} safetensors file(s), detected ${res.family})`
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
    try {
      const res = await window.studio.call<{ lora: LoraRecord; used_source?: string; source?: string; audit?: Record<string, any> }>(
        'loras.installFromUrl',
        {
          url: resolved.original_url,
          file: urlSelectedFile || resolved.selected_file,
          display_name: urlDisplayName.trim() || resolved.display_name,
          family: urlFamily,
          base_variant: urlVariant,
          category: urlCategory,
          trigger_word: urlTrigger.trim(),
          recommended_strength: Number(urlStrength) || 0.9,
          nsfw: urlNsfw,
          favorite: urlFavorite,
        }
      );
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
        <ShieldCheck className="w-3 h-3" /> {zh ? '键兼容' : 'ComfyUI OK'}
      </Badge>
    );
  };

  const sourceStateBadge = () => {
    const s = registry?.source_state;
    if (s === 'live') {
      return <Badge variant="default">{zh ? 'Live 实时目录' : 'Live Feed'}</Badge>;
    }
    if (s === 'cached' || s === 'cached_offline') {
      return <Badge variant="secondary">{zh ? '本地缓存目录' : 'Cached Feed'}</Badge>;
    }
    if (s === 'local_seed_preview') {
      return (
        <Badge variant="outline" title={registry?.error || ''}>
          {zh ? '离线预览目录（尚未部署远程）' : 'Offline Seed Preview'}
        </Badge>
      );
    }
    return <Badge variant="destructive">{zh ? '目录离线' : 'Unavailable'}</Badge>;
  };

  return (
    <main className="flex-1 min-w-0 overflow-y-auto p-6 max-w-6xl mx-auto w-full flex flex-col gap-5" data-testid="lora-model-lab">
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
              ? `slassgear.com 商店${registry ? ` (${registry.count})` : ''}`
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
            {zh ? 'URL 直接安装' : 'Install by URL'}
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
          {/* Quick A/B Test Result Card (shown when user runs 1-click Quick A/B Test) */}
          {quickTest && (
            <Card size="sm" data-testid="quick-test-result-card">
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2 flex-wrap">
                    <FlaskConical className="w-4 h-4" />
                    <CardTitle className="text-sm">
                      {zh ? '⚡ A/B 快测结果' : '⚡ Quick A/B Result'}: {quickTest.lora.display_name || quickTest.lora.filename}
                    </CardTitle>
                    <Badge variant={quickTest.effective_shift ? 'default' : 'destructive'}>
                      {zh ? '画面差异' : 'Difference'} {quickTest.delta_pct}%{!quickTest.effective_shift && (zh ? '，几乎没有效果' : ', hardly any effect')}
                    </Badge>
                    <Badge variant="outline">{zh ? '种子' : 'Seed'} {quickTest.seed}</Badge>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Button type="button" size="xs" onClick={() => onUseLora(quickTest.lora)}>
                      <Plus className="w-3 h-3" /> {zh ? '加载到工作台' : 'Load to Workbench'}
                    </Button>
                    <Button type="button" size="icon-xs" variant="ghost" onClick={() => setQuickTest(null)} aria-label={zh ? '关闭' : 'Close'}>
                      <X className="w-3.5 h-3.5" />
                    </Button>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="border border-border rounded-lg p-2 bg-muted/30 flex flex-col gap-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium">{zh ? '基线 (无 LoRA)' : 'Baseline (No LoRA)'}</span>
                    <Badge variant="secondary" className="text-[10px]">
                      QA {quickTest.baseline_artifact.qa?.total_score ?? 100}/100
                    </Badge>
                  </div>
                  <img
                    src={assetUrl(quickTest.baseline_artifact.image_path)}
                    alt="Baseline"
                    className="w-full h-56 object-contain rounded bg-background"
                  />
                </div>
                <div className="border border-border rounded-lg p-2 bg-muted/30 flex flex-col gap-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium">
                      + {quickTest.lora.display_name || quickTest.lora.filename} ({zh ? '强度' : 'strength'} {quickTest.lora.recommended_strength})
                    </span>
                    <Badge variant="secondary" className="text-[10px]">
                      QA {quickTest.lora_artifact.qa?.total_score ?? 100}/100
                    </Badge>
                  </div>
                  <img
                    src={assetUrl(quickTest.lora_artifact.image_path)}
                    alt="With LoRA"
                    className="w-full h-56 object-contain rounded bg-background"
                  />
                </div>
              </CardContent>
            </Card>
          )}

          {/* Filter & Action Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[260px]">
              <div className="relative flex-1 max-w-xs">
                <Search className="w-3.5 h-3.5 absolute left-2.5 top-2 text-muted-foreground" />
                <Input
                  value={libSearch}
                  onChange={e => setLibSearch(e.target.value)}
                  placeholder={zh ? '搜索名称、文件名、触发词...' : 'Search name, filename, trigger...'}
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
              <div className="flex items-center gap-1">
                {(['all', 'krea2', 'zimage', 'moss'] as const).map(fam => (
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
                <Link2 className="w-3.5 h-3.5" /> {zh ? 'URL 安装' : 'URL Install'}
              </Button>
              <Button type="button" size="sm" onClick={onImportLocalLora} disabled={busy}>
                <Upload className="w-3.5 h-3.5" /> {zh ? '导入本地文件' : 'Import File'}
              </Button>
            </div>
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
                    ? '你可以从 slassgear.com 在线目录一键下载 GPU 实测过的画风，或直接粘贴 HuggingFace / 魔搭 / .safetensors 链接安全安装。'
                    : 'Browse GPU-verified styles from slassgear.com or paste any HuggingFace / ModelScope / direct .safetensors URL.'}
                </div>
                <div className="flex items-center gap-2 pt-1">
                  <Button type="button" size="sm" onClick={() => setSubtab('store')}>
                    <Globe className="w-3.5 h-3.5" /> {zh ? '打开 slassgear.com 商店' : 'Open slassgear.com Store'}
                  </Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => setSubtab('url')}>
                    <Link2 className="w-3.5 h-3.5" /> {zh ? '粘贴 LoRA URL' : 'Paste LoRA URL'}
                  </Button>
                </div>
              </CardContent>
            </Card>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {filteredLibrary.map(l => {
                const isEditing = editingId === l.id && editDraft;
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
                            <Star className={`w-4 h-4 ${l.favorite ? 'fill-amber-400 text-amber-500' : ''}`} />
                          </button>
                          <CardTitle className="text-sm truncate">{l.display_name || l.filename}</CardTitle>
                          <Badge variant="secondary" className="text-[10px]">
                            {l.family}
                          </Badge>
                          {l.base_variant === 'turbo' && (
                            <Badge variant="outline" className="text-[10px]">
                              Turbo
                            </Badge>
                          )}
                          {renderCompatBadge(l)}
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
                                onChange={e => setEditDraft({ ...editDraft, display_name: e.target.value })}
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
                                onChange={e => setEditDraft({ ...editDraft, recommended_strength: Number(e.target.value) })}
                                className="h-7 text-xs mt-0.5"
                              />
                            </div>
                            <div>
                              <Label className="text-[11px]">{zh ? '目标基模' : 'Base Family'}</Label>
                              <NativeSelect
                                size="sm"
                                value={editDraft.family}
                                onChange={e => setEditDraft({ ...editDraft, family: e.target.value })}
                                className="w-full mt-0.5"
                              >
                                <option value="krea2">Krea 2</option>
                                <option value="zimage">Z-Image</option>
                                <option value="moss">MOSS</option>
                              </NativeSelect>
                            </div>
                            <div>
                              <Label className="text-[11px]">{zh ? '变体' : 'Variant'}</Label>
                              <NativeSelect
                                size="sm"
                                value={editDraft.base_variant}
                                onChange={e => setEditDraft({ ...editDraft, base_variant: e.target.value })}
                                className="w-full mt-0.5"
                              >
                                <option value="default">{zh ? '默认' : 'Default'}</option>
                                <option value="turbo">{zh ? 'Turbo（改用 Z-Image-Turbo，8 步）' : 'Turbo (uses Z-Image-Turbo, 8 steps)'}</option>
                                <option value="raw">raw</option>
                              </NativeSelect>
                            </div>
                          </div>
                          <div>
                            <Label className="text-[11px]">{zh ? '触发词 (自动注入)' : 'Trigger Word (Auto-injected)'}</Label>
                            <Input
                              value={editDraft.trigger_word}
                              onChange={e => setEditDraft({ ...editDraft, trigger_word: e.target.value })}
                              placeholder={zh ? '留空表示无需触发词' : 'Leave blank if none'}
                              className="h-7 text-xs mt-0.5"
                            />
                          </div>
                          <div className="flex items-center justify-between pt-1">
                            <label className="flex items-center gap-1.5 text-[11px] text-destructive">
                              <input
                                type="checkbox"
                                checked={editDraft.nsfw}
                                onChange={e => setEditDraft({ ...editDraft, nsfw: e.target.checked })}
                              />
                              NSFW
                            </label>
                            <div className="flex items-center gap-1.5">
                              <Button type="button" size="xs" variant="ghost" onClick={() => setEditingId(null)}>
                                {zh ? '取消' : 'Cancel'}
                              </Button>
                              <Button type="button" size="xs" onClick={() => handleSaveEdit(l.id)}>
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
                            <span>{zh ? '强度' : 'Strength'} {l.recommended_strength}</span>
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
                            <div className="flex items-center gap-1.5">
                              <Button
                                type="button"
                                size="xs"
                                onClick={() => onUseLora(l)}
                                data-testid={`use-lora-${l.id}`}
                              >
                                <Plus className="w-3 h-3" /> {zh ? '加载到工作台' : 'Use in Workbench'}
                              </Button>
                              <Button
                                type="button"
                                size="xs"
                                variant="outline"
                                disabled={testingId === l.id || busy}
                                onClick={() => handleQuickTest(l)}
                                data-testid={`quick-test-${l.id}`}
                              >
                                <FlaskConical className="w-3 h-3" />
                                {testingId === l.id
                                  ? zh
                                    ? '测试中...'
                                    : 'Testing...'
                                  : zh
                                    ? 'A/B 快测'
                                    : 'Quick A/B'}
                              </Button>
                            </div>
                            <div className="flex items-center gap-1">
                              <Button type="button" size="icon-xs" variant="ghost" onClick={() => handleStartEdit(l)} title={zh ? '编辑元数据' : 'Edit Metadata'}>
                                <Pencil className="w-3.5 h-3.5" />
                              </Button>
                              <Button type="button" size="icon-xs" variant="ghost" onClick={() => handleUninstall(l)} title={zh ? '从工作库移除' : 'Remove from Library'}>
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
                        ? `共 ${registry.count} 款 GPU 实测 LoRA · 已安装 ${registry.installed_count}`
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
                <summary className="cursor-pointer text-muted-foreground w-fit">{zh ? '高级：换一个目录地址' : 'Advanced: use another catalogue address'}</summary>
                <div className="flex flex-wrap items-center gap-2 pt-2">
                <Input
                  value={registryUrl}
                  onChange={e => setRegistryUrl(e.target.value)}
                  className="h-8 text-xs font-mono flex-1 min-w-[260px]"
                  aria-label={zh ? '目录地址' : 'Catalogue address'}
                  data-testid="registry-url-input"
                />
                <Button type="button" size="xs" variant="secondary" disabled={storeLoading} onClick={() => loadRegistry(true, registryUrl)}>
                  {zh ? '读取' : 'Load'}
                </Button>
                </div>
              </details>
            </CardContent>
          </Card>

          {/* Store Filters */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative flex-1 min-w-[200px] max-w-xs">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-2 text-muted-foreground" />
              <Input
                value={storeSearch}
                onChange={e => setStoreSearch(e.target.value)}
                placeholder={zh ? '搜索画风、像素、画师、触发词...' : 'Search style, pixel, artist, trigger...'}
                className="pl-8 h-8 text-xs"
                data-testid="store-search-input"
              />
            </div>

            <div className="flex items-center gap-1">
              {(['all', 'krea2', 'zimage', 'moss'] as const).map(fam => (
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
              <span>{zh ? '显示成人/色气向' : 'Show NSFW'}</span>
            </label>
          </div>

          {/* Store Grid */}
          {storeLoading && !registry ? (
            <div className="py-12 text-center text-xs text-muted-foreground">
              {zh ? '正在加载 slassgear.com LoRA 目录...' : 'Loading slassgear.com LoRA catalog...'}
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {filteredStore.map(item => {
                const installedObj = installedLoras.find(x => x.filename === item.filename);
                return (
                  <Card key={item.id} size="sm" className="flex flex-col justify-between" data-testid={`store-card-${item.id}`}>
                    <CardHeader className="pb-2">
                      <div className="flex items-start justify-between gap-2">
                        <CardTitle className="text-sm leading-snug">{itemLabel(item)}</CardTitle>
                        <div className="flex items-center gap-1 shrink-0">
                          <Badge variant="secondary" className="text-[10px]">
                            {item.family}
                          </Badge>
                          {item.base_variant === 'turbo' && (
                            <Badge variant="outline" className="text-[10px]">
                              Turbo
                            </Badge>
                          )}
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 flex-wrap pt-1">
                        {typeof item.verified_delta_pct === 'number' && (
                          <Badge variant="outline" className="text-[10px]">
                            Δ {item.verified_delta_pct}%
                          </Badge>
                        )}
                        <Badge variant={item.commercial_ok ? 'outline' : 'secondary'} className="text-[10px]">
                          {item.license}
                        </Badge>
                        {item.size_mb && <span className="text-[10px] text-muted-foreground">{item.size_mb} MB</span>}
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
                          {zh ? item.summary_zh || item.summary_en : item.summary_en || item.summary_zh}
                        </p>
                        {item.trigger_word && (
                          <div className="text-[11px] font-mono bg-muted/60 rounded px-1.5 py-0.5 truncate" title={item.trigger_word}>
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
                            <CheckCircle2 className="w-3 h-3" /> {zh ? '已安装 · 使用' : 'Installed · Use'}
                          </Button>
                        ) : (
                          <Button
                            type="button"
                            size="xs"
                            disabled={installingId === item.id || busy}
                            onClick={() => handleInstallFromStore(item)}
                            data-testid={`store-install-${item.id}`}
                            className="shrink-0"
                          >
                            <Download className="w-3 h-3" />
                            {installingId === item.id
                              ? zh
                                ? '安装中...'
                                : 'Installing...'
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
          <Card size="sm">
            <CardHeader>
              <CardTitle className="text-sm">
                {zh ? '步骤 1：粘贴 LoRA 链接并自动解析' : 'Step 1: Paste LoRA URL to Inspect'}
              </CardTitle>
              <CardDescription className="text-xs">
                {zh
                  ? '支持 HuggingFace 仓库/文件链接、hf-mirror、ModelScope 魔搭，或任意直连 .safetensors HTTPS 链接。自动拦截 .ckpt/.pt/.bin 等不安全格式，并优先经国内镜像下载。'
                  : 'Supports HuggingFace repo/file URLs, hf-mirror, ModelScope, or direct .safetensors HTTPS links. Blocks unsafe pickle formats (.ckpt/.pt/.bin) and uses China mirrors first with HF fallback.'}
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <div className="flex items-center gap-2">
                <Input
                  value={urlInput}
                  onChange={e => setUrlInput(e.target.value)}
                  placeholder={zh ? 'https://huggingface.co/owner/repo 或 https://.../style.safetensors' : 'https://huggingface.co/owner/repo or https://.../style.safetensors'}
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
                  {resolving ? (zh ? '解析中...' : 'Resolving...') : zh ? '解析链接' : 'Resolve URL'}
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
                    {zh ? '步骤 2：确认权重文件与自动检测参数' : 'Step 2: Confirm Weight File & Auto-Detected Params'}
                  </CardTitle>
                  <div className="flex items-center gap-1.5">
                    <Badge variant="outline">{resolved.platform}</Badge>
                    {resolved.stars_hint && <Badge variant="secondary">{resolved.stars_hint}</Badge>}
                    <Badge variant={resolved.commercial_ok ? 'outline' : 'secondary'}>{resolved.license}</Badge>
                  </div>
                </div>
                <CardDescription className="text-xs font-mono truncate">
                  {resolved.repo} · via {resolved.resolved_via}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-3 text-xs">
                <div>
                  <Label className="text-xs">{zh ? '选择 .safetensors 文件（已优先排序 comfy 版）' : 'Select .safetensors file (ComfyUI variants prioritized)'}</Label>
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
                    <Input value={urlDisplayName} onChange={e => setUrlDisplayName(e.target.value)} className="h-8 text-xs mt-1" />
                  </div>
                  <div>
                    <Label className="text-xs">{zh ? '分类' : 'Category'}</Label>
                    <NativeSelect size="sm" value={urlCategory} onChange={e => setUrlCategory(e.target.value)} className="w-full mt-1">
                      {Object.entries(CATEGORIES).map(([id, label]) => (
                        <option key={id} value={id}>
                          {label[lang]}
                        </option>
                      ))}
                    </NativeSelect>
                  </div>
                  <div>
                    <Label className="text-xs">{zh ? '目标基模 (Family)' : 'Target Base Family'}</Label>
                    <NativeSelect size="sm" value={urlFamily} onChange={e => setUrlFamily(e.target.value)} className="w-full mt-1">
                      <option value="krea2">Krea 2</option>
                      <option value="zimage">Z-Image</option>
                      <option value="moss">MOSS</option>
                    </NativeSelect>
                  </div>
                  <div>
                    <Label className="text-xs">{zh ? '基模变体 (Variant)' : 'Base Variant'}</Label>
                    <NativeSelect size="sm" value={urlVariant} onChange={e => setUrlVariant(e.target.value)} className="w-full mt-1">
                      <option value="default">{zh ? '默认' : 'Default'}</option>
                      <option value="turbo">{zh ? 'Turbo（改用 Z-Image-Turbo，8 步）' : 'Turbo (uses Z-Image-Turbo, 8 steps)'}</option>
                      <option value="raw">raw</option>
                    </NativeSelect>
                  </div>
                  <div>
                    <Label className="text-xs">{zh ? '触发词 (可留空)' : 'Trigger Word (Optional)'}</Label>
                    <Input value={urlTrigger} onChange={e => setUrlTrigger(e.target.value)} className="h-8 text-xs mt-1" />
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

                <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-border">
                  <div className="flex items-center gap-4">
                    <label className="flex items-center gap-1.5">
                      <input type="checkbox" checked={urlFavorite} onChange={e => setUrlFavorite(e.target.checked)} className="accent-primary" />
                      <span>{zh ? '安装后加入 ⭐ 收藏' : 'Add to ⭐ Favorites'}</span>
                    </label>
                    <label className="flex items-center gap-1.5 text-destructive">
                      <input type="checkbox" checked={urlNsfw} onChange={e => setUrlNsfw(e.target.checked)} className="accent-destructive" />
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
                        ? '正在下载并验证 safetensors...'
                        : 'Downloading & auditing...'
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
                    {zh ? '安装并验证完成' : 'Installed & Audited'}: {installedResult.lora.display_name || installedResult.lora.filename}
                  </CardTitle>
                  {renderCompatBadge(installedResult.lora)}
                </div>
                <CardDescription className="text-xs">
                  {zh ? '下载来源：' : 'Source: '}
                  <span className="font-mono">{installedResult.used_source || installedResult.source || 'mirror'}</span> · {installedResult.lora.compat_note}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex items-center gap-2">
                <Button type="button" size="sm" onClick={() => onUseLora(installedResult.lora)}>
                  <Plus className="w-3.5 h-3.5" /> {zh ? '立即加载到工作台' : 'Load to Workbench'}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setSubtab('library');
                    handleQuickTest(installedResult.lora);
                  }}
                >
                  <FlaskConical className="w-3.5 h-3.5" /> {zh ? '立即执行 A/B 快测' : 'Run Quick A/B Test'}
                </Button>
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {/* ==================== SUBTAB 4: BASE MODELS & SHARED STORE ==================== */}
      {subtab === 'models' && (
        <div className="flex flex-col gap-5" data-testid="lora-models-panel">
          <Card size="sm">
            <CardHeader className="flex-row items-center justify-between gap-4">
              <div>
                <CardTitle>{zh ? '4 层共享模型仓 & 12GB VRAM 防护' : '4-Layer Shared Model Store & 12GB VRAM Profile'}</CardTitle>
                <CardDescription>
                  {zh
                    ? `主目录：${state?.models.primary_dir ?? '~/Models/shared'} · 国内镜像优先：${(state?.models.mirrors ?? []).join(' → ')}`
                    : `Primary: ${state?.models.primary_dir ?? '~/Models/shared'} · China Mirrors: ${(state?.models.mirrors ?? []).join(' -> ')}`}
                </CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="outline">
                  {zh ? '显卡' : 'GPU'}: {state?.models.hardware.gpu_name || (zh ? '未检测到' : 'none found')}
                  {state?.models.hardware.vram_mib ? ` (${state.models.hardware.vram_mib} MiB)` : ''}
                </Badge>
                <Badge variant="outline">{zh ? '内存' : 'RAM'}: {state?.models.hardware.ram_gib ?? 0} GiB</Badge>
              </div>
            </CardHeader>
          </Card>

          <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {state?.models.groups.map(grp => (
              <Card key={grp.id} size="sm">
                <CardHeader className="flex-row items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <CardTitle className="text-sm">{zh ? grp.label_zh : grp.label}</CardTitle>
                      {grp.nsfw && <Badge variant="destructive">{zh ? '成人内容，按需下载' : 'Adult content, opt-in'}</Badge>}
                      {grp.reused_count > 0 && (
                        <Badge variant="secondary">
                          {zh ? `已复用 ${grp.reused_count} 个文件` : `Reused ${grp.reused_count}`}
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
                    onClick={() => onDownloadGroup(grp.id)}
                  >
                    {grp.ready ? (zh ? '已就绪' : 'Ready') : zh ? '补齐缺项' : 'Sync Group'}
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

          {(state?.models.not_found_on_hf ?? []).length > 0 && (
            <Card size="sm">
              <CardHeader>
                <CardTitle>{zh ? '视频中未在 HuggingFace 找到的第三方网盘权重（已标记）' : 'Video 3rd-Party Weights Not Found on HuggingFace'}</CardTitle>
                <CardDescription>
                  {zh
                    ? '为确保安全仅信任 HuggingFace / 国内镜像来源；下列网盘专有文件没有可信来源，旁边列出了替代方案'
                    : 'No trusted source; the alternative is listed next to each (or import manually as verified .safetensors)'}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-1.5">
                {state?.models.not_found_on_hf?.map(item => (
                  <div key={item.name} className="flex flex-wrap items-center justify-between gap-2 text-xs px-2.5 py-1.5 rounded bg-muted/40 border border-border">
                    <div className="flex items-center gap-2">
                      <Badge variant="outline">{item.video_ref}</Badge>
                      <span className="font-mono">{item.name}</span>
                    </div>
                    <span className="text-[11px] text-muted-foreground">→ {item.alternative}</span>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </main>
  );
};
