import React, { useEffect, useRef, useState } from 'react';
import { Brush, Contrast, Eraser, Trash2, Undo2, ZoomIn } from 'lucide-react';
import type { Translate } from '@/components/advanced-settings';
import { Button } from '@/components/ui/button';
import { startPointerDrag } from './lib/pointer-drag';
import { assetUrl } from './types';

const LONGEST_SIDE = 1024;
const UNDO_STEPS = 20;

interface MaskCanvasProps {
  t: Translate;
  imagePath: string;
  /** Area painted earlier, white on black. */
  initial: string | null;
  /** A stroke started or ended. */
  onStroke: (active: boolean) => void;
  /** The area after a stroke, an undo or a clear; null when nothing is painted. */
  onChange: (dataUrl: string | null) => void;
}

/** Give it a `key` tied to the picture: an area painted on one picture must not carry over to another. */
export function MaskCanvas({ t, imagePath, initial, onStroke, onChange }: MaskCanvasProps) {
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const history = useRef<ImageData[]>([]);
  const [undoable, setUndoable] = useState(0);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const [brush, setBrush] = useState(48);
  const [feather, setFeather] = useState(0);
  const [zoom, setZoom] = useState<1 | 2>(1);
  const [erasing, setErasing] = useState(false);
  const [painted, setPainted] = useState(Boolean(initial));
  const [pointer, setPointer] = useState<{ x: number; y: number } | null>(null);

  const isZh = t('mask.brush') === '涂抹';

  useEffect(() => {
    const img = new Image();
    img.onload = () => {
      const scale = Math.min(1, LONGEST_SIDE / Math.max(img.width, img.height));
      setSize({ w: Math.max(1, Math.round(img.width * scale)), h: Math.max(1, Math.round(img.height * scale)) });
    };
    img.src = assetUrl(imagePath);
  }, [imagePath]);

  useEffect(() => {
    if (!size || !initial) return;
    const img = new Image();
    img.onload = () => {
      const ctx = canvas.current?.getContext('2d');
      if (!ctx) return;
      ctx.drawImage(img, 0, 0, size.w, size.h);
      const data = ctx.getImageData(0, 0, size.w, size.h);
      for (let i = 0; i < data.data.length; i += 4) {
        const v = data.data[i];
        data.data.set(v > 4 ? [220, 38, 38, v] : [0, 0, 0, 0], i);
      }
      ctx.putImageData(data, 0, 0);
    };
    img.src = initial;
    // Only what was there when the canvas opened; later changes come from this canvas itself.
  }, [size]);

  const letGo = useRef(() => {});
  useEffect(() => () => letGo.current(), []);

  const context = () => canvas.current!.getContext('2d', { willReadFrequently: true })!;
  const read = () => context().getImageData(0, 0, size!.w, size!.h);

  const publish = () => {
    const data = read();
    let any = false;
    for (let i = 0; i < data.data.length; i += 4) {
      const alpha = data.data[i + 3];
      if (alpha > 12) {
        any = true;
        const v = alpha >= 245 ? 255 : alpha;
        data.data.set([v, v, v, 255], i);
      } else {
        data.data.set([0, 0, 0, 255], i);
      }
    }
    setPainted(any);
    if (!any) return onChange(null);
    const out = document.createElement('canvas');
    out.width = size!.w;
    out.height = size!.h;
    out.getContext('2d')!.putImageData(data, 0, 0);
    onChange(out.toDataURL('image/png'));
  };

  const remember = (before: ImageData) => {
    history.current = [...history.current, before].slice(-UNDO_STEPS);
    setUndoable(history.current.length);
  };

  const at = (clientX: number, clientY: number) => {
    const rect = canvas.current!.getBoundingClientRect();
    return { x: ((clientX - rect.left) / rect.width) * size!.w, y: ((clientY - rect.top) / rect.height) * size!.h };
  };

  const stroke = (e: React.PointerEvent) => {
    if (e.button !== 0) return;
    const before = read();
    const ctx = context();
    let last = at(e.clientX, e.clientY);
    const lineTo = (next: { x: number; y: number }) => {
      ctx.save();
      ctx.globalCompositeOperation = erasing ? 'destination-out' : 'source-over';
      ctx.strokeStyle = 'rgb(220, 38, 38)';
      ctx.lineWidth = brush;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      if (feather > 0) {
        ctx.shadowBlur = feather;
        ctx.shadowColor = erasing ? 'rgba(0, 0, 0, 1)' : 'rgb(220, 38, 38)';
      }
      ctx.beginPath();
      ctx.moveTo(last.x, last.y);
      ctx.lineTo(next.x, next.y);
      ctx.stroke();
      ctx.restore();
      last = next;
    };
    lineTo(last);
    onStroke(true);
    letGo.current = startPointerDrag(e, {
      move: ev => lineTo(at(ev.clientX, ev.clientY)),
      commit: () => {
        onStroke(false);
        remember(before);
        publish();
      },
      cancel: () => {
        onStroke(false);
        ctx.putImageData(before, 0, 0);
      },
    });
  };

  const undo = () => {
    const before = history.current.pop();
    if (!before) return;
    setUndoable(history.current.length);
    context().putImageData(before, 0, 0);
    publish();
  };

  const clear = () => {
    remember(read());
    context().clearRect(0, 0, size!.w, size!.h);
    publish();
  };

  const invert = () => {
    if (!size) return;
    const before = read();
    remember(before);
    const next = context().createImageData(size.w, size.h);
    for (let i = 0; i < before.data.length; i += 4) {
      const inv = 255 - before.data[i + 3];
      next.data.set(inv > 12 ? [220, 38, 38, inv] : [0, 0, 0, 0], i);
    }
    context().putImageData(next, 0, 0);
    publish();
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && e.target.closest('input, textarea, select, [role=dialog]');
      if (typing || !(e.ctrlKey || e.metaKey) || e.shiftKey || e.key.toLowerCase() !== 'z') return;
      e.preventDefault();
      undo();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  return (
    <div className="mask-editor">
      <div className="mask-tools">
        <Button size="xs" variant={erasing ? 'ghost' : 'secondary'} aria-pressed={!erasing} onClick={() => setErasing(false)}>
          <Brush /> {t('mask.brush')}
        </Button>
        <Button size="xs" variant={erasing ? 'secondary' : 'ghost'} aria-pressed={erasing} onClick={() => setErasing(true)} data-testid="mask-erase">
          <Eraser /> {t('mask.erase')}
        </Button>
        <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
          {t('mask.size')}
          <input type="range" min={8} max={200} value={brush} onChange={e => setBrush(Number(e.target.value))} className="w-20 accent-primary" />
        </label>
        <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
          {isZh ? '羽化' : 'Feather'}
          <input
            type="range"
            min={0}
            max={40}
            value={feather}
            onChange={e => setFeather(Number(e.target.value))}
            data-testid="mask-feather"
            className="w-20 accent-primary"
          />
          <span className="tabular-nums w-6 text-[11px]">{feather}</span>
        </label>
        <Button
          size="xs"
          variant="ghost"
          disabled={!size}
          onClick={invert}
          data-testid="mask-invert"
          title={isZh ? '反转涂抹遮罩' : 'Invert mask'}
        >
          <Contrast /> {isZh ? '反转' : 'Invert'}
        </Button>
        <Button
          size="xs"
          variant={zoom === 2 ? 'secondary' : 'ghost'}
          aria-pressed={zoom === 2}
          onClick={() => setZoom(z => (z === 1 ? 2 : 1))}
          data-testid="mask-zoom"
          title={isZh ? '切换 1× / 2× 缩放以便精细涂抹五官与手部' : 'Toggle 1× / 2× zoom for fine detail painting'}
        >
          <ZoomIn /> {zoom}×
        </Button>
        <Button size="xs" variant="ghost" disabled={undoable === 0} onClick={undo} title="Ctrl+Z" data-testid="mask-undo">
          <Undo2 /> {t('mask.undo')}
        </Button>
        <Button size="xs" variant="ghost" disabled={!painted} onClick={clear} data-testid="mask-clear">
          <Trash2 /> {t('mask.clear')}
        </Button>
      </div>
      <p className="setting-hint text-center">{t('mask.hint')}</p>
      <div
        className={`mask-viewport ${zoom === 2 ? 'overflow-auto' : ''}`}
        style={zoom === 2 ? { placeItems: 'start center' } : undefined}
      >
        {size && (
          <div
            className="mask-frame checker-bg"
            style={
              {
                '--ar': size.w / size.h,
                ...(zoom === 2
                  ? {
                      width: `calc(min(100cqw, (100cqh - 12px) * ${size.w / size.h}) * 2)`,
                      maxWidth: 'none',
                      flexShrink: 0,
                    }
                  : {}),
              } as React.CSSProperties
            }
          >
            <img src={assetUrl(imagePath)} alt="" draggable={false} />
            <canvas
              ref={canvas}
              width={size.w}
              height={size.h}
              aria-label={t('mask.canvas')}
              data-painted={painted || undefined}
              data-testid="mask-canvas"
              onPointerDown={stroke}
              onPointerMove={e => setPointer(at(e.clientX, e.clientY))}
              onPointerLeave={() => setPointer(null)}
            />
            {pointer && (
              <i
                className="mask-pointer"
                style={{
                  left: `${(pointer.x / size.w) * 100}%`,
                  top: `${(pointer.y / size.h) * 100}%`,
                  width: `${(brush / size.w) * 100}%`,
                  ...(feather > 0 ? { borderStyle: 'dashed', boxShadow: `0 0 ${Math.min(12, feather / 2)}px #ffffff` } : {}),
                }}
              />
            )}
          </div>
        )}
      </div>
    </div>
  );
}
