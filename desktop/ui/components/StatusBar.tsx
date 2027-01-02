import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import {
  Cpu,
  HardDrive,
  Loader2,
  Lock,
  RotateCcw,
  Save,
  Search,
  Server,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { INFO_POPOVER_OPEN_EVENT } from '@/components/ui/InfoPopover';
import { PIPELINES, type Lang } from '@/i18n';
import { cn } from '@/lib/utils';
import type { StreamProgress, StudioState } from '@/types';

export interface StatusBarProps {
  lang: Lang;
  state: StudioState;
  runningSince: number | null;
  progress: StreamProgress | null;
  modifiedCount: number;
  styleLocked: boolean;
  onCancelJob?: () => void;
  onOpenFinder: () => void;
  onOpenModels: () => void;
  onSetRemoteEndpoint: (url: string) => Promise<void>;
  onClearStyleLock?: () => void;
}

function localizeStageLabel(raw: string | undefined, lang: Lang): string {
  const label = (raw ?? '').trim();
  if (!label) return lang === 'zh-CN' ? '正在生成' : 'Generating';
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

function computeProgressPercent(progress: StreamProgress | null): number | null {
  if (!progress) return null;
  if (typeof progress.percent === 'number' && Number.isFinite(progress.percent)) {
    return Math.max(0, Math.min(100, Math.round(progress.percent)));
  }
  if (
    typeof progress.step === 'number' &&
    typeof progress.max_steps === 'number' &&
    progress.max_steps > 0
  ) {
    return Math.max(0, Math.min(100, Math.round((progress.step / progress.max_steps) * 100)));
  }
  return null;
}

function formatVramGb(vramMib: number | undefined): string {
  if (!vramMib || vramMib <= 0) return '—';
  const gb = vramMib / 1024;
  return gb >= 10 ? `${Math.round(gb)} GB` : `${gb.toFixed(1)} GB`;
}

function formatVramShort(vramMib: number | undefined): string {
  if (!vramMib || vramMib <= 0) return '';
  const gb = vramMib / 1024;
  return gb >= 10 ? `${Math.round(gb)}G` : `${gb.toFixed(1)}G`;
}

function localizeProfile(profile: string | undefined, lang: Lang): string {
  if (!profile) return '—';
  if (lang !== 'zh-CN') return profile;
  const low = profile.toLowerCase();
  if (low === 'low' || low === 'low_vram' || low === 'lowvram') return '低显存档位';
  if (low === 'medium' || low === 'mid' || low === 'balanced') return '均衡档位';
  if (low === 'high' || low === 'high_vram' || low === 'ultra') return '高显存档位';
  if (low === 'cpu' || low === 'none') return '仅 CPU';
  return profile;
}

export function StatusBar({
  lang,
  state,
  runningSince,
  progress,
  modifiedCount,
  styleLocked,
  onCancelJob,
  onOpenFinder,
  onOpenModels,
  onSetRemoteEndpoint,
  onClearStyleLock,
}: StatusBarProps): React.ReactElement {
  const zh = lang === 'zh-CN';
  const [engineOpen, setEngineOpen] = useState(false);
  const [popoverPos, setPopoverPos] = useState<{ left: number; top: number }>({
    left: -9999,
    top: -9999,
  });
  const [remoteUrl, setRemoteUrl] = useState(state.remote_comfy_url ?? '');
  const [savingEndpoint, setSavingEndpoint] = useState(false);
  const [endpointFeedback, setEndpointFeedback] = useState<{
    kind: 'ok' | 'err';
    text: string;
  } | null>(null);
  const [now, setNow] = useState(() => Date.now());

  const engineRootRef = useRef<HTMLSpanElement | null>(null);
  const engineTriggerRef = useRef<HTMLButtonElement | null>(null);
  const enginePanelRef = useRef<HTMLDivElement | null>(null);
  const enginePanelId = useId();

  useEffect(() => {
    setRemoteUrl(state.remote_comfy_url ?? '');
  }, [state.remote_comfy_url]);

  useEffect(() => {
    if (runningSince === null) return;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [runningSince]);

  useLayoutEffect(() => {
    if (!engineOpen) return;
    const trigger = engineTriggerRef.current;
    const panel = enginePanelRef.current;
    if (!trigger || !panel) return;

    const tr = trigger.getBoundingClientRect();
    const pr = panel.getBoundingClientRect();
    const pad = 12;
    const gap = 6;

    const left = Math.max(pad, Math.min(tr.left, window.innerWidth - pr.width - pad));
    const above = tr.top - pr.height - gap;
    const below = tr.bottom + gap;
    const top =
      above >= pad
        ? above
        : below + pr.height <= window.innerHeight - pad
          ? below
          : Math.max(pad, window.innerHeight - pr.height - pad);

    setPopoverPos({ left, top });
  }, [engineOpen, endpointFeedback, savingEndpoint]);

  useEffect(() => {
    if (!engineOpen) return;

    function onPointerDown(e: MouseEvent) {
      const target = e.target as Node;
      if (
        engineRootRef.current &&
        !engineRootRef.current.contains(target) &&
        (!enginePanelRef.current || !enginePanelRef.current.contains(target))
      ) {
        setEngineOpen(false);
      }
    }

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        setEngineOpen(false);
        engineTriggerRef.current?.focus();
      }
    }

    function onOtherOpen(e: Event) {
      const detail = (e as CustomEvent<string>).detail;
      if (detail !== enginePanelId) setEngineOpen(false);
    }

    function onResize() {
      setEngineOpen(false);
    }

    function onScroll(e: Event) {
      if (enginePanelRef.current?.contains(e.target as Node)) return;
      setEngineOpen(false);
    }

    document.addEventListener('mousedown', onPointerDown, true);
    document.addEventListener('keydown', onKeyDown, true);
    window.addEventListener(INFO_POPOVER_OPEN_EVENT, onOtherOpen);
    window.addEventListener('resize', onResize);
    window.addEventListener('scroll', onScroll, true);

    return () => {
      document.removeEventListener('mousedown', onPointerDown, true);
      document.removeEventListener('keydown', onKeyDown, true);
      window.removeEventListener(INFO_POPOVER_OPEN_EVENT, onOtherOpen);
      window.removeEventListener('resize', onResize);
      window.removeEventListener('scroll', onScroll, true);
    };
  }, [engineOpen, enginePanelId]);

  const isComfyReady = state.comfy_alive && state.backend_effective === 'comfyui';
  const isRemote = Boolean(state.remote_comfy_url?.trim());
  const hw = state.models?.hardware;
  const vramShort = formatVramShort(hw?.vram_mib);

  const engineLabel = isComfyReady
    ? isRemote
      ? zh
        ? '远程 GPU'
        : 'Remote GPU'
      : zh
        ? 'GPU 就绪'
        : 'GPU ready'
    : zh
      ? '演示模式'
      : 'Demo mode';

  function toggleEnginePopover(e: React.MouseEvent) {
    e.stopPropagation();
    const next = !engineOpen;
    setEngineOpen(next);
    setEndpointFeedback(null);
    if (next) {
      window.dispatchEvent(new CustomEvent(INFO_POPOVER_OPEN_EVENT, { detail: enginePanelId }));
    }
  }

  async function handleSaveRemote(e: React.FormEvent) {
    e.preventDefault();
    if (savingEndpoint) return;
    const trimmed = remoteUrl.trim();
    setSavingEndpoint(true);
    setEndpointFeedback(null);
    try {
      await onSetRemoteEndpoint(trimmed);
      setEndpointFeedback({
        kind: 'ok',
        text: trimmed
          ? zh
            ? '已切换远程 ComfyUI 节点'
            : 'Remote ComfyUI endpoint saved'
          : zh
            ? '已切回本地引擎'
            : 'Switched back to local engine',
      });
    } catch {
      setEndpointFeedback({
        kind: 'err',
        text: zh ? '无法连接该地址，请检查端口与服务状态' : 'Failed to connect. Check URL and server status.',
      });
    } finally {
      setSavingEndpoint(false);
    }
  }

  async function handleResetLocal() {
    if (savingEndpoint) return;
    setSavingEndpoint(true);
    setEndpointFeedback(null);
    try {
      await onSetRemoteEndpoint('');
      setRemoteUrl('');
      setEndpointFeedback({
        kind: 'ok',
        text: zh ? '已恢复本地 ComfyUI' : 'Reset to local ComfyUI',
      });
    } catch {
      setEndpointFeedback({
        kind: 'err',
        text: zh ? '切回本地失败，请稍后再试' : 'Failed to reset to local endpoint.',
      });
    } finally {
      setSavingEndpoint(false);
    }
  }

  const pct = computeProgressPercent(progress);
  const elapsedSec =
    runningSince !== null ? Math.max(0, Math.round((now - runningSince) / 1000)) : 0;
  const hasSteps =
    progress !== null &&
    typeof progress.step === 'number' &&
    typeof progress.max_steps === 'number' &&
    progress.max_steps > 0;
  const stageText = localizeStageLabel(progress?.stage_label, lang);

  const styleCount = state.style_count ?? 0;
  const presetCount = state.preset_count ?? 0;
  const loraCount = state.loras?.length ?? 0;

  return (
    <aside
      aria-label={zh ? '底部状态栏' : 'Status bar'}
      data-testid="status-bar"
      className="flex h-7 w-full shrink-0 items-center justify-between gap-2 overflow-hidden border-t border-border bg-muted/75 px-3 text-[11px] text-muted-foreground select-none"
    >
      {/* Left: Engine LED + upward-opening hardware & remote endpoint popover */}
      <div className="flex min-w-0 shrink-0 items-center gap-1.5">
        <span ref={engineRootRef} className="relative inline-flex items-center">
          <button
            ref={engineTriggerRef}
            type="button"
            data-testid="status-engine-btn"
            aria-label={
              zh
                ? `引擎状态：${engineLabel}，点击查看硬件与远程节点设置`
                : `Engine status: ${engineLabel}. Click for hardware and remote endpoint settings`
            }
            aria-expanded={engineOpen}
            aria-controls={engineOpen ? enginePanelId : undefined}
            onClick={toggleEnginePopover}
            className={cn(
              'inline-flex h-5 items-center gap-1.5 rounded px-1.5 text-[11px] leading-none transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
              engineOpen
                ? 'bg-accent text-foreground'
                : 'text-muted-foreground hover:bg-accent/80 hover:text-foreground',
            )}
          >
            <span
              aria-hidden="true"
              className={cn(
                'h-2 w-2 shrink-0 rounded-full',
                isComfyReady
                  ? 'bg-emerald-500 shadow-[0_0_5px_rgba(16,185,129,0.55)]'
                  : 'bg-amber-500',
              )}
            />
            <span className="font-medium text-foreground/90 whitespace-nowrap">{engineLabel}</span>
            {vramShort && (
              <span className="hidden sm:inline text-[10px] font-mono text-muted-foreground whitespace-nowrap">
                {vramShort}
              </span>
            )}
          </button>

          {engineOpen && (
            <div
              ref={enginePanelRef}
              id={enginePanelId}
              role="dialog"
              aria-label={zh ? '引擎与硬件信息' : 'Engine and hardware details'}
              data-testid="status-engine-popover"
              style={{ left: popoverPos.left, top: popoverPos.top }}
              onClick={e => e.stopPropagation()}
              className="fixed z-50 w-80 max-w-[calc(100vw-24px)] rounded-lg border border-border bg-popover p-3 text-xs text-popover-foreground shadow-xl"
            >
              <div className="mb-2.5 flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 font-semibold text-foreground">
                  <span
                    aria-hidden="true"
                    className={cn(
                      'h-2 w-2 shrink-0 rounded-full',
                      isComfyReady ? 'bg-emerald-500' : 'bg-amber-500',
                    )}
                  />
                  <span>{engineLabel}</span>
                </div>
                <Button
                  type="button"
                  size="xs"
                  variant="secondary"
                  onClick={() => {
                    setEngineOpen(false);
                    onOpenModels();
                  }}
                >
                  <HardDrive className="size-3" />
                  {zh ? '管理模型' : 'Models'}
                </Button>
              </div>

              <dl className="m-0 mb-3 grid gap-1.5 rounded-md border border-border/70 bg-muted/40 p-2 text-[11px]">
                <div className="flex items-center justify-between gap-2">
                  <dt className="flex items-center gap-1 text-muted-foreground shrink-0">
                    <Cpu className="size-3" aria-hidden="true" />
                    {zh ? '显卡' : 'GPU'}
                  </dt>
                  <dd
                    className="m-0 min-w-0 truncate font-medium text-foreground"
                    title={hw?.gpu_name || undefined}
                  >
                    {hw?.gpu_name || (zh ? '未检测到独立显卡' : 'None detected')}
                  </dd>
                </div>

                <div className="flex items-center justify-between gap-2">
                  <dt className="text-muted-foreground shrink-0">
                    {zh ? '显存 / 内存' : 'VRAM / RAM'}
                  </dt>
                  <dd className="m-0 font-mono text-foreground">
                    {formatVramGb(hw?.vram_mib)} /{' '}
                    {hw?.ram_gib ? `${Math.round(hw.ram_gib)} GB` : '—'}
                  </dd>
                </div>

                {hw?.recommended_profile && (
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-muted-foreground shrink-0">
                      {zh ? '推荐档位' : 'Profile'}
                    </dt>
                    <dd className="m-0 text-foreground">
                      {localizeProfile(hw.recommended_profile, lang)}
                    </dd>
                  </div>
                )}

                <div className="flex items-center justify-between gap-2">
                  <dt className="flex items-center gap-1 text-muted-foreground shrink-0">
                    <Server className="size-3" aria-hidden="true" />
                    {zh ? '引擎地址' : 'ComfyUI URL'}
                  </dt>
                  <dd
                    className="m-0 min-w-0 truncate font-mono text-[10px] text-foreground"
                    title={state.comfy_url}
                  >
                    {state.comfy_url || '—'}
                  </dd>
                </div>
              </dl>

              <form onSubmit={e => void handleSaveRemote(e)} className="grid gap-1.5">
                <label
                  htmlFor={`${enginePanelId}-remote`}
                  className="text-[11px] font-medium text-foreground"
                >
                  {zh ? '远程 ComfyUI 地址（可选）' : 'Remote ComfyUI URL (optional)'}
                </label>
                <Input
                  id={`${enginePanelId}-remote`}
                  data-testid="status-remote-url-input"
                  value={remoteUrl}
                  onChange={e => setRemoteUrl(e.target.value)}
                  placeholder="http://192.168.1.10:8188"
                  className="h-7 px-2 text-xs font-mono"
                  disabled={savingEndpoint}
                />
                <div className="flex items-center gap-1.5 pt-0.5">
                  <Button
                    type="submit"
                    size="xs"
                    variant="default"
                    disabled={savingEndpoint}
                    data-testid="status-remote-save-btn"
                    className="flex-1"
                  >
                    {savingEndpoint ? (
                      <Loader2 className="size-3 animate-spin" />
                    ) : (
                      <Save className="size-3" />
                    )}
                    {zh ? '保存地址' : 'Save'}
                  </Button>
                  <Button
                    type="button"
                    size="xs"
                    variant="outline"
                    disabled={savingEndpoint || (!isRemote && !remoteUrl.trim())}
                    onClick={() => void handleResetLocal()}
                    data-testid="status-remote-reset-btn"
                  >
                    <RotateCcw className="size-3" />
                    {zh ? '切回本地' : 'Reset to local'}
                  </Button>
                </div>
                {endpointFeedback && (
                  <p
                    role="status"
                    className={cn(
                      'm-0 text-[11px]',
                      endpointFeedback.kind === 'err' ? 'text-destructive' : 'text-emerald-600 dark:text-emerald-400',
                    )}
                  >
                    {endpointFeedback.text}
                  </p>
                )}
              </form>
            </div>
          )}
        </span>
      </div>

      {/* Center: Live progress + cancel when running, calm summary when idle */}
      <div className="flex min-w-0 flex-1 items-center justify-center gap-2 overflow-hidden">
        {runningSince !== null ? (
          <div className="flex min-w-0 items-center gap-2 overflow-hidden">
            <Loader2 className="size-3 shrink-0 animate-spin text-[var(--accent-ink)]" aria-hidden="true" />
            <span
              aria-hidden="true"
              className="hidden sm:inline-flex h-1.5 w-20 md:w-28 shrink-0 overflow-hidden rounded-full bg-border/80"
            >
              <span
                className={cn(
                  'h-full rounded-full bg-primary transition-all duration-300',
                  pct === null && 'w-1/2 animate-pulse',
                )}
                style={pct !== null ? { width: `${Math.max(4, pct)}%` } : undefined}
              />
            </span>
            <span className="min-w-0 truncate text-foreground/90">
              {stageText}
              {hasSteps
                ? zh
                  ? ` · ${progress!.step}/${progress!.max_steps} 步`
                  : ` · ${progress!.step}/${progress!.max_steps}`
                : ''}
              {zh ? ` · ${elapsedSec} 秒` : ` · ${elapsedSec}s`}
            </span>
            {onCancelJob && (
              <button
                type="button"
                data-testid="status-cancel-btn"
                onClick={onCancelJob}
                className="inline-flex h-5 shrink-0 items-center gap-0.5 rounded border border-border bg-card px-1.5 text-[10px] font-medium text-foreground transition-colors hover:bg-destructive/15 hover:text-destructive hover:border-destructive/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer"
              >
                <X className="size-2.5" aria-hidden="true" />
                {zh ? '取消' : 'Cancel'}
              </button>
            )}
          </div>
        ) : (
          <span className="min-w-0 truncate text-[11px] text-muted-foreground">
            {zh
              ? `${styleCount} 画风 · ${presetCount} 预设 · ${loraCount} LoRA`
              : `${styleCount} styles · ${presetCount} presets · ${loraCount} LoRAs`}
          </span>
        )}
      </div>

      {/* Right: Modified count pill, Style Lock pill, Ctrl+K quick-finder */}
      <div className="flex shrink-0 items-center gap-1.5">
        {modifiedCount > 0 && (
          <button
            type="button"
            data-testid="status-modified-pill"
            onClick={onOpenFinder}
            title={
              zh
                ? `已修改 ${modifiedCount} 项高级设置，点击快速定位`
                : `${modifiedCount} modified settings — click to locate`
            }
            className="inline-flex h-5 shrink-0 items-center gap-1 rounded border border-[var(--accent-ink)]/30 bg-[var(--selected)] px-1.5 font-mono text-[10px] font-semibold text-[var(--accent-ink)] transition-colors hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer"
          >
            <SlidersHorizontal className="size-2.5" aria-hidden="true" />
            <span>* {modifiedCount}</span>
          </button>
        )}

        {styleLocked && (
          <span
            data-testid="status-style-lock-pill"
            className="inline-flex h-5 shrink-0 items-center gap-1 rounded border border-[var(--alert-ink)]/30 bg-[var(--alert-fill)] px-1.5 text-[10px] font-medium text-[var(--alert-ink)]"
          >
            <Lock className="size-2.5 shrink-0" aria-hidden="true" />
            <span className="whitespace-nowrap">{zh ? '画风锁定' : 'Style locked'}</span>
            {onClearStyleLock && (
              <button
                type="button"
                data-testid="status-style-lock-clear"
                aria-label={zh ? '解除画风锁定' : 'Clear style lock'}
                title={zh ? '解除画风锁定' : 'Clear style lock'}
                onClick={onClearStyleLock}
                className="ml-0.5 inline-flex size-3.5 items-center justify-center rounded-full hover:bg-black/10 dark:hover:bg-white/15 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring cursor-pointer"
              >
                <X className="size-2.5" aria-hidden="true" />
              </button>
            )}
          </span>
        )}

        <button
          type="button"
          data-testid="status-finder-btn"
          onClick={onOpenFinder}
          title={zh ? '快速查找设置 (Ctrl+K)' : 'Quick-find setting (Ctrl+K)'}
          className="inline-flex h-5 shrink-0 items-center gap-1 rounded px-1.5 text-[11px] text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer"
        >
          <Search className="size-3 shrink-0" aria-hidden="true" />
          <span className="hidden md:inline whitespace-nowrap">{zh ? '查找' : 'Find'}</span>
          <kbd className="rounded border border-border bg-card px-1 py-0 font-mono text-[9px] leading-tight text-foreground/80">
            Ctrl+K
          </kbd>
        </button>
      </div>
    </aside>
  );
}
