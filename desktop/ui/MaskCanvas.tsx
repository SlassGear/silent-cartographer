import React, { useEffect, useRef, useState } from 'react';
import { Brush, Eraser, Trash2, Check } from 'lucide-react';
import { assetUrl } from './types';

interface MaskCanvasProps {
  sourceImagePath: string;
  onSaveMask: (dataUrl: string) => void;
  saveLabel: string;
  clearLabel: string;
}

export const MaskCanvas: React.FC<MaskCanvasProps> = ({
  sourceImagePath,
  onSaveMask,
  saveLabel,
  clearLabel,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [drawing, setDrawing] = useState(false);
  const [brushSize, setBrushSize] = useState(28);
  const [erasing, setErasing] = useState(false);
  const [dims, setDims] = useState({ w: 512, h: 512 });

  useEffect(() => {
    const img = new Image();
    img.onload = () => {
      const scale = Math.min(1, 640 / Math.max(img.width, img.height));
      setDims({ w: Math.round(img.width * scale), h: Math.round(img.height * scale) });
    };
    img.src = assetUrl(sourceImagePath);
  }, [sourceImagePath]);

  const paintAt = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * canvas.width;
    const y = ((e.clientY - rect.top) / rect.height) * canvas.height;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.save();
    ctx.globalCompositeOperation = erasing ? 'destination-out' : 'source-over';
    ctx.fillStyle = 'rgba(255, 85, 85, 0.72)';
    ctx.beginPath();
    ctx.arc(x, y, brushSize / 2, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  };

  const handleClear = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    canvas.getContext('2d')?.clearRect(0, 0, canvas.width, canvas.height);
  };

  const handleExport = () => {
    const srcCanvas = canvasRef.current;
    if (!srcCanvas) return;
    // Export pure binary white-on-black mask PNG for ComfyUI LoadImage/ref_boost_mask
    const out = document.createElement('canvas');
    out.width = srcCanvas.width;
    out.height = srcCanvas.height;
    const octx = out.getContext('2d');
    const sctx = srcCanvas.getContext('2d');
    if (!octx || !sctx) return;
    const sdata = sctx.getImageData(0, 0, srcCanvas.width, srcCanvas.height);
    const odata = octx.createImageData(out.width, out.height);
    for (let i = 0; i < sdata.data.length; i += 4) {
      const masked = sdata.data[i + 3] > 20 ? 255 : 0;
      odata.data[i] = masked;
      odata.data[i + 1] = masked;
      odata.data[i + 2] = masked;
      odata.data[i + 3] = 255;
    }
    octx.putImageData(odata, 0, 0);
    onSaveMask(out.toDataURL('image/png'));
  };

  return (
    <div className="flex flex-col items-center gap-3 w-full">
      <div className="flex items-center gap-2 bg-[#141925] border border-slate-800 rounded-lg px-3 py-1.5 text-xs">
        <button
          type="button"
          onClick={() => setErasing(false)}
          className={`flex items-center gap-1 px-2 py-1 rounded ${!erasing ? 'bg-amber-500 text-slate-950 font-semibold' : 'text-slate-300 hover:bg-slate-800'}`}
        >
          <Brush className="w-3.5 h-3.5" /> Brush
        </button>
        <button
          type="button"
          onClick={() => setErasing(true)}
          className={`flex items-center gap-1 px-2 py-1 rounded ${erasing ? 'bg-amber-500 text-slate-950 font-semibold' : 'text-slate-300 hover:bg-slate-800'}`}
        >
          <Eraser className="w-3.5 h-3.5" /> Erase
        </button>
        <label className="flex items-center gap-1.5 text-slate-300 ml-2">
          Size {brushSize}px
          <input
            type="range"
            min={8}
            max={96}
            value={brushSize}
            onChange={e => setBrushSize(Number(e.target.value))}
            className="w-24 accent-amber-500"
          />
        </label>
        <button
          type="button"
          onClick={handleClear}
          className="flex items-center gap-1 px-2 py-1 rounded text-slate-300 hover:bg-slate-800 ml-2"
        >
          <Trash2 className="w-3.5 h-3.5" /> {clearLabel}
        </button>
        <button
          type="button"
          onClick={handleExport}
          data-testid="apply-mask-btn"
          className="flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-500 text-slate-950 font-semibold hover:bg-emerald-400"
        >
          <Check className="w-3.5 h-3.5" /> {saveLabel}
        </button>
      </div>
      <div className="relative rounded-lg overflow-hidden border border-slate-700 shadow-lg" style={{ width: dims.w, height: dims.h }}>
        <img
          src={assetUrl(sourceImagePath)}
          alt="Mask Base"
          className="w-full h-full object-contain pointer-events-none select-none"
        />
        <canvas
          ref={canvasRef}
          width={dims.w}
          height={dims.h}
          data-testid="mask-canvas"
          onPointerDown={e => {
            setDrawing(true);
            paintAt(e);
          }}
          onPointerMove={e => drawing && paintAt(e)}
          onPointerUp={() => setDrawing(false)}
          onPointerLeave={() => setDrawing(false)}
          className="absolute inset-0 w-full h-full cursor-crosshair"
        />
      </div>
    </div>
  );
};
