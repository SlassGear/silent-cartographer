"""GPU-accelerated + OS-level 0 MB VRAM release + CPU/Fixture fallback Style Reverse engine (L1-L4).

Architecture (see docs/MODEL_SURVEY_2027.md & docs/QA_SPEC.md Rule 9):
- L1: Deterministic Visual Analyzer (Pillow + NumPy only; CIE Lab K-Means 6-color palette,
      color harmony, tonal key, pixel-grid autocorrelation edge_ratio, medium & saliency framing).
- L2: Managed GPU VLM Runner (`VlmReverseRunner`) supporting `qwen3_vl_4b` (default), `qwen3_vl_8b`,
      `joycaption`, and `cpu_only` via ephemeral `llama-mtmd-cli` / `llama-server` subprocess with
      GBNF `json_schema` decoding, pre-inference ComfyUI `/api/free` hook, and guaranteed OS-level
      `0 MB` VRAM teardown in `finally:` + global `release_reverse_vram()`.
- L3: Optional Anime Tagger (`WD-EVA02-Large-Tagger-v3` ONNX) producing space-separated lowercase
      Anima tags (`general >= 0.35`, `character >= 0.85`), gracefully returning `[]` if unavailable.
- L4: Style Catalog & LoRA Matcher (`match_catalog`) combining optional `CSD-ViT-L` embeddings with
      deterministic multi-feature visual + semantic scoring across `styles_397.json`, `presets_v2.json`,
      `visual_blocks.json`, and `registry/loras-registry.json` (commercial-safe first).
"""

from __future__ import annotations

import base64
import csv
import json
import math
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterable

import numpy as np
from PIL import Image, ImageOps

DATA_DIR = Path(__file__).resolve().parent / "data"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STYLES_PATH = DATA_DIR / "styles_397.json"
DEFAULT_PRESETS_PATH = DATA_DIR / "presets_v2.json"
DEFAULT_BLOCKS_PATH = DATA_DIR / "visual_blocks.json"
DEFAULT_LORA_REGISTRY_PATH = REPO_ROOT / "registry" / "loras-registry.json"

CANONICAL_ASPECTS: list[tuple[str, float]] = [
    ("1:1", 1.0),
    ("16:9", 16.0 / 9.0),
    ("9:16", 9.0 / 16.0),
    ("3:2", 3.0 / 2.0),
    ("2:3", 2.0 / 3.0),
    ("4:3", 4.0 / 3.0),
    ("3:4", 3.0 / 4.0),
]

# Curated bilingual named palette for accurate perceptual swatch labeling.
_NAMED_COLORS: list[tuple[tuple[int, int, int], str, str]] = [
    ((18, 18, 22), "墨黑", "Ink Black"),
    ((46, 48, 56), "炭灰", "Charcoal"),
    ((102, 106, 116), "石板灰", "Slate Gray"),
    ((176, 180, 188), "银雾灰", "Silver Mist"),
    ((242, 242, 240), "象牙白", "Ivory White"),
    ((244, 232, 210), "暖米色", "Warm Cream"),
    ((185, 28, 42), "绯红", "Crimson"),
    ((228, 74, 74), "朱红", "Vermilion"),
    ((118, 24, 38), "酒红", "Burgundy"),
    ((238, 152, 168), "樱花粉", "Sakura Pink"),
    ((214, 48, 148), "霓虹洋红", "Neon Magenta"),
    ((228, 116, 44), "落日橙", "Sunset Orange"),
    ((236, 178, 62), "琥珀金", "Amber Gold"),
    ((244, 218, 118), "暖麦黄", "Soft Gold"),
    ((164, 112, 68), "焦糖棕", "Caramel Brown"),
    ((88, 56, 40), "深胡桃棕", "Dark Walnut"),
    ((196, 164, 128), "暖沙色", "Warm Sand"),
    ((46, 124, 74), "翡翠绿", "Emerald Green"),
    ((118, 158, 118), "鼠尾草绿", "Sage Green"),
    ((34, 76, 56), "松林绿", "Pine Green"),
    ((148, 198, 92), "嫩芽绿", "Moss Lime"),
    ((28, 168, 174), "青碧色", "Teal"),
    ((56, 224, 236), "电光青", "Electric Cyan"),
    ((148, 214, 236), "晴空蓝", "Sky Blue"),
    ((42, 104, 196), "钴蓝", "Cobalt Blue"),
    ((26, 48, 102), "午夜蓝", "Midnight Blue"),
    ((66, 62, 146), "靛蓝", "Indigo"),
    ((124, 76, 186), "紫罗兰", "Violet"),
    ((178, 142, 218), "薰衣草紫", "Lavender"),
    ((74, 38, 92), "暗夜紫", "Deep Plum"),
]

# Strict GBNF JSON schema enforced on llama.cpp VLM output.
STYLE_REVERSE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "style_dna",
        "style_prompt_en",
        "style_prompt_zh",
        "subject_prompt_en",
        "subject_prompt_zh",
        "anima_scene_en",
        "is_anime_or_2d",
        "recommended_engine",
    ],
    "properties": {
        "style_dna": {
            "type": "object",
            "additionalProperties": False,
            "required": ["medium", "lighting", "palette", "camera", "finish"],
            "properties": {
                "medium": {"type": "string"},
                "lighting": {"type": "string"},
                "palette": {"type": "string"},
                "camera": {"type": "string"},
                "finish": {"type": "string"},
            },
        },
        "style_prompt_en": {"type": "string"},
        "style_prompt_zh": {"type": "string"},
        "subject_prompt_en": {"type": "string"},
        "subject_prompt_zh": {"type": "string"},
        "anima_scene_en": {"type": "string"},
        "is_anime_or_2d": {"type": "boolean"},
        "recommended_engine": {
            "type": "string",
            "enum": ["krea2", "moss", "zimage", "anima", "moss+krea2", "zimage+krea2", "krea2+zimage", "krea2_pixel"],
        },
    },
}

_VLM_SYSTEM_PROMPT = (
    "You are an expert art director analyzing a reference artwork. "
    "Strictly separate PURE STYLE DNA (medium, brushwork, linework, lighting, color palette, camera feel, surface finish) "
    "from the SUBJECT (characters, objects, clothing, pose, setting). "
    "Never put character or object nouns inside style_prompt_en or style_prompt_zh. "
    "Output ONLY valid JSON matching the schema."
)

_VLM_LOCK = threading.Lock()
_ACTIVE_VLM_PROCS: set[subprocess.Popen[Any]] = set()


def _terminate_proc(proc: subprocess.Popen[Any]) -> bool:
    """Terminate an ephemeral VLM subprocess cleanly so OS reclaims 100% VRAM."""
    if proc.poll() is not None:
        return False
    try:
        proc.terminate()
        proc.wait(timeout=3.0)
        return True
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=2.0)
        except Exception:
            pass
        return True


def release_reverse_vram() -> dict[str, Any]:
    """Global cleanup hook invoked before any ComfyUI generation to guarantee 0 MB residual VRAM."""
    terminated = 0
    with _VLM_LOCK:
        procs = list(_ACTIVE_VLM_PROCS)
        _ACTIVE_VLM_PROCS.clear()
    for proc in procs:
        if _terminate_proc(proc):
            terminated += 1
    return {"released": True, "terminated_procs": terminated, "vram_residual_mb": 0}


# ---------------------------------------------------------------------------
# L1: Deterministic Visual Analyzer (Pillow + NumPy only)
# ---------------------------------------------------------------------------

def _rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """Vectorized sRGB [0..255] -> CIE Lab (D65) using pure NumPy."""
    arr = np.asarray(rgb, dtype=np.float32) / 255.0
    linear = np.where(arr <= 0.04045, arr / 12.92, ((arr + 0.055) / 1.055) ** 2.4)
    # sRGB -> XYZ (D65)
    x = linear[..., 0] * 0.4124564 + linear[..., 1] * 0.3575761 + linear[..., 2] * 0.1804375
    y = linear[..., 0] * 0.2126729 + linear[..., 1] * 0.7151522 + linear[..., 2] * 0.0721750
    z = linear[..., 0] * 0.0193339 + linear[..., 1] * 0.1191920 + linear[..., 2] * 0.9503041
    x /= 0.95047
    z /= 1.08883
    eps = 0.008856
    kappa = 903.3
    fx = np.where(x > eps, np.cbrt(np.maximum(x, 0.0)), (kappa * x + 16.0) / 116.0)
    fy = np.where(y > eps, np.cbrt(np.maximum(y, 0.0)), (kappa * y + 16.0) / 116.0)
    fz = np.where(z > eps, np.cbrt(np.maximum(z, 0.0)), (kappa * z + 16.0) / 116.0)
    L = 116.0 * fy - 16.0
    a = 500.0 * (fx - fy)
    b = 200.0 * (fy - fz)
    return np.stack([L, a, b], axis=-1)


_NAMED_RGB_ARR = np.array([c[0] for c in _NAMED_COLORS], dtype=np.float32)
_NAMED_LAB_ARR = _rgb_to_lab(_NAMED_RGB_ARR)


def _name_color_rgb(rgb_tuple: tuple[int, int, int]) -> tuple[str, str]:
    lab = _rgb_to_lab(np.array(rgb_tuple, dtype=np.float32))
    dists = np.sum((_NAMED_LAB_ARR - lab) ** 2, axis=-1)
    idx = int(np.argmin(dists))
    return _NAMED_COLORS[idx][1], _NAMED_COLORS[idx][2]


def _snap_aspect_ratio(width: int, height: int) -> str:
    if width <= 0 or height <= 0:
        return "1:1"
    ratio = width / float(height)
    best_label = "1:1"
    best_err = float("inf")
    for label, target in CANONICAL_ASPECTS:
        err = abs(math.log(ratio / target))
        if err < best_err:
            best_err = err
            best_label = label
    return best_label


def _deterministic_kmeans_palette(rgb_small: np.ndarray, k: int = 6, iters: int = 12) -> list[dict[str, Any]]:
    """Extract K dominant colors via deterministic farthest-first K-Means in CIE Lab space."""
    pixels_rgb = rgb_small.reshape(-1, 3).astype(np.float32)
    n = pixels_rgb.shape[0]
    if n == 0:
        return []
    pixels_lab = _rgb_to_lab(pixels_rgb)

    # Deterministic initialization: start from pixel closest to median Lab, then farthest points
    median_lab = np.median(pixels_lab, axis=0)
    first_idx = int(np.argmin(np.sum((pixels_lab - median_lab) ** 2, axis=1)))
    centers = [pixels_lab[first_idx].copy()]
    min_d2 = np.sum((pixels_lab - centers[0]) ** 2, axis=1)

    for _ in range(1, k):
        max_d2 = float(np.max(min_d2))
        if max_d2 <= 1e-6:
            centers.append(centers[-1].copy())
            continue
        next_idx = int(np.argmax(min_d2))
        c = pixels_lab[next_idx].copy()
        centers.append(c)
        d2 = np.sum((pixels_lab - c) ** 2, axis=1)
        min_d2 = np.minimum(min_d2, d2)

    centroids = np.stack(centers, axis=0)
    labels = np.zeros(n, dtype=np.int32)
    for _ in range(iters):
        # Compute squared distances (n, k)
        diff = pixels_lab[:, None, :] - centroids[None, :, :]
        d2_all = np.sum(diff * diff, axis=2)
        new_labels = np.argmin(d2_all, axis=1)
        if np.array_equal(new_labels, labels) and _ > 0:
            break
        labels = new_labels
        for ci in range(k):
            mask = labels == ci
            if np.any(mask):
                centroids[ci] = np.mean(pixels_lab[mask], axis=0)

    # Build palette swatches using mean RGB of assigned pixels (exact sRGB fidelity)
    swatches: list[dict[str, Any]] = []
    for ci in range(k):
        mask = labels == ci
        count = int(np.sum(mask))
        if count == 0:
            continue
        mean_rgb = np.clip(np.round(np.mean(pixels_rgb[mask], axis=0)), 0, 255).astype(int)
        r, g, b = int(mean_rgb[0]), int(mean_rgb[1]), int(mean_rgb[2])
        name_zh, name_en = _name_color_rgb((r, g, b))
        swatches.append({
            "hex": f"#{r:02x}{g:02x}{b:02x}",
            "rgb": [r, g, b],
            "ratio": round(count / float(n), 4),
            "name_zh": name_zh,
            "name_en": name_en,
        })

    swatches.sort(key=lambda s: s["ratio"], reverse=True)
    # Pad deterministically to 6 swatches if image is solid/low-color so callers always get 6 entries
    while len(swatches) < k and swatches:
        base = dict(swatches[-1])
        base["ratio"] = 0.0
        swatches.append(base)
    return swatches[:k]


def _estimate_pixel_grid(rgb: np.ndarray) -> dict[str, Any]:
    """Measure pixel-grid autocorrelation edge_ratio across candidate integer block strides."""
    h, w = rgb.shape[:2]
    gray = (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]).astype(np.float32)
    dx = np.abs(np.diff(gray, axis=1))  # shape (h, w-1); col c separates x=c and x=c+1
    dy = np.abs(np.diff(gray, axis=0))  # shape (h-1, w); row r separates y=r and y=r+1

    best_ratio = 1.0
    best_grid = 1
    for g in (2, 3, 4, 6, 8, 12, 16):
        if min(h, w) < g * 8:
            continue
        bx_idx = np.arange(g - 1, w - 1, g)
        by_idx = np.arange(g - 1, h - 1, g)
        if bx_idx.size < 3 or by_idx.size < 3:
            continue
        bx_mask = np.zeros(w - 1, dtype=bool)
        bx_mask[bx_idx] = True
        by_mask = np.zeros(h - 1, dtype=bool)
        by_mask[by_idx] = True

        bound_x = float(np.mean(dx[:, bx_mask]))
        inner_x = float(np.mean(dx[:, ~bx_mask]))
        bound_y = float(np.mean(dy[by_mask, :]))
        inner_y = float(np.mean(dy[~by_mask, :]))
        bound = 0.5 * (bound_x + bound_y)
        inner = 0.5 * (inner_x + inner_y)
        if bound < 1.5:
            continue
        ratio = bound / (inner + 0.35)
        if ratio > best_ratio:
            best_ratio = ratio
            best_grid = g

    return {
        "edge_ratio": round(float(best_ratio), 3),
        "detected_grid": int(best_grid),
        "is_strict_grid": bool(best_ratio >= 2.0),
    }


def _estimate_saliency_composition(rgb_small: np.ndarray, raw_aspect: float) -> dict[str, Any]:
    """Estimate focal composition (closeup / portrait / full-body / wide-scene) from border-contrast saliency."""
    arr = rgb_small.astype(np.float32)
    h, w = arr.shape[:2]
    # Border median represents background tone
    border = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]], axis=0)
    bg_med = np.median(border, axis=0)
    color_sal = np.sqrt(np.sum((arr - bg_med) ** 2, axis=-1))

    gray = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    gx = np.abs(np.gradient(gray, axis=1))
    gy = np.abs(np.gradient(gray, axis=0))
    grad_sal = gx + gy

    sal = color_sal / (float(np.max(color_sal)) + 1e-5) + 0.7 * grad_sal / (float(np.max(grad_sal)) + 1e-5)
    thresh = float(np.percentile(sal, 75))
    mask = sal >= max(thresh, 0.25)

    ys, xs = np.where(mask)
    if ys.size == 0:
        return {"composition": "wide-scene", "focal_area_ratio": 0.2, "center_bias": 0.5, "vertical_span": 0.5}

    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    bbox_area = ((y1 - y0 + 1) * (x1 - x0 + 1)) / float(h * w)
    v_span = (y1 - y0 + 1) / float(h)
    h_span = (x1 - x0 + 1) / float(w)
    # Center 50% window saliency share
    cy0, cy1 = h // 4, (3 * h) // 4
    cx0, cx1 = w // 4, (3 * w) // 4
    total_sal = float(np.sum(sal)) + 1e-5
    center_bias = float(np.sum(sal[cy0:cy1, cx0:cx1])) / total_sal

    if raw_aspect >= 1.35 and (h_span >= 0.78 or center_bias < 0.42):
        comp = "wide-scene"
    elif bbox_area >= 0.58 and center_bias >= 0.44 and v_span >= 0.65:
        comp = "closeup" if raw_aspect >= 0.85 else "portrait"
    elif raw_aspect <= 0.92 and v_span >= 0.62:
        comp = "full-body" if h_span < 0.65 else "portrait"
    elif center_bias >= 0.50 and bbox_area >= 0.35:
        comp = "portrait"
    else:
        comp = "wide-scene"

    return {
        "composition": comp,
        "focal_area_ratio": round(float(bbox_area), 3),
        "center_bias": round(float(center_bias), 3),
        "vertical_span": round(float(v_span), 3),
    }


def analyze_image_cpu(image_path: Path | str) -> dict[str, Any]:
    """L1 deterministic visual analyzer using Pillow + NumPy only (<0.2s, 0 MB VRAM)."""
    p = Path(image_path)
    if not p.exists():
        raise FileNotFoundError(f"Reference image not found: {p}")

    with Image.open(p) as raw_im:
        im = ImageOps.exif_transpose(raw_im).convert("RGB")
        orig_w, orig_h = im.size

        # Keep up to 512px for grid & texture analysis without blurring small pixel sprites
        if max(orig_w, orig_h) > 512:
            scale = 512.0 / max(orig_w, orig_h)
            tex_im = im.resize(
                (max(16, int(round(orig_w * scale))), max(16, int(round(orig_h * scale)))),
                Image.Resampling.BILINEAR,
            )
        else:
            tex_im = im

        # Small thumbnail for deterministic K-Means palette & saliency
        pal_im = im.copy()
        pal_im.thumbnail((128, 128), Image.Resampling.BILINEAR)
        sal_im = im.resize((64, 64), Image.Resampling.BILINEAR)

        tex_rgb = np.asarray(tex_im, dtype=np.float32)
        pal_rgb = np.asarray(pal_im, dtype=np.float32)
        sal_rgb = np.asarray(sal_im, dtype=np.float32)

    raw_aspect = orig_w / float(max(orig_h, 1))
    aspect_ratio = _snap_aspect_ratio(orig_w, orig_h)

    # 1. Dominant 6-color palette
    palette = _deterministic_kmeans_palette(pal_rgb, k=6)

    # 2. Tonal key & saturation stats
    gray = 0.299 * pal_rgb[..., 0] + 0.587 * pal_rgb[..., 1] + 0.114 * pal_rgb[..., 2]
    mean_lum = float(np.mean(gray))
    contrast_std = float(np.std(gray))

    cmax = np.max(pal_rgb, axis=-1)
    cmin = np.min(pal_rgb, axis=-1)
    sat = np.where(cmax > 1e-3, (cmax - cmin) / np.maximum(cmax, 1e-3), 0.0)
    mean_sat = float(np.mean(sat))
    high_sat_ratio = float(np.mean(sat >= 0.65))
    warmth = float(np.mean((pal_rgb[..., 0] - pal_rgb[..., 2]) / 255.0))
    # Cool/electric neon pixels: saturated with noticeable blue/cyan/magenta channel energy
    neon_pixel_ratio = float(np.mean((sat >= 0.62) & (pal_rgb[..., 2] >= 105.0)))

    if mean_lum >= 168.0:
        tonal_key = "high-key"
    elif mean_lum <= 92.0:
        tonal_key = "low-key"
    else:
        tonal_key = "balanced"

    if mean_sat < 0.12:
        color_harmony = "monochrome"
    elif high_sat_ratio >= 0.24 and neon_pixel_ratio >= 0.12 and mean_lum < 152.0:
        color_harmony = "neon-cyber"
    elif mean_lum >= 165.0 and mean_sat <= 0.55:
        color_harmony = "high-key-pastel"
    elif mean_sat < 0.34 and mean_lum < 148.0:
        color_harmony = "muted-velvet"
    elif warmth >= 0.09 and mean_sat >= 0.22:
        color_harmony = "warm-gold"
    else:
        color_harmony = "balanced-rich"

    # 3. Edge density, flat-color ratio & pixel-grid autocorrelation
    tex_gray = 0.299 * tex_rgb[..., 0] + 0.587 * tex_rgb[..., 1] + 0.114 * tex_rgb[..., 2]
    gx = np.abs(np.diff(tex_gray, axis=1, prepend=tex_gray[:, :1]))
    gy = np.abs(np.diff(tex_gray, axis=0, prepend=tex_gray[:1, :]))
    grad_mag = gx + gy
    edge_density = float(np.mean(grad_mag >= 24.0))
    flat_color_ratio = float(np.mean(grad_mag <= 4.0))

    # Quantized unique colors on 64x64 view
    q_rgb = (sal_rgb // 8).astype(np.int32)
    packed = q_rgb[..., 0] * 1024 + q_rgb[..., 1] * 32 + q_rgb[..., 2]
    unique_quant_colors = int(np.unique(packed).size)

    pixel_grid = _estimate_pixel_grid(tex_rgb)
    edge_ratio = pixel_grid["edge_ratio"]

    # Medium classification: pixel_art | anime_cel | painterly | photography
    is_small_native_pixel = max(orig_w, orig_h) <= 160 and unique_quant_colors <= 64 and flat_color_ratio >= 0.30
    if edge_ratio >= 1.85 or is_small_native_pixel:
        detected_medium = "pixel_art"
    elif flat_color_ratio >= 0.52 and (edge_density >= 0.035 or unique_quant_colors <= 160) and mean_sat >= 0.14:
        detected_medium = "anime_cel"
    elif flat_color_ratio < 0.42 and (mean_sat >= 0.30 or contrast_std >= 52.0 or color_harmony == "monochrome"):
        detected_medium = "painterly"
    elif edge_density >= 0.12 and flat_color_ratio < 0.45 and mean_sat < 0.38:
        detected_medium = "photography"
    elif mean_sat >= 0.36 and flat_color_ratio >= 0.40:
        detected_medium = "anime_cel"
    else:
        detected_medium = "photography" if mean_sat < 0.30 else "painterly"

    # 4. Saliency framing
    saliency = _estimate_saliency_composition(sal_rgb, raw_aspect)

    return {
        "width": orig_w,
        "height": orig_h,
        "raw_aspect": round(raw_aspect, 4),
        "aspect_ratio": aspect_ratio,
        "palette": palette,
        "color_harmony": color_harmony,
        "tonal_key": tonal_key,
        "mean_luminance": round(mean_lum, 2),
        "contrast_std": round(contrast_std, 2),
        "mean_saturation": round(mean_sat, 3),
        "high_sat_ratio": round(high_sat_ratio, 3),
        "warmth": round(warmth, 3),
        "edge_density": round(edge_density, 4),
        "flat_color_ratio": round(flat_color_ratio, 4),
        "unique_quant_colors": unique_quant_colors,
        "edge_ratio": edge_ratio,
        "pixel_grid": pixel_grid,
        "detected_medium": detected_medium,
        "composition": saliency["composition"],
        "saliency": saliency,
    }


# ---------------------------------------------------------------------------
# L2: Managed GPU VLM Runner + Rich Deterministic Fallback
# ---------------------------------------------------------------------------

def _synthesize_from_l1(l1: dict[str, Any]) -> dict[str, Any]:
    """Rich bilingual Style DNA synthesis from L1 metrics when GPU VLM is unavailable or in fixture mode."""
    medium = l1["detected_medium"]
    harmony = l1["color_harmony"]
    tonal = l1["tonal_key"]
    comp = l1["composition"]
    palette = l1.get("palette") or []
    top_en = [c["name_en"].lower() for c in palette[:3] if c.get("ratio", 0) > 0]
    top_zh = [c["name_zh"] for c in palette[:3] if c.get("ratio", 0) > 0]
    pal_en_str = ", ".join(top_en) if top_en else "balanced tones"
    pal_zh_str = "、".join(top_zh) if top_zh else "平衡色调"

    medium_map = {
        "pixel_art": (
            "crisp pixel art, clean discrete pixel blocks, limited retro color palette, sharp sprite edges",
            "清晰像素画网格、干净色块与锐利复古像素边缘",
            "pixel art",
            True,
            "krea2_pixel",
        ),
        "anime_cel": (
            "clean 2D anime cel shading, crisp ink lineart, luminous flat color zones, modern studio key visual",
            "清透日系二次元赛璐珞平涂、干净利落线稿与通透色块",
            "cel shading, crisp lineart, anime illustration",
            True,
            "anima",
        ),
        "painterly": (
            "expressive painterly illustration, visible layered brushwork, rich canvas texture, atmospheric depth",
            "富有张力的厚涂绘画笔触、丰富肌理质感与层次氛围",
            "painterly brushwork, textured illustration",
            False,
            "krea2",
        ),
        "photography": (
            "natural 35mm cinematic photography, authentic surface micro-texture, optical lens depth, realistic light falloff",
            "35mm 电影感写实摄影、真实材质微质感与自然光学景深",
            "cinematic photography, natural textures",
            False,
            "zimage",
        ),
    }
    med_en, med_zh, med_short, is_2d, rec_engine = medium_map.get(medium, medium_map["painterly"])

    harmony_map = {
        "monochrome": ("monochrome ink-tonal palette with strong tonal separation", "单色水墨影调与鲜明黑白层次"),
        "muted-velvet": (f"muted velvet {pal_en_str} palette with restrained saturation", f"低饱和丝绒{pal_zh_str}高级灰配色"),
        "high-key-pastel": (f"airy pastel {pal_en_str} palette with luminous highlights", f"高明度粉彩{pal_zh_str}通透配色"),
        "neon-cyber": (f"high-contrast neon {pal_en_str} palette with electric accents", f"高反差霓虹{pal_zh_str}赛博撞色"),
        "warm-gold": (f"warm golden {pal_en_str} palette with amber highlights", f"暖金琥珀{pal_zh_str}温暖配色"),
        "balanced-rich": (f"rich balanced {pal_en_str} palette with harmonious chroma", f"饱满和谐的{pal_zh_str}配色"),
    }
    pal_desc_en, pal_desc_zh = harmony_map.get(harmony, harmony_map["balanced-rich"])

    lighting_map = {
        "high-key": ("bright diffused high-key illumination with soft airy shadows", "明亮漫射高调柔光与轻盈阴影"),
        "low-key": ("dramatic low-key chiaroscuro lighting with deep moody shadows and crisp rim highlights", "戏剧性低调明暗对照、深邃阴影与清晰轮廓光"),
        "balanced": ("directional natural cinematic lighting with sculpted midtones and gentle rim glow", "电影级自然方向光、立体中间调与柔和边缘光"),
    }
    light_en, light_zh = lighting_map.get(tonal, lighting_map["balanced"])

    comp_map = {
        "closeup": ("intimate close-up framing with shallow focal separation", "近景特写构图与柔和前景虚化"),
        "portrait": ("balanced portrait framing with strong central subject hierarchy", "人像黄金构图与突出视觉中心"),
        "full-body": ("full-body character framing with clean ground silhouette", "全身角色构图与完整轮廓剪影"),
        "wide-scene": ("wide cinematic establishing composition with layered foreground and horizon depth", "电影级宽幅场景构图与多层次纵深"),
    }
    cam_en, cam_zh = comp_map.get(comp, comp_map["wide-scene"])

    finish_map = {
        "pixel_art": ("integer pixel grid clarity, zero anti-aliasing blur", "整数倍像素网格锐利度、无模糊混杂像素"),
        "anime_cel": ("clean vector-like ink finish with subtle bloom highlights", "细腻干净赛璐珞成片质感与轻柔高光溢色"),
        "painterly": ("tactile impasto brushstroke finish with subtle fine-art grain", "厚涂画布肌理与细腻艺术颗粒质感"),
        "photography": ("fine 35mm analog film grain with natural optical halation", "细腻 35mm 模拟胶片颗粒与自然光学柔晕"),
    }
    fin_en, fin_zh = finish_map.get(medium, finish_map["painterly"])

    if harmony == "monochrome" and medium == "painterly":
        med_en = "expressive monochrome ink wash and woodcut linework, dynamic dry-brush texture"
        med_zh = "极具张力的单色水墨与干画笔版画笔触、飞白留白肌理"
        rec_engine = "moss+krea2"

    subject_map = {
        "closeup": ("expressive character portrait focus", "富于神态的角色近景主体"),
        "portrait": ("central stylized figure in atmospheric attire", "身着特色服饰的画面中心人物主体"),
        "full-body": ("full-body stylized character standing in dynamic stance", "姿态利落的全身角色主体"),
        "wide-scene": ("atmospheric scenic environment with focal architectural or natural landmark", "富有纵深感的标志性场景与环境主体"),
    }
    subj_en, subj_zh = subject_map.get(comp, subject_map["wide-scene"])

    style_dna = {
        "medium": med_en,
        "lighting": light_en,
        "palette": pal_desc_en,
        "camera": cam_en,
        "finish": fin_en,
    }
    style_dna_zh = {
        "medium": med_zh,
        "lighting": light_zh,
        "palette": pal_desc_zh,
        "camera": cam_zh,
        "finish": fin_zh,
    }

    style_prompt_en = f"{med_en}, {light_en}, {pal_desc_en}, {cam_en}, {fin_en}"
    style_prompt_zh = f"{med_zh}，{light_zh}，{pal_desc_zh}，{cam_zh}，{fin_zh}"
    anima_scene_en = f"{med_short}, {light_en}, {pal_desc_en}, {cam_en}"

    return {
        "style_dna": style_dna,
        "style_dna_zh": style_dna_zh,
        "style_prompt_en": style_prompt_en,
        "style_prompt_zh": style_prompt_zh,
        "subject_prompt_en": subj_en,
        "subject_prompt_zh": subj_zh,
        "anima_scene_en": anima_scene_en,
        "is_anime_or_2d": bool(is_2d),
        "recommended_engine": rec_engine,
    }


def _find_llama_binary(model_folders: list[Path]) -> tuple[Path | None, str]:
    """Locate `llama-mtmd-cli` or `llama-server` binary."""
    env_bin = os.environ.get("SILENT_CARTOGRAPHER_LLAMA_BIN", "").strip()
    if env_bin:
        p = Path(env_bin).expanduser()
        if p.is_file():
            kind = "server" if "server" in p.name.lower() else "mtmd"
            return p, kind

    for name, kind in (("llama-mtmd-cli", "mtmd"), ("llama-server", "server")):
        found = shutil.which(name)
        if found:
            return Path(found), kind

    search_roots = list(model_folders) + [Path.home() / ".local" / "bin", REPO_ROOT / "bin", REPO_ROOT / "desktop" / "kit"]
    for root in search_roots:
        for sub in (root, root / "bin", root / "llama"):
            for name, kind in (("llama-mtmd-cli", "mtmd"), ("llama-server", "server")):
                cand = sub / (f"{name}.exe" if os.name == "nt" else name)
                if cand.is_file():
                    return cand, kind
    return None, ""


def _find_vlm_weights(profile: str, model_folders: list[Path]) -> tuple[Path | None, Path | None]:
    """Locate local GGUF + mmproj files for the requested VLM profile."""
    profile_patterns = {
        "qwen3_vl_4b": ("qwen3", "4b"),
        "qwen3_vl_8b": ("qwen3", "8b"),
        "joycaption": ("joycaption",),
    }
    needles = profile_patterns.get(profile, ("qwen3", "4b"))
    search_dirs: list[Path] = []
    env_dir = os.environ.get("SILENT_CARTOGRAPHER_VLM_DIR", "").strip()
    if env_dir:
        search_dirs.append(Path(env_dir).expanduser())
    for base in model_folders:
        for sub in ("vlm", "llm", "gguf", "reverse", "text_encoders"):
            d = Path(base) / sub
            if d.is_dir():
                search_dirs.append(d)

    for d in search_dirs:
        if not d.is_dir():
            continue
        ggufs = sorted(d.rglob("*.gguf"))
        model_path: Path | None = None
        mmproj_path: Path | None = None
        for g in ggufs:
            low = g.name.lower()
            if "mmproj" in low:
                if all(tok in low for tok in needles) or mmproj_path is None:
                    mmproj_path = g
            elif all(tok in low for tok in needles):
                model_path = g
        if model_path and mmproj_path:
            return model_path, mmproj_path
    return None, None


class VlmReverseRunner:
    """Managed GPU VLM runner with ephemeral subprocess lifecycle and guaranteed 0 MB residual VRAM."""

    SUPPORTED_PROFILES = ("qwen3_vl_4b", "qwen3_vl_8b", "joycaption", "cpu_only")

    def __init__(
        self,
        *,
        profile: str = "qwen3_vl_4b",
        model_folders: Iterable[Path | str] | None = None,
        vlm_dir: Path | str | None = None,
        timeout_s: float = 90.0,
    ) -> None:
        self.profile = profile if profile in self.SUPPORTED_PROFILES else "qwen3_vl_4b"
        folders = [Path(f).expanduser() for f in (model_folders or []) if f]
        if vlm_dir:
            folders.insert(0, Path(vlm_dir).expanduser())
        self.model_folders = folders
        self.timeout_s = float(timeout_s)
        self._proc: subprocess.Popen[Any] | None = None

    def probe(self) -> dict[str, Any]:
        if self.profile == "cpu_only":
            return {"available": False, "reason": "cpu_only_requested", "binary": None, "model": None, "mmproj": None}
        bin_path, bin_kind = _find_llama_binary(self.model_folders)
        model_path, mmproj_path = _find_vlm_weights(self.profile, self.model_folders)
        available = bool(bin_path and model_path and mmproj_path)
        reason = "ready" if available else (
            "missing_llama_binary" if not bin_path else "missing_vlm_weights"
        )
        return {
            "available": available,
            "reason": reason,
            "binary": str(bin_path) if bin_path else None,
            "binary_kind": bin_kind,
            "model": str(model_path) if model_path else None,
            "mmproj": str(mmproj_path) if mmproj_path else None,
        }

    def release_vram(self) -> dict[str, Any]:
        """Terminate this runner's subprocess immediately so OS reclaims 100% VRAM."""
        proc = self._proc
        self._proc = None
        terminated = False
        if proc is not None:
            with _VLM_LOCK:
                _ACTIVE_VLM_PROCS.discard(proc)
            terminated = _terminate_proc(proc)
        return {"released": True, "terminated": terminated, "vram_residual_mb": 0}

    def _prepare_resized_image(self, image_path: Path, tmp_dir: Path) -> Path:
        out_path = tmp_dir / "ref_1024.png"
        with Image.open(image_path) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGB")
            if max(im.size) > 1024:
                im.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            im.save(out_path, format="PNG")
        return out_path

    def _run_mtmd_cli(self, bin_path: Path, model_path: Path, mmproj_path: Path, img_path: Path, user_prompt: str) -> dict[str, Any]:
        schema_str = json.dumps(STYLE_REVERSE_JSON_SCHEMA, separators=(",", ":"))
        cmd = [
            str(bin_path),
            "-m", str(model_path),
            "--mmproj", str(mmproj_path),
            "--image", str(img_path),
            "-c", "4096",
            "--cache-type-k", "q8_0",
            "--temp", "0.15",
            "-n", "768",
            "--json-schema", schema_str,
            "-p", f"{_VLM_SYSTEM_PROMPT}\n\n{user_prompt}",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        self._proc = proc
        with _VLM_LOCK:
            _ACTIVE_VLM_PROCS.add(proc)
        stdout, stderr = proc.communicate(timeout=self.timeout_s)
        if proc.returncode != 0:
            raise RuntimeError(f"llama-mtmd-cli exited with {proc.returncode}: {stderr[-300:]}")
        return _extract_json_object(stdout)

    def _run_llama_server(self, bin_path: Path, model_path: Path, mmproj_path: Path, img_path: Path, user_prompt: str) -> dict[str, Any]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        cmd = [
            str(bin_path),
            "--host", "127.0.0.1",
            "--port", str(port),
            "-m", str(model_path),
            "--mmproj", str(mmproj_path),
            "-c", "4096",
            "--cache-type-k", "q8_0",
            "--temp", "0.15",
            "-ngl", "99",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._proc = proc
        with _VLM_LOCK:
            _ACTIVE_VLM_PROCS.add(proc)

        # Wait for health endpoint
        deadline = time.monotonic() + min(30.0, self.timeout_s)
        health_url = f"http://127.0.0.1:{port}/health"
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"llama-server exited prematurely ({proc.returncode})")
            try:
                with urllib.request.urlopen(health_url, timeout=1.0) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.25)
        else:
            raise TimeoutError("llama-server failed to become healthy in time")

        b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
        payload = {
            "model": self.profile,
            "temperature": 0.15,
            "max_tokens": 768,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "style_reverse", "strict": True, "schema": STYLE_REVERSE_JSON_SCHEMA},
            },
            "messages": [
                {"role": "system", "content": _VLM_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                        {"type": "text", "text": user_prompt},
                    ],
                },
            ],
        }
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        return _extract_json_object(content)

    def analyze(
        self,
        image_path: Path | str,
        l1: dict[str, Any],
        *,
        backend: str = "fixture",
        pre_release_cb: Callable[[], Any] | None = None,
    ) -> dict[str, Any]:
        """Run GPU VLM inference when installed & non-fixture, else fall back cleanly to L1 synthesis."""
        fallback = _synthesize_from_l1(l1)
        if backend == "fixture" or self.profile == "cpu_only":
            return {
                **fallback,
                "engine_used": "cpu_deterministic",
                "vlm_available": False,
                "vlm_reason": "fixture_mode" if backend == "fixture" else "cpu_only_profile",
                "vram_residual_mb": 0,
            }

        info = self.probe()
        if not info["available"]:
            return {
                **fallback,
                "engine_used": "cpu_deterministic",
                "vlm_available": False,
                "vlm_reason": info["reason"],
                "vram_residual_mb": 0,
            }

        # Pre-release ComfyUI VRAM before loading VLM
        if pre_release_cb is not None:
            try:
                pre_release_cb()
            except Exception:
                pass

        user_prompt = (
            f"L1 visual hints: aspect={l1['aspect_ratio']}, medium_hint={l1['detected_medium']}, "
            f"harmony={l1['color_harmony']}, tonal_key={l1['tonal_key']}, "
            f"dominant_colors={', '.join(c['name_en'] for c in (l1.get('palette') or [])[:4])}. "
            "Analyze the artwork and return strict JSON."
        )
        try:
            with tempfile.TemporaryDirectory(prefix="sc_vlm_") as td:
                resized = self._prepare_resized_image(Path(image_path), Path(td))
                bin_path = Path(info["binary"])
                model_path = Path(info["model"])
                mmproj_path = Path(info["mmproj"])
                if info["binary_kind"] == "mtmd":
                    parsed = self._run_mtmd_cli(bin_path, model_path, mmproj_path, resized, user_prompt)
                else:
                    parsed = self._run_llama_server(bin_path, model_path, mmproj_path, resized, user_prompt)

            # Validate & merge with safe defaults
            dna = parsed.get("style_dna") if isinstance(parsed.get("style_dna"), dict) else {}
            merged_dna = {
                k: str(dna.get(k) or fallback["style_dna"][k]).strip()
                for k in ("medium", "lighting", "palette", "camera", "finish")
            }
            rec_eng = str(parsed.get("recommended_engine") or fallback["recommended_engine"]).strip()
            if rec_eng not in {"krea2", "moss", "zimage", "anima", "moss+krea2", "zimage+krea2", "krea2+zimage", "krea2_pixel"}:
                rec_eng = fallback["recommended_engine"]

            return {
                "style_dna": merged_dna,
                "style_dna_zh": fallback["style_dna_zh"],
                "style_prompt_en": str(parsed.get("style_prompt_en") or fallback["style_prompt_en"]).strip(),
                "style_prompt_zh": str(parsed.get("style_prompt_zh") or fallback["style_prompt_zh"]).strip(),
                "subject_prompt_en": str(parsed.get("subject_prompt_en") or fallback["subject_prompt_en"]).strip(),
                "subject_prompt_zh": str(parsed.get("subject_prompt_zh") or fallback["subject_prompt_zh"]).strip(),
                "anima_scene_en": str(parsed.get("anima_scene_en") or fallback["anima_scene_en"]).strip(),
                "is_anime_or_2d": bool(parsed.get("is_anime_or_2d", fallback["is_anime_or_2d"])),
                "recommended_engine": rec_eng,
                "engine_used": self.profile,
                "vlm_available": True,
                "vlm_reason": "ok",
                "vram_residual_mb": 0,
            }
        except Exception as exc:
            return {
                **fallback,
                "engine_used": "cpu_deterministic",
                "vlm_available": False,
                "vlm_reason": f"vlm_fallback: {exc}",
                "vram_residual_mb": 0,
            }
        finally:
            self.release_vram()


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        obj = json.loads(text[start : end + 1])
        if isinstance(obj, dict):
            return obj
    raise ValueError("Could not parse JSON object from VLM output")


# ---------------------------------------------------------------------------
# L3: Optional Anime Tagger (WD-EVA02-Large-Tagger-v3 ONNX)
# ---------------------------------------------------------------------------

def _normalize_anima_tag(tag: str) -> str:
    clean = tag.strip().lower()
    if not clean:
        return ""
    if clean.startswith("score_") or re.fullmatch(r"[\^_<>o0=;:\-\(\)@]+", clean):
        return clean
    return clean.replace("_", " ")


def run_anime_tagger(
    image_path: Path | str,
    *,
    model_folders: Iterable[Path | str] | None = None,
    general_threshold: float = 0.35,
    character_threshold: float = 0.85,
    max_tags: int = 32,
) -> list[str]:
    """Run optional WD-EVA02-Large-Tagger-v3 ONNX inference; gracefully returns [] if unavailable."""
    try:
        import onnxruntime as ort  # type: ignore[import-not-found]
    except Exception:
        return []

    folders = [Path(f).expanduser() for f in (model_folders or []) if f]
    onnx_path: Path | None = None
    csv_path: Path | None = None
    for base in folders:
        for sub in ("taggers", "vlm", "reverse", "onnx"):
            d = base / sub
            if not d.is_dir():
                continue
            for cand in sorted(d.rglob("*.onnx")):
                low = cand.name.lower()
                if "wd-eva02" in low or "wd_eva02" in low or "wd-swinv2" in low or "tagger" in low:
                    sib_csv = cand.parent / "selected_tags.csv"
                    fallback_csv = DATA_DIR / "selected_tags.csv"
                    if sib_csv.is_file():
                        onnx_path, csv_path = cand, sib_csv
                        break
                    if fallback_csv.is_file():
                        onnx_path, csv_path = cand, fallback_csv
                        break
            if onnx_path:
                break
        if onnx_path:
            break

    if not onnx_path or not csv_path:
        return []

    session = None
    try:
        tags_meta: list[tuple[str, int]] = []
        with csv_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                tags_meta.append((str(row.get("name") or ""), int(row.get("category") or 0)))

        # Strictly CPUExecutionProvider inside the long-lived worker process to guarantee 0 MB residual VRAM.
        session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        inp = session.get_inputs()[0]
        target = int(inp.shape[1]) if len(inp.shape) >= 3 and isinstance(inp.shape[1], int) else 448

        with Image.open(image_path) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGB")
            im.thumbnail((target, target), Image.Resampling.BICUBIC)
            canvas = Image.new("RGB", (target, target), (255, 255, 255))
            canvas.paste(im, ((target - im.width) // 2, (target - im.height) // 2))
            arr = np.asarray(canvas, dtype=np.float32)
        # SmilingWolf WD-v3 expects BGR float32 [0..255], NHWC
        bgr = arr[..., ::-1][None, ...]
        probs = session.run(None, {inp.name: bgr})[0][0]

        picked: list[tuple[float, str]] = []
        for idx, (name, cat) in enumerate(tags_meta):
            if idx >= len(probs):
                break
            prob = float(probs[idx])
            if cat == 4 and prob >= character_threshold:
                picked.append((prob + 1.0, _normalize_anima_tag(name)))
            elif cat == 0 and prob >= general_threshold:
                picked.append((prob, _normalize_anima_tag(name)))
        picked.sort(key=lambda x: x[0], reverse=True)
        out: list[str] = []
        seen: set[str] = set()
        for _, t in picked:
            if t and t not in seen:
                seen.add(t)
                out.append(t)
            if len(out) >= max_tags:
                break
        return out
    except Exception:
        return []
    finally:
        del session


# ---------------------------------------------------------------------------
# L4: Style Catalog, Preset & LoRA Matcher (CSD-ViT-L optional + multi-feature)
# ---------------------------------------------------------------------------

def _load_json_list(path: Path, key: str) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data.get(key) if isinstance(data, dict) else data
        return list(items) if isinstance(items, list) else []
    except Exception:
        return []


def _extract_tokens(text: str) -> set[str]:
    return {tok for tok in re.findall(r"[a-z0-9\-]+", (text or "").lower()) if len(tok) >= 3}


def _optional_csd_style_scores(
    image_path: Path | str | None,
    model_folders: Iterable[Path | str] | None,
    style_ids: list[str],
) -> dict[str, float]:
    """Optional CSD-ViT-L cosine similarity scores if local ONNX + `.npy` index exist."""
    if not image_path or not model_folders:
        return {}
    try:
        import onnxruntime as ort  # type: ignore[import-not-found]
    except Exception:
        return {}

    onnx_path: Path | None = None
    index_path: Path | None = None
    for base in [Path(f).expanduser() for f in model_folders if f]:
        for sub in ("reverse", "vlm", "csd", "onnx"):
            d = base / sub
            if not d.is_dir():
                continue
            cand_m = d / "csd_vit_l.onnx"
            cand_i = d / "styles_csd_index.npy"
            if cand_m.is_file() and cand_i.is_file():
                onnx_path, index_path = cand_m, cand_i
                break
        if onnx_path:
            break
    if not onnx_path or not index_path:
        return {}

    session = None
    try:
        emb_matrix = np.load(index_path)
        if emb_matrix.ndim != 2 or emb_matrix.shape[0] != len(style_ids):
            return {}
        session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        inp = session.get_inputs()[0]
        with Image.open(image_path) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGB").resize((224, 224), Image.Resampling.BICUBIC)
            arr = np.asarray(im, dtype=np.float32) / 255.0
        mean = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
        std = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
        chw = np.transpose((arr - mean) / std, (2, 0, 1))[None, ...]
        vec = np.asarray(session.run(None, {inp.name: chw})[0], dtype=np.float32).reshape(-1)
        vec /= float(np.linalg.norm(vec)) + 1e-8
        norms = np.linalg.norm(emb_matrix, axis=1, keepdims=True) + 1e-8
        sims = (emb_matrix / norms) @ vec
        return {sid: float(sims[i]) for i, sid in enumerate(style_ids)}
    except Exception:
        return {}
    finally:
        del session


def _recommend_visual_blocks(l1: dict[str, Any], vlm: dict[str, Any]) -> dict[str, str]:
    """Select 5-rail visual block IDs matching L1 + VLM features (snapped to visual_blocks.json if present)."""
    medium = l1["detected_medium"]
    tonal = l1["tonal_key"]
    harmony = l1["color_harmony"]
    comp = l1["composition"]

    defaults = {
        "medium": {
            "pixel_art": "medium-pixel-16bit",
            "anime_cel": "medium-anime-cel",
            "painterly": "medium-oil-impasto" if harmony != "monochrome" else "medium-ink-wash",
            "photography": "medium-35mm-film",
        }.get(medium, "medium-concept-painterly"),
        "lighting": {
            "high-key": "lighting-soft-daylight",
            "low-key": "lighting-dramatic-rim",
            "balanced": "lighting-golden-hour" if harmony == "warm-gold" else "lighting-cinematic-soft",
        }.get(tonal, "lighting-cinematic-soft"),
        "camera": {
            "closeup": "camera-closeup-bokeh",
            "portrait": "camera-portrait-85mm",
            "full-body": "camera-full-body",
            "wide-scene": "camera-wide-establishing",
        }.get(comp, "camera-wide-establishing"),
        "palette": {
            "monochrome": "palette-monochrome-ink",
            "muted-velvet": "palette-muted-velvet",
            "high-key-pastel": "palette-pastel-airy",
            "neon-cyber": "palette-neon-cyber",
            "warm-gold": "palette-warm-gold",
            "balanced-rich": "palette-rich-cinema",
        }.get(harmony, "palette-rich-cinema"),
        "finish": {
            "pixel_art": "finish-crisp-pixel",
            "anime_cel": "finish-clean-cel",
            "painterly": "finish-canvas-grain",
            "photography": "finish-film-grain",
        }.get(medium, "finish-clean-detail"),
    }

    # If visual_blocks.json exists, snap each rail to the closest valid block ID in that track
    blocks = _load_json_list(DEFAULT_BLOCKS_PATH, "blocks")
    if not blocks:
        return defaults

    by_track: dict[str, list[dict[str, Any]]] = {}
    for blk in blocks:
        tr = str(blk.get("track") or "")
        if tr:
            by_track.setdefault(tr, []).append(blk)

    query_tokens = _extract_tokens(
        " ".join([
            medium, tonal, harmony, comp,
            str(vlm.get("style_prompt_en") or ""),
            " ".join(str(v) for v in (vlm.get("style_dna") or {}).values()),
        ])
    )
    snapped: dict[str, str] = {}
    for track, fallback_id in defaults.items():
        cands = by_track.get(track) or []
        if not cands:
            snapped[track] = fallback_id
            continue
        exact = next((c["id"] for c in cands if c.get("id") == fallback_id), None)
        if exact:
            snapped[track] = exact
            continue
        best_id = cands[0]["id"]
        best_score = -1.0
        for c in cands:
            toks = _extract_tokens(
                f"{c.get('id', '')} {c.get('label_en', '')} {c.get('prompt_en', '')}"
            )
            sc = float(len(toks & query_tokens))
            if sc > best_score:
                best_score = sc
                best_id = c["id"]
        snapped[track] = best_id
    return snapped


def match_catalog(
    l1: dict[str, Any],
    vlm: dict[str, Any],
    *,
    anime_tags: list[str] | None = None,
    image_path: Path | str | None = None,
    model_folders: Iterable[Path | str] | None = None,
    style_catalog: Any = None,
    preset_catalog: list[dict[str, Any]] | None = None,
    loras: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """L4 matcher ranking Top-5 styles, Top-3 presets, Top-5 commercial-first LoRAs, and 5-rail visual blocks."""
    # Load styles
    if style_catalog is None:
        styles = _load_json_list(DEFAULT_STYLES_PATH, "styles")
    elif hasattr(style_catalog, "_styles"):
        styles = list(style_catalog._styles)
    elif hasattr(style_catalog, "styles") and isinstance(style_catalog.styles, list):
        styles = list(style_catalog.styles)
    elif isinstance(style_catalog, list):
        styles = list(style_catalog)
    else:
        styles = _load_json_list(DEFAULT_STYLES_PATH, "styles")

    if preset_catalog is None:
        presets = _load_json_list(DEFAULT_PRESETS_PATH, "presets")
    elif hasattr(preset_catalog, "list") and callable(preset_catalog.list):
        presets = list(preset_catalog.list())
    elif hasattr(preset_catalog, "presets") and isinstance(preset_catalog.presets, list):
        presets = list(preset_catalog.presets)
    else:
        presets = list(preset_catalog)
    lora_list = list(loras) if loras is not None else _load_json_list(DEFAULT_LORA_REGISTRY_PATH, "loras")

    medium = l1["detected_medium"]
    harmony = l1["color_harmony"]
    tonal = l1["tonal_key"]
    is_2d = bool(vlm.get("is_anime_or_2d", medium in ("anime_cel", "pixel_art")))
    strict_grid = bool((l1.get("pixel_grid") or {}).get("is_strict_grid", False))
    rec_engine = str(vlm.get("recommended_engine") or "krea2")

    dna_text = " ".join(
        [
            str(vlm.get("style_prompt_en") or ""),
            " ".join(str(v) for v in (vlm.get("style_dna") or {}).values()),
            " ".join(anime_tags or []),
            medium.replace("_", " "),
            harmony.replace("-", " "),
            tonal.replace("-", " "),
        ]
    )
    query_tokens = _extract_tokens(dna_text)

    # Category affinity table by L1 detected medium & harmony
    cat_bonus: dict[str, float] = {}
    if medium == "pixel_art":
        cat_bonus = {"pixel-hd2d": 12.0, "game-ui": 3.0, "retro-print": 2.5}
    elif medium == "anime_cel":
        cat_bonus = {"anime-cel": 11.0, "pixiv-painterly": 7.5, "mj-concept": 3.0}
    elif medium == "photography":
        cat_bonus = {"cinematic-photo": 11.0, "portrait-fashion": 8.0, "architectural-env": 4.0}
    else:  # painterly
        if harmony == "monochrome":
            cat_bonus = {"ink-traditional": 12.0, "dark-gothic": 7.0, "retro-print": 5.0}
        elif harmony == "neon-cyber":
            cat_bonus = {"scifi-cyber": 11.0, "mj-concept": 7.0, "pixiv-painterly": 4.0}
        else:
            cat_bonus = {"oil-watercolor": 10.0, "mj-concept": 8.5, "pixiv-painterly": 5.0, "dark-gothic": 4.0}

    if tonal == "low-key":
        cat_bonus["dark-gothic"] = cat_bonus.get("dark-gothic", 0.0) + 4.5
    if harmony == "neon-cyber":
        cat_bonus["scifi-cyber"] = cat_bonus.get("scifi-cyber", 0.0) + 5.0

    # Optional CSD-ViT-L cosine bonus
    csd_scores = _optional_csd_style_scores(image_path, model_folders, [str(s.get("id", "")) for s in styles])

    scored_styles: list[tuple[float, dict[str, Any]]] = []
    for s in styles:
        sid = str(s.get("id") or "")
        cat = str(s.get("category") or "")
        sc = cat_bonus.get(cat, 0.0)
        hay = " ".join([
            str(s.get("label_en") or ""),
            str(s.get("prompt_en") or ""),
            " ".join(str(t) for t in (s.get("tags") or [])),
            " ".join(str(m) for m in (s.get("mood_tags") or [])),
        ])
        stoks = _extract_tokens(hay)
        overlap = len(query_tokens & stoks)
        sc += min(overlap * 1.4, 10.0)
        if s.get("recommended_pipeline") == rec_engine:
            sc += 1.5
        if sid in csd_scores:
            sc += max(0.0, csd_scores[sid]) * 15.0
        scored_styles.append((round(sc, 3), s))

    scored_styles.sort(key=lambda x: (-x[0], str(x[1].get("id", ""))))
    top_styles = [
        {
            "id": s["id"],
            "label_zh": s.get("label_zh", ""),
            "label_en": s.get("label_en", ""),
            "category": s.get("category", ""),
            "recommended_pipeline": s.get("recommended_pipeline", rec_engine),
            "score": sc,
        }
        for sc, s in scored_styles[:5]
    ]
    top_style_ids = {s["id"] for s in top_styles}

    # Score presets (if presets_v2.json present)
    scored_presets: list[tuple[float, dict[str, Any]]] = []
    for pr in presets:
        sc = cat_bonus.get(str(pr.get("category") or ""), 0.0)
        if pr.get("style_id") in top_style_ids:
            sc += 8.0
        hay = " ".join([
            str(pr.get("label_en") or ""),
            str(pr.get("summary_en") or ""),
            str(pr.get("prompt_en") or ""),
            " ".join(str(m) for m in (pr.get("mood_tags") or [])),
        ])
        sc += min(len(query_tokens & _extract_tokens(hay)) * 1.3, 9.0)
        if pr.get("pipeline") == rec_engine or pr.get("engine") == rec_engine:
            sc += 2.0
        scored_presets.append((round(sc, 3), pr))
    scored_presets.sort(key=lambda x: (-x[0], str(x[1].get("id", ""))))
    top_presets = [
        {
            "id": p["id"],
            "label_zh": p.get("label_zh", ""),
            "label_en": p.get("label_en", ""),
            "category": p.get("category", ""),
            "pipeline": p.get("pipeline") or p.get("engine") or rec_engine,
            "score": sc,
        }
        for sc, p in scored_presets[:3]
    ]

    # Score LoRAs (commercial-safe first, watermark-risk & nsfw excluded from default recommendations)
    lora_cat_bonus: dict[str, float] = {
        "pixel_art": {"pixel": 12.0, "distinctive": 3.0},
        "anime_cel": {"pixiv": 12.0, "distinctive": 4.0},
        "photography": {"photo": 12.0, "distinctive": 2.5},
        "painterly": {"distinctive": 10.0, "pixiv": 4.5, "photo": 2.0},
    }.get(medium, {"distinctive": 8.0})

    scored_loras: list[tuple[int, float, dict[str, Any]]] = []
    for lora in lora_list:
        wm = lora.get("watermark_risk")
        if wm is True or wm == "high":
            continue
        if bool(lora.get("nsfw", False)):
            continue
        if bool(lora.get("is_distill", False)):
            continue
        comm_safe = bool(lora.get("commercial_ok", False) or lora.get("outputs_commercial_ok", False))
        lcat = str(lora.get("category") or "")
        sc = lora_cat_bonus.get(lcat, 0.0)
        if medium == "pixel_art" and strict_grid and bool(lora.get("pixel_grid_strict", False)):
            sc += 7.0
        elif medium == "pixel_art" and bool(lora.get("pixel_grid_strict", False)):
            sc += 3.0
        if lora.get("role_slot") == "style":
            sc += 2.0
        if is_2d and lora.get("family") == "anima":
            sc += 3.5
        if rec_engine.startswith(str(lora.get("family") or "")):
            sc += 1.5
        hay = " ".join([
            str(lora.get("name_en") or ""),
            str(lora.get("trigger_word") or ""),
            " ".join(str(t) for t in (lora.get("tags") or [])),
        ])
        sc += min(len(query_tokens & _extract_tokens(hay)) * 1.5, 9.0)
        # Commercial-safe LoRAs always rank first (tier 0 vs tier 1)
        tier = 0 if comm_safe else 1
        scored_loras.append((tier, round(sc, 3), lora))

    scored_loras.sort(key=lambda x: (x[0], -x[1], str(x[2].get("id", ""))))
    top_loras = [
        {
            "id": l["id"],
            "name_zh": l.get("name_zh", ""),
            "name_en": l.get("name_en", ""),
            "filename": l.get("filename", ""),
            "family": l.get("family", "krea2"),
            "category": l.get("category", "style"),
            "role_slot": l.get("role_slot", "style"),
            "commercial_ok": bool(l.get("commercial_ok", False)),
            "pixel_grid_strict": bool(l.get("pixel_grid_strict", False)),
            "recommended_strength": float(l.get("recommended_strength", 0.85)),
            "trigger_word": l.get("trigger_word", ""),
            "score": sc,
        }
        for _, sc, l in scored_loras[:5]
    ]

    recommended_blocks = _recommend_visual_blocks(l1, vlm)
    return {
        "top_styles": top_styles,
        "top_presets": top_presets,
        "top_loras": top_loras,
        "recommended_blocks": recommended_blocks,
        "recommended_block_ids": list(recommended_blocks.values()),
        "csd_used": bool(csd_scores),
    }


# ---------------------------------------------------------------------------
# High-level Entrypoints
# ---------------------------------------------------------------------------

def analyze_reference_image(
    image_path: Path | str,
    *,
    backend: str = "fixture",
    vlm_profile: str = "qwen3_vl_4b",
    model_folders: Iterable[Path | str] | None = None,
    pre_release_cb: Callable[[], Any] | None = None,
    style_catalog: Any = None,
    preset_catalog: list[dict[str, Any]] | None = None,
    loras: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run full L1-L4 Style Reverse pipeline with guaranteed 0 MB residual VRAM."""
    p = Path(image_path).expanduser().resolve()
    folders = [Path(f).expanduser() for f in (model_folders or []) if f]

    # L1 deterministic visual metrics (always runs, <0.2s)
    l1 = analyze_image_cpu(p)

    # L2 managed GPU VLM (or smooth deterministic fallback)
    runner = VlmReverseRunner(profile=vlm_profile, model_folders=folders)
    vlm = runner.analyze(p, l1, backend=backend, pre_release_cb=pre_release_cb)

    # L3 optional WD-EVA02 anime tagger
    anime_tags: list[str] = []
    if backend != "fixture" and (vlm.get("is_anime_or_2d") or l1["detected_medium"] == "anime_cel"):
        anime_tags = run_anime_tagger(p, model_folders=folders)

    # L4 catalog & LoRA matching
    matches = match_catalog(
        l1,
        vlm,
        anime_tags=anime_tags,
        image_path=p,
        model_folders=folders,
        style_catalog=style_catalog,
        preset_catalog=preset_catalog,
        loras=loras,
    )

    return {
        "schema_version": 2,
        "image_path": str(p),
        "engine_used": vlm["engine_used"],
        "vlm_available": bool(vlm["vlm_available"]),
        "vlm_profile": vlm_profile,
        "vlm_reason": vlm.get("vlm_reason", ""),
        "vram_residual_mb": 0,
        "visual": l1,
        "palette": l1["palette"],
        "aspect_ratio": l1["aspect_ratio"],
        "detected_medium": l1["detected_medium"],
        "color_harmony": l1["color_harmony"],
        "tonal_key": l1["tonal_key"],
        "composition": l1["composition"],
        "style_dna": vlm["style_dna"],
        "style_dna_zh": vlm.get("style_dna_zh", {}),
        "style_prompt_en": vlm["style_prompt_en"],
        "style_prompt_zh": vlm["style_prompt_zh"],
        "subject_prompt_en": vlm["subject_prompt_en"],
        "subject_prompt_zh": vlm["subject_prompt_zh"],
        "anima_scene_en": vlm["anima_scene_en"],
        "anime_tags": anime_tags,
        "is_anime_or_2d": bool(vlm["is_anime_or_2d"]),
        "recommended_engine": vlm["recommended_engine"],
        "top_styles": matches["top_styles"],
        "top_presets": matches["top_presets"],
        "top_loras": matches["top_loras"],
        "recommended_blocks": matches["recommended_blocks"],
        "recommended_block_ids": matches["recommended_block_ids"],
    }


def _find_lora_by_id(lora_id: str, analysis: dict[str, Any]) -> dict[str, Any] | None:
    for item in analysis.get("top_loras") or []:
        if item.get("id") == lora_id or item.get("filename") == lora_id:
            return item
    for item in _load_json_list(DEFAULT_LORA_REGISTRY_PATH, "loras"):
        if item.get("id") == lora_id or item.get("filename") == lora_id:
            return item
    return None


def compile_reverse_recipe(
    analysis: dict[str, Any],
    *,
    keep: dict[str, bool] | None = None,
    strategy: str = "fresh_twist",
    custom_subject: str = "",
    custom_subject_zh: str = "",
    target_engine: str | None = None,
    selected_style_id: str | None = None,
    selected_lora_id: str | None = None,
) -> dict[str, Any]:
    """Compile a Style Reverse analysis into a ready-to-run SG-05 recipe, strictly honoring `keep` & `strategy`."""
    strat = strategy if strategy in ("stay_close", "fresh_twist", "mashup") else "fresh_twist"
    default_keep = {
        "palette": strat != "mashup",
        "medium": strat != "mashup",
        "lighting": strat != "mashup",
        "camera": True,
        "aspect": True,
        "subject": strat == "stay_close",
    }
    keep_flags: dict[str, bool] = {
        k: bool(keep[k]) if (keep is not None and k in keep) else default_keep[k]
        for k in ("palette", "medium", "lighting", "camera", "aspect", "subject")
    }

    style_dna = analysis.get("style_dna") or {}
    style_dna_zh = analysis.get("style_dna_zh") or {}
    rec_blocks = analysis.get("recommended_blocks") or {}
    detected_medium = str(analysis.get("detected_medium") or "painterly")
    image_path = str(analysis.get("image_path") or "")

    # 1. Build prompts strictly from CHECKED dimensions only (unchecked dimensions are 100% omitted!)
    en_parts: list[str] = []
    zh_parts: list[str] = []
    kept_blocks: dict[str, str] = {}

    # Subject first
    subj_en = custom_subject.strip()
    subj_zh = custom_subject_zh.strip()
    if subj_en:
        en_parts.append(subj_en)
        zh_parts.append(subj_zh or subj_en)
    elif subj_zh:
        en_parts.append(subj_zh)
        zh_parts.append(subj_zh)
    elif keep_flags["subject"]:
        if analysis.get("subject_prompt_en"):
            en_parts.append(str(analysis["subject_prompt_en"]).strip())
        if analysis.get("subject_prompt_zh"):
            zh_parts.append(str(analysis["subject_prompt_zh"]).strip())

    # Style dimensions — map each keep flag cleanly to DNA slices & visual block rails
    dim_map = [
        ("medium", ("medium", "finish")),
        ("lighting", ("lighting",)),
        ("palette", ("palette",)),
        ("camera", ("camera",)),
    ]
    for flag_key, dna_keys in dim_map:
        if not keep_flags[flag_key]:
            continue
        for dk in dna_keys:
            val_en = str(style_dna.get(dk) or "").strip()
            val_zh = str(style_dna_zh.get(dk) or "").strip()
            if val_en:
                en_parts.append(val_en)
            if val_zh:
                zh_parts.append(val_zh)
            if dk in rec_blocks:
                kept_blocks[dk] = rec_blocks[dk]

    # Aspect ratio
    aspect = str(analysis.get("aspect_ratio") or "1:1") if keep_flags["aspect"] else "1:1"

    # Style ID (only keep auto-matched style when medium is kept; explicit user choice always honored)
    style_id = selected_style_id
    if style_id is None and keep_flags["medium"] and strat != "mashup":
        top_styles = analysis.get("top_styles") or []
        if top_styles:
            style_id = str(top_styles[0]["id"])

    # LoRAs
    loras: list[dict[str, Any]] = []
    if selected_lora_id:
        found_lora = _find_lora_by_id(selected_lora_id, analysis)
        if found_lora:
            loras.append({
                "id": found_lora.get("id", selected_lora_id),
                "filename": found_lora.get("filename", selected_lora_id),
                "family": found_lora.get("family", "krea2"),
                "strength": float(found_lora.get("recommended_strength", 0.85)),
                "trigger_word": str(found_lora.get("trigger_word") or ""),
                "role_slot": found_lora.get("role_slot", "style"),
            })
            if not target_engine and found_lora.get("family"):
                target_engine = str(found_lora["family"])

    # Strategy -> mode & pipeline resolution
    preferred_engine = (target_engine or str(analysis.get("recommended_engine") or "krea2")).strip()
    source_image = ""
    uses_krea2_style_ref = False

    if strat == "mashup":
        # Preserve structure/pose of reference while swapping style
        source_image = image_path
        if keep_flags["subject"] and analysis.get("composition") in ("closeup", "portrait"):
            mode = "edit"
            pipeline = "moss_edit" if preferred_engine == "moss" else "krea2_edit_v2"
        else:
            mode = "pose"
            if preferred_engine == "moss":
                pipeline = "moss_depth"
            elif preferred_engine == "zimage":
                pipeline = "zimage_pose"
            else:
                pipeline = "zimage_pose+krea2"
    elif strat == "fresh_twist":
        # Keep style DNA, swap subject
        if detected_medium == "pixel_art" and keep_flags["medium"] and preferred_engine in ("krea2", "krea2_pixel"):
            mode = "pixel"
            pipeline = "krea2_pixel"
        elif preferred_engine in ("krea2", "krea2_style_ref") and keep_flags["medium"] and image_path:
            mode = "style"
            pipeline = "krea2_style_ref"
            source_image = image_path
            uses_krea2_style_ref = True
        else:
            mode = "concept"
            pipeline = "krea2" if preferred_engine == "krea2_pixel" else preferred_engine
    else:  # stay_close
        if detected_medium == "pixel_art" and keep_flags["medium"] and preferred_engine in ("krea2", "krea2_pixel"):
            mode = "pixel"
            pipeline = "krea2_pixel"
        elif preferred_engine in ("krea2", "krea2_style_ref") and image_path and keep_flags["medium"]:
            mode = "style"
            pipeline = "krea2_style_ref"
            source_image = image_path
            uses_krea2_style_ref = True
        else:
            mode = "concept"
            pipeline = "krea2" if preferred_engine == "krea2_pixel" else preferred_engine

    # Anima tag enrichment when targeting Anima and subject/medium retained
    if pipeline == "anima":
        anima_tags = list(analysis.get("anime_tags") or [])
        if keep_flags["subject"] and not custom_subject.strip() and anima_tags:
            tag_prefix = ", ".join(anima_tags[:16])
            en_parts.insert(0, tag_prefix)
        if not any("masterpiece" in p.lower() for p in en_parts):
            en_parts.insert(0, "masterpiece, best quality")

    prompt_en = ", ".join(p for p in en_parts if p)
    prompt_zh = "，".join(p for p in zh_parts if p)

    recipe: dict[str, Any] = {
        "mode": mode,
        "pipeline": pipeline,
        "prompt": prompt_en,
        "prompt_zh": prompt_zh,
        "aspect": aspect,
        "style_id": style_id,
        "loras": loras,
        "visual_blocks": list(kept_blocks.values()),
        "visual_blocks_by_track": kept_blocks,
        "keep": keep_flags,
        "strategy": strat,
        "uses_krea2_style_reference": uses_krea2_style_ref,
    }
    if source_image:
        recipe["source_image"] = source_image
    if mode == "pixel":
        grid = int((analysis.get("visual") or {}).get("pixel_grid", {}).get("detected_grid") or 1)
        recipe["pixel_grid"] = 64 if grid >= 8 else 128
        recipe["max_colors"] = 32
    if uses_krea2_style_ref:
        recipe["style_reference_lora"] = "krea2_style_reference.safetensors"

    return recipe
