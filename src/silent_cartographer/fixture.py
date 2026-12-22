"""Deterministic Zero-GPU Fixture backend for onboarding samples, CI unit tests, and Playwright E2E."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw


def _seed_palette(seed: int, tag: str) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    h = hashlib.sha256(f"{seed}:{tag}".encode("utf-8")).digest()
    c1 = (40 + (h[0] % 160), 40 + (h[1] % 160), 60 + (h[2] % 160))
    c2 = (80 + (h[3] % 150), 60 + (h[4] % 150), 90 + (h[5] % 140))
    c3 = (160 + (h[6] % 90), 120 + (h[7] % 110), 110 + (h[8] % 120))
    return c1, c2, c3


def render_fixture_image(
    compiled: dict[str, Any],
    output_path: Path,
    *,
    source_image: Path | str | None = None,
    source_image_b: Path | str | None = None,
    mask_image: Path | str | None = None,
) -> Path:
    """Deterministically synthesize mode-accurate fixture artwork so every Studio feature works without a GPU."""
    mode = compiled["mode"]
    pipeline = compiled["pipeline"]
    w = int(compiled["width"])
    h = int(compiled["height"])
    seed = int(compiled["seed"])

    # Keep fixture generation snappy even when testing 4K recipes
    render_w = min(w, 1024 if mode != "sheet" else 1200)
    render_h = min(h, 1024 if mode != "sheet" else 720)
    if mode == "upscale":
        render_w, render_h = min(w, 1536), min(h, 1536)

    c1, c2, c3 = _seed_palette(seed, f"{mode}:{pipeline}:{compiled['compiled_prompt']['prompt_en'][:40]}")

    if mode == "edit" and source_image and Path(source_image).exists():
        base = Image.open(source_image).convert("RGB").resize((render_w, render_h), Image.Resampling.BILINEAR)
        arr = np.asarray(base, dtype=np.float32)
        tint = np.array(c3, dtype=np.float32)
        if mask_image and Path(mask_image).exists():
            m = Image.open(mask_image).convert("L").resize((render_w, render_h), Image.Resampling.BILINEAR)
            m_arr = (np.asarray(m, dtype=np.float32) / 255.0)[:, :, None]
            edited = arr * (1.0 - m_arr * 0.65) + tint[None, None, :] * (m_arr * 0.65)
        else:
            edited = arr * 0.72 + tint[None, None, :] * 0.28
        img = Image.fromarray(np.clip(edited, 0, 255).astype(np.uint8), mode="RGB")
        draw = ImageDraw.Draw(img)
        draw.rectangle([12, 12, min(render_w - 12, 340), 44], fill=(16, 20, 28))
        draw.text((20, 20), f"EDIT:{pipeline}", fill=(240, 244, 250))
    elif mode == "sheet":
        img = Image.new("RGB", (render_w, render_h), (248, 248, 250))
        draw = ImageDraw.Draw(img)
        panel_w = render_w // 4
        labels = ["PORTRAIT", "FRONT", "SIDE", "BACK"]
        for i, lbl in enumerate(labels):
            x0 = i * panel_w + 18
            x1 = (i + 1) * panel_w - 18
            cx = (x0 + x1) // 2
            draw.rectangle([x0, 20, x1, render_h - 20], outline=(205, 210, 220), width=2)
            # Stylized figure silhouette per view
            head_r = min(56, (x1 - x0) // 4) if i == 0 else min(34, (x1 - x0) // 6)
            hy = render_h // 3 if i == 0 else render_h // 4
            draw.ellipse([cx - head_r, hy - head_r, cx + head_r, hy + head_r], fill=c3, outline=c1, width=3)
            body_w = head_r * (2 if i != 2 else 1)
            draw.rounded_rectangle([cx - body_w, hy + head_r + 8, cx + body_w, render_h - 80], radius=16, fill=c2, outline=c1, width=3)
            draw.text((x0 + 10, render_h - 46), lbl, fill=(45, 52, 64))
    elif mode == "pixel":
        # High-contrast clean sprite on solid chroma green-gray backdrop so flood-fill cutout & quantization shine
        img = Image.new("RGB", (512, 512), (24, 34, 42))
        draw = ImageDraw.Draw(img)
        # Centered chibi character silhouette
        draw.ellipse([176, 96, 336, 248], fill=c3, outline=(18, 16, 24), width=12)
        draw.ellipse([212, 160, 236, 184], fill=(28, 24, 36))
        draw.ellipse([276, 160, 300, 184], fill=(28, 24, 36))
        draw.rounded_rectangle([168, 244, 344, 396], radius=28, fill=c2, outline=(18, 16, 24), width=12)
        draw.rectangle([196, 392, 240, 444], fill=c1, outline=(18, 16, 24), width=8)
        draw.rectangle([272, 392, 316, 444], fill=c1, outline=(18, 16, 24), width=8)
    else:
        # Smooth gradient + geometric concept composition with rich tonal dynamics
        yy, xx = np.mgrid[0:render_h, 0:render_w]
        tx = xx / max(1, render_w - 1)
        ty = yy / max(1, render_h - 1)
        arr = np.zeros((render_h, render_w, 3), dtype=np.float32)
        for ch in range(3):
            arr[:, :, ch] = c1[ch] * (1 - ty) + c2[ch] * ty + 35.0 * np.sin(tx * 6.283 + ch)
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
        draw = ImageDraw.Draw(img)
        cx, cy = render_w // 2, render_h // 2
        r = min(render_w, render_h) // 4
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c3, outline=(245, 240, 230), width=4)
        draw.polygon([(cx, cy - r - 30), (cx + r, cy + r), (cx - r, cy + r)], outline=c1, width=4)
        if source_image and Path(source_image).exists() and mode in ("style", "upscale", "pose"):
            thumb = Image.open(source_image).convert("RGB").resize((render_w // 4, render_h // 4), Image.Resampling.BILINEAR)
            img.paste(thumb, (render_w - thumb.width - 16, render_h - thumb.height - 16))
        draw.rectangle([12, 12, min(render_w - 12, 420), 46], fill=(16, 20, 28))
        draw.text((22, 22), f"{mode.upper()} | {pipeline} | seed={seed}", fill=(240, 244, 250))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path)
    return output_path
