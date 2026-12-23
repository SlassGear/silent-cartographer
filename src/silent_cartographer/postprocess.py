"""Deterministic CPU post-processing: MKL/Lab ColorMatch, Pixel Art compiler, and 4-View Sheet slicer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from .ui_kit import GRID_LOCKED, cut_flat, grid_lock, quantize, sample_grid, to_palette


def mkl_color_match(target: Image.Image, reference: Image.Image, strength: float = 0.65) -> Image.Image:
    """Monge-Kantorovich Linear (MKL) color transfer matching ComfyUI ColorMatchV2 deterministically on CPU."""
    strength = max(0.0, min(1.0, float(strength)))
    if strength <= 0.0:
        return target.copy()

    t_rgb = np.asarray(target.convert("RGB"), dtype=np.float64) / 255.0
    r_rgb = np.asarray(reference.convert("RGB"), dtype=np.float64) / 255.0
    h, w, _ = t_rgb.shape
    t_flat = t_rgb.reshape(-1, 3)
    r_flat = r_rgb.reshape(-1, 3)

    mu_t = t_flat.mean(axis=0)
    mu_r = r_flat.mean(axis=0)
    cov_t = np.cov(t_flat, rowvar=False) + np.eye(3) * 1e-5
    cov_r = np.cov(r_flat, rowvar=False) + np.eye(3) * 1e-5

    eigvals_t, eigvecs_t = np.linalg.eigh(cov_t)
    eigvals_t = np.maximum(eigvals_t, 1e-6)
    sqrt_t = eigvecs_t @ np.diag(np.sqrt(eigvals_t)) @ eigvecs_t.T
    inv_sqrt_t = eigvecs_t @ np.diag(1.0 / np.sqrt(eigvals_t)) @ eigvecs_t.T

    mid = sqrt_t @ cov_r @ sqrt_t
    eigvals_m, eigvecs_m = np.linalg.eigh(mid)
    eigvals_m = np.maximum(eigvals_m, 1e-6)
    sqrt_m = eigvecs_m @ np.diag(np.sqrt(eigvals_m)) @ eigvecs_m.T

    transfer = inv_sqrt_t @ sqrt_m @ inv_sqrt_t
    matched = (t_flat - mu_t) @ transfer + mu_r
    blended = t_flat * (1.0 - strength) + matched * strength
    out = np.clip(blended.reshape(h, w, 3) * 255.0, 0, 255).astype(np.uint8)
    result = Image.fromarray(out, mode="RGB")
    if target.mode == "RGBA":
        result = result.convert("RGBA")
        result.putalpha(target.getchannel("A"))
    return result


def remove_solid_border_background(img: Image.Image, tolerance: float = 28.0) -> Image.Image:
    """Deterministic flood-fill chroma/border background cutout when ToonOut GPU matting is unavailable."""
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba, dtype=np.float32)
    h, w, _ = arr.shape
    border_pixels = np.concatenate([arr[0, :, :3], arr[-1, :, :3], arr[:, 0, :3], arr[:, -1, :3]], axis=0)
    bg_color = np.median(border_pixels, axis=0)
    dist = np.linalg.norm(arr[:, :, :3] - bg_color[None, None, :], axis=2)

    # Flood-fill from outer border so interior pixels matching bg color are preserved
    visited = np.zeros((h, w), dtype=bool)
    mask_bg = np.zeros((h, w), dtype=bool)
    stack: list[tuple[int, int]] = []
    for x in range(w):
        for y in (0, h - 1):
            if dist[y, x] <= tolerance:
                stack.append((y, x))
                visited[y, x] = True
    for y in range(h):
        for x in (0, w - 1):
            if dist[y, x] <= tolerance and not visited[y, x]:
                stack.append((y, x))
                visited[y, x] = True

    while stack:
        cy, cx = stack.pop()
        mask_bg[cy, cx] = True
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and dist[ny, nx] <= tolerance:
                visited[ny, nx] = True
                stack.append((ny, nx))

    out = np.asarray(rgba, dtype=np.uint8).copy()
    out[mask_bg, 3] = 0
    return Image.fromarray(out, mode="RGBA")


def _drawn_pixels(rgb: np.ndarray, target_size: int) -> np.ndarray | None:
    """The picture's own pixels, one value each, when it was drawn on a `target_size` grid; None when it was not."""
    height, width = rgb.shape[:2]
    cell = width // target_size
    if height != width or width % target_size or cell < 4:
        return None
    lock, phase_y, phase_x = grid_lock(rgb, cell)
    if lock < GRID_LOCKED:
        return None
    small = sample_grid(rgb, cell, phase_y, phase_x)
    # A shifted grid leaves a partial pixel along two sides; it belongs to the backdrop next to it.
    grow = [(0, target_size - n) if phase < cell / 2 else (target_size - n, 0) for n, phase in zip(small.shape[:2], (phase_y, phase_x))]
    return np.pad(small, [*grow, (0, 0)], mode="edge")


def compile_pixel_art(
    input_path: Path | str,
    output_dir: Path | str,
    *,
    target_size: int = 64,
    max_colors: int = 32,
    remove_bg: bool = True,
    preview_scale: int = 4,
    explicit_palette: list[str] | None = None,
) -> dict[str, Any]:
    """Compile a raw diffusion pixel-art render into a game-ready sprite matching pixel-asset-studio standards."""
    src_path = Path(input_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    img = Image.open(src_path).convert("RGBA")
    drawn = _drawn_pixels(np.asarray(img.convert("RGB")), target_size)
    if drawn is not None:
        opaque = cut_flat(drawn) if remove_bg else np.ones(drawn.shape[:2], dtype=bool)
        arr = np.dstack([drawn, np.where(opaque, 255, 0).astype(np.uint8)])
    else:
        if remove_bg:
            img = remove_solid_border_background(img)
        # Alpha-weighted BOX downsample (RGBa premultiplied) for clean edge preservation
        premult = img.convert("RGBa").resize((target_size, target_size), resample=Image.Resampling.BOX).convert("RGBA")
        arr = np.asarray(premult, dtype=np.uint8).copy()

    # Hard binary alpha (0 or 255) — no muddy semi-transparent fringe
    alpha_mask = arr[:, :, 3] >= 128
    arr[:, :, 3] = np.where(alpha_mask, 255, 0).astype(np.uint8)

    # Quantize foreground pixels only
    fg_coords = np.argwhere(alpha_mask)
    palette_hex: list[str] = []
    if len(fg_coords) > 0:
        if explicit_palette:
            pal_rgb = np.array(
                [[int(h.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)] for h in explicit_palette],
                dtype=np.int32,
            )
            fg_rgb = arr[alpha_mask, :3].astype(np.int32)
            dists = ((fg_rgb[:, None, :] - pal_rgb[None, :, :]) ** 2).sum(axis=2)
            nearest = pal_rgb[np.argmin(dists, axis=1)].astype(np.uint8)
            arr[alpha_mask, :3] = nearest
            uniq = np.unique(nearest, axis=0)
            palette_hex = [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in uniq]
        else:
            fg = arr[alpha_mask, :3]
            arr[alpha_mask, :3] = to_palette(fg, quantize(fg, max(2, min(256, max_colors))))
            arr[~alpha_mask, :3] = 0
            uniq = np.unique(arr[alpha_mask, :3], axis=0)
            palette_hex = [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in uniq]

    sprite = Image.fromarray(arr, mode="RGBA")
    sprite_path = out_dir / f"sprite_{target_size}x{target_size}.png"
    sprite.save(sprite_path)

    scale = max(1, min(8, int(preview_scale)))
    preview = sprite.resize((target_size * scale, target_size * scale), resample=Image.Resampling.NEAREST)
    preview_path = out_dir / f"preview_{target_size * scale}x{target_size * scale}.png"
    preview.save(preview_path)

    meta = {
        "schema_version": 1,
        "compatible_with": ["pixel-asset-studio", "rift-frame"],
        "target_size": [target_size, target_size],
        "preview_scale": scale,
        "color_count": len(palette_hex),
        "max_colors": max_colors,
        "hard_binary_alpha": True,
        "grid_aligned": drawn is not None,
        "palette": palette_hex,
        "sprite_path": str(sprite_path),
        "preview_path": str(preview_path),
    }
    meta_path = out_dir / "pixel_asset.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return meta


def slice_character_sheet(sheet_path: Path | str, output_dir: Path | str) -> dict[str, Any]:
    """Slice a 4-panel (portrait + front + side + back) turnaround sheet for SG-01 Rift Frame handoff."""
    src = Path(sheet_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    img = Image.open(src).convert("RGBA")
    w, h = img.size

    # Standard QuadView layout: 4 vertical panels across width (portrait close-up, front, side, back)
    panel_w = w // 4
    names = ["portrait", "front", "side", "back"]
    panels: dict[str, str] = {}
    for idx, name in enumerate(names):
        left = idx * panel_w
        right = w if idx == 3 else (idx + 1) * panel_w
        crop = img.crop((left, 0, right, h))
        p_out = out_dir / f"{name}.png"
        crop.save(p_out)
        panels[name] = str(p_out)

    manifest = {
        "schema_version": 1,
        "source_sheet": str(src),
        "sheet_size": [w, h],
        "panels": panels,
        "h3_handoff_hint": "Import front.png / side.png / back.png into SG-01 Rift Frame masters/ for 4/8-direction animation.",
    }
    (out_dir / "sheet_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def detect_face_roi(image_path: Path | str, pad_ratio: float = 0.55) -> tuple[int, int, int, int] | None:
    """Detect primary face bounding box (x0, y0, x1, y1) via OpenCV Haar or deterministic YCbCr portrait fallback."""
    src = Path(image_path)
    if not src.exists():
        return None

    # 1. Try OpenCV 4.x Haar Cascade when available
    try:
        import cv2
        if hasattr(cv2, "CascadeClassifier"):
            img = cv2.imread(str(src))
            if img is not None:
                h, w = img.shape[:2]
                gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
                if cascade_path.exists():
                    clf = cv2.CascadeClassifier(str(cascade_path))
                    faces = clf.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(max(32, w // 20), max(32, h // 20)))
                    if len(faces) > 0:
                        x, y, fw, fh = max(faces, key=lambda b: int(b[2]) * int(b[3]))
                        pad_x, pad_y = int(fw * pad_ratio), int(fh * pad_ratio)
                        x0, y0 = max(0, int(x) - pad_x), max(0, int(y) - pad_y)
                        x1, y1 = min(w, int(x + fw) + pad_x), min(h, int(y + fh) + pad_y)
                        if (x1 - x0) >= 64 and (y1 - y0) >= 64:
                            return (x0, y0, x1, y1)
    except Exception:
        pass

    # 2. Deterministic YCbCr skin-tone cluster detector in upper-central portrait zone (works on OpenCV 5 / pure PIL)
    try:
        with Image.open(src) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            ycbcr = np.asarray(rgb.convert("YCbCr"), dtype=np.uint8)
        y_ch, cb, cr = ycbcr[:, :, 0], ycbcr[:, :, 1], ycbcr[:, :, 2]
        skin = (y_ch >= 60) & (cb >= 77) & (cb <= 127) & (cr >= 133) & (cr <= 173)
        # Restrict search to upper-center portrait region (top 65%, middle 70%)
        top_h = int(h * 0.65)
        left_x, right_x = int(w * 0.15), int(w * 0.85)
        roi_mask = skin[:top_h, left_x:right_x]
        ys, xs = np.nonzero(roi_mask)
        if len(xs) < max(400, int(w * h * 0.008)):
            return None
        # Robust bounding box using 10th-90th percentile to reject stray background highlights
        fx0 = int(np.percentile(xs, 10)) + left_x
        fx1 = int(np.percentile(xs, 90)) + left_x
        fy0 = int(np.percentile(ys, 10))
        fy1 = int(np.percentile(ys, 90))
        fw, fh = max(32, fx1 - fx0), max(32, fy1 - fy0)
        # Keep square-ish face aspect (avoid stretching down onto chest/neck)
        side = int(min(max(fw, fh), fw * 1.45))
        cx = (fx0 + fx1) // 2
        cy = fy0 + int(side * 0.5)
        half = int(side * (0.5 + pad_ratio * 0.65))
        x0, y0 = max(0, cx - half), max(0, cy - half)
        x1, y1 = min(w, cx + half), min(h, cy + half)
        if (x1 - x0) >= 64 and (y1 - y0) >= 64:
            return (x0, y0, x1, y1)
    except Exception:
        return None
    return None


def composite_face_roi(
    base_image: Image.Image,
    refined_crop: Image.Image,
    roi: tuple[int, int, int, int],
    feather: float = 0.18,
) -> Image.Image:
    """Seamlessly blend a refined face crop back onto the base image with elliptical feathering."""
    x0, y0, x1, y1 = roi
    cw, ch = x1 - x0, y1 - y0
    base = base_image.convert("RGB").copy()
    patch = refined_crop.convert("RGB").resize((cw, ch), Image.Resampling.LANCZOS)

    yy, xx = np.mgrid[0:ch, 0:cw]
    nx = (xx - (cw - 1) / 2.0) / max(1.0, cw / 2.0)
    ny = (yy - (ch - 1) / 2.0) / max(1.0, ch / 2.0)
    r = np.sqrt(nx * nx + ny * ny)
    inner = max(0.2, 1.0 - feather * 2.0)
    alpha = np.clip((1.0 - r) / max(1e-4, 1.0 - inner), 0.0, 1.0)
    alpha = (alpha * alpha * (3.0 - 2.0 * alpha))[:, :, None]  # smoothstep

    b_arr = np.asarray(base, dtype=np.float32)
    p_arr = np.asarray(patch, dtype=np.float32)
    b_arr[y0:y1, x0:x1] = b_arr[y0:y1, x0:x1] * (1.0 - alpha) + p_arr * alpha
    return Image.fromarray(np.clip(b_arr, 0, 255).astype(np.uint8), mode="RGB")

