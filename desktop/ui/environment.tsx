import { Environment, EnvironmentPage, bytes, type Bridge, type Feature, type Progress, type Text } from '@slassgear/libkakunouko-react';
import { useEffect, useMemo, useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { reasonOf, type Lang } from './i18n';
import type { StudioState } from './types';

let calls = 0;

const bridge: Bridge = {
  async call(method, params = {}, { progress, signal } = {}) {
    const id = ++calls;
    const cancel = () => window.studio.kitCancel(id);
    signal?.addEventListener('abort', cancel, { once: true });
    try {
      const answer = await window.studio.kit(id, method, params, (step: Progress) => progress?.(step));
      if (answer.problem) throw answer.problem;
      return answer.result;
    } finally {
      signal?.removeEventListener('abort', cancel);
    }
  },
  chooseFolder: () => window.studio.choose('directory'),
  chooseFile: () => window.studio.choose('model'),
  saveFile: name => window.studio.saveAs({ defaultPath: name }),
  release: () => window.studio.call('kit.release'),
};

const RUNTIME: Feature = {
  id: 'runtime',
  title: { 'zh-CN': '绘图引擎', en: 'Drawing engine' },
  note: {
    'zh-CN': 'ComfyUI 与 PyTorch。已经在运行自己的 ComfyUI 时不需要',
    en: 'ComfyUI with PyTorch. Not needed while your own ComfyUI is running',
  },
};

let environment: Environment | null = null;

/** One for the whole window: a download goes on while the user is on another page. */
export function environmentOf(state: StudioState): Environment {
  environment ??= new Environment(bridge, [
    RUNTIME,
    ...state.models.groups.map(g => ({
      id: g.id,
      title: { 'zh-CN': g.label_zh, en: g.label },
      note: g.nsfw ? { 'zh-CN': '成人内容，按需下载', en: 'Adult content, opt-in' } : undefined,
    })),
  ]);
  return environment;
}

const APPS = { 'silent-cartographer': 'The Silent Cartographer', 'rift-frame': 'Rift Frame', 'shot-rail': 'Shot Rail', 'tape-deck': 'Tape Deck' };

export function ModelsPage({ state, lang, busy, onChanged }: { state: StudioState; lang: Lang; busy: boolean; onChanged: () => Promise<void> }) {
  const zh = lang === 'zh-CN';
  const env = environmentOf(state);
  const names = useMemo(() => {
    const rows: Record<string, Text> = {
      'comfy-runtime-cu130': { 'zh-CN': 'Python 与 PyTorch（多个 SG 工具共用）', en: 'Python and PyTorch, shared by SG tools' },
      'silent-cartographer-comfy': { 'zh-CN': 'ComfyUI 与节点', en: 'ComfyUI and nodes' },
    };
    for (const model of state.models.groups.flatMap(g => g.models)) {
      const zhSuffix = model.commercial_ok
        ? ''
        : model.outputs_commercial_ok
          ? '，生成图可商用·权重非商用'
          : '，不可商用';
      const enSuffix = model.commercial_ok
        ? ''
        : model.outputs_commercial_ok
          ? ', commercial outputs OK · NC weights'
          : ', no commercial use';
      rows[model.id] = {
        'zh-CN': `${model.filename}（${model.license}${zhSuffix}）`,
        en: `${model.filename} (${model.license}${enSuffix})`,
      };
    }
    return rows;
  }, [state.models.groups]);
  const hardware = state.models.hardware;

  return (
    <div className="mx-auto w-full max-w-3xl flex flex-col gap-6" data-testid="lora-models-panel">
      <div className="flex flex-wrap gap-2">
        <Badge variant="outline">
          {zh ? '显卡' : 'GPU'}: {hardware.gpu_name || (zh ? '未检测到' : 'none found')}
          {hardware.vram_mib ? ` (${hardware.vram_mib} MiB)` : ''}
        </Badge>
        <Badge variant="outline">
          {zh ? '内存' : 'RAM'}: {hardware.ram_gib} GiB
        </Badge>
      </div>
      <EnvironmentPage env={env} locale={lang} names={names} apps={APPS} logs={state.logs} />
      <DataFolder zh={zh} lang={lang} busy={busy} onChanged={onChanged} />
      {state.models.not_found_on_hf.length > 0 && (
        <Card size="sm">
          <CardHeader>
            <CardTitle>{zh ? '没有可信来源的第三方权重' : 'Third-party weights without a trusted source'}</CardTitle>
            <CardDescription>{zh ? '旁边是替代方案，也可以自己导入 .safetensors 文件' : 'The alternative is listed next to each, or import a .safetensors file yourself'}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-1.5">
            {state.models.not_found_on_hf.map(item => (
              <div key={item.name} className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-mono">{item.name}</span>
                <span className="text-muted-foreground">→ {item.alternative}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

interface DataLocation { path: string; free: number; fixed: boolean; left?: string; left_kind?: '' | 'copied' | 'changed' }

function DataFolder({ zh, lang, busy, onChanged }: { zh: boolean; lang: Lang; busy: boolean; onChanged: () => Promise<void> }) {
  const [place, setPlace] = useState<DataLocation | null>(null);
  const [target, setTarget] = useState('');
  const [moving, setMoving] = useState(false);
  const [problem, setProblem] = useState('');
  useEffect(() => {
    void window.studio.call<DataLocation>('data.get').then(setPlace, () => undefined);
  }, []);
  if (!place) return null;

  const move = async () => {
    setMoving(true);
    setProblem('');
    try {
      const moved = await window.studio.call<DataLocation>('data.move', { path: target });
      setPlace(moved);
      setTarget('');
      await onChanged();
    } catch (error) {
      setProblem(reasonOf(error, lang));
    } finally {
      setMoving(false);
    }
  };

  return (
    <Card size="sm" data-testid="data-folder">
      <CardHeader>
        <CardTitle>{zh ? '项目与图片的位置' : 'Folder for projects and pictures'}</CardTitle>
        <CardDescription className="break-all">
          {place.path} · {zh ? '剩余' : 'free'} {bytes(place.free)}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-2 text-xs">
        {place.left && (
          <p className="break-all">{place.left_kind === 'changed' ? (zh ? '上次搬移留下了这个文件夹，里面有新文件夹没有的文件。先看一遍，把需要的复制出来，再删除它：' : 'An earlier move left this folder behind, and it has files that are not in the new one. Look through it and copy what you need before you delete it: ') : zh ? '上次搬移留下了这个文件夹。确认项目都在以后，可以自行删除它：' : 'An earlier move left this folder behind. Check that all your projects are here; then you can delete it yourself: '}{place.left}</p>
        )}
        {place.fixed ? (
          <p className="text-muted-foreground">{zh ? '由启动参数或环境变量指定' : 'Set by a start option or environment variable'}</p>
        ) : target ? (
          <>
            <p className="break-all">
              {zh ? '搬到：' : 'Move to: '}
              {target}
            </p>
            <p className="text-muted-foreground">
              {zh
                ? '全部项目和软件自带 ComfyUI 里保存的内容会复制过去，核对后再删除原处的。该文件夹里已有本软件的项目时，直接使用它们，原处的不动。'
                : 'All projects, and what you saved in the app’s ComfyUI, are copied and checked before the old ones are deleted. If the folder already holds projects of this app, those are used and the old ones stay.'}
            </p>
            <div className="flex gap-2">
              <Button size="sm" disabled={busy || moving} onClick={() => void move()} data-testid="data-folder-apply">
                {moving ? (zh ? '正在搬移…' : 'Moving…') : zh ? '确定' : 'Apply'}
              </Button>
              <Button size="sm" variant="ghost" disabled={moving} onClick={() => setTarget('')}>
                {zh ? '取消' : 'Cancel'}
              </Button>
            </div>
          </>
        ) : (
          <Button
            size="sm"
            variant="outline"
            disabled={busy}
            data-testid="data-folder-change"
            onClick={async () => {
              setProblem('');
              setTarget((await window.studio.choose('directory')) ?? '');
            }}
          >
            {zh ? '更改' : 'Change'}
          </Button>
        )}
        {problem && <p role="alert" className="text-destructive break-words">{problem}</p>}
      </CardContent>
    </Card>
  );
}
