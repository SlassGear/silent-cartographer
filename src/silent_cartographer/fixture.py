"""Deterministic Zero-GPU Fixture backend for onboarding samples, CI unit tests, and Playwright E2E."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from .graphs import ASPECT_PRESETS
from .ui_kit import PARTS, demo_part, key_for


def _seed_palette(seed: int, tag: str) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    h = hashlib.sha256(f"{seed}:{tag}".encode("utf-8")).digest()
    c1 = (40 + (h[0] % 160), 40 + (h[1] % 160), 60 + (h[2] % 160))
    c2 = (80 + (h[3] % 150), 60 + (h[4] % 150), 90 + (h[5] % 140))
    c3 = (160 + (h[6] % 90), 120 + (h[7] % 110), 110 + (h[8] % 120))
    return c1, c2, c3


_UI_THEMES = (
    ((176, 134, 62), (38, 58, 98), (120, 30, 36)),
    ((150, 158, 176), (96, 44, 52), (60, 80, 130)),
    ((196, 152, 88), (74, 52, 100), (40, 90, 120)),
)


def render_ui_stage(compiled: dict[str, Any], stage: dict[str, Any], output_path: Path) -> Path:
    """One UI drawing of the demo renderer. Parts lie on their backdrop, so cutting them runs the real code."""
    look = compiled["postprocess"]["ui"]["look"]
    colours = _UI_THEMES[int(compiled["seed"]) % len(_UI_THEMES)]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if stage.get("part"):
        key = key_for(compiled["compiled_prompt"]["prompt_zh"])[1]
        img = demo_part(stage["part"], *ASPECT_PRESETS[PARTS[stage["part"]].aspect], look, key, colours)
    elif stage.get("item"):
        img = _demo_icon(stage["item"], colours, int(compiled["postprocess"]["ui"]["grid"]))
    else:
        img = _demo_screen(min(compiled["width"], 1208), min(compiled["height"], 808), colours, look)
    img.save(output_path)
    return output_path


def _demo_icon(item: str, colours: tuple[tuple[int, int, int], ...], grid: int) -> Image.Image:
    """A potion bottle whose liquid differs from item to item."""
    small = Image.new("RGB", (grid, grid), (212, 212, 214))
    draw = ImageDraw.Draw(small)
    u = grid / 32
    liquid = _seed_palette(0, item)[2]
    draw.ellipse([8 * u, 11 * u, 24 * u, 27 * u], fill=liquid, outline=(26, 22, 32), width=max(1, round(u)))
    draw.rectangle([13 * u, 5 * u, 19 * u, 12 * u], fill=(228, 232, 240), outline=(26, 22, 32), width=max(1, round(u)))
    draw.rectangle([14 * u, 3 * u, 18 * u, 6 * u], fill=colours[0])
    draw.rectangle([12 * u, 15 * u, 14 * u, 18 * u], fill=(250, 250, 252))
    return small.resize((1024, 1024), Image.Resampling.NEAREST)


def _demo_screen(width: int, height: int, colours: tuple[tuple[int, int, int], ...], look: str) -> Image.Image:
    """An inventory window: title, tabs, a grid of slots and two buttons."""
    metal, face, accent = colours
    unit = 8 if look == "pixel" else 1
    w, h = width // unit, height // unit
    dark = tuple(c // 4 for c in face)
    img = Image.new("RGB", (w, h), tuple(c // 6 for c in face))
    draw = ImageDraw.Draw(img)

    def box(x: float, y: float, x2: float, y2: float, fill: tuple[int, ...]) -> None:
        edge = max(1, round(w * 0.004))
        draw.rectangle([int(x * w), int(y * h), int(x2 * w), int(y2 * h)], fill=fill, outline=metal, width=edge)

    box(0.08, 0.08, 0.92, 0.92, dark)
    box(0.36, 0.04, 0.64, 0.13, face)
    for i in range(3):
        box(0.12 + i * 0.13, 0.17, 0.23 + i * 0.13, 0.24, accent if i == 0 else face)
    for row in range(4):
        for column in range(8):
            box(0.12 + column * 0.097, 0.28 + row * 0.13, 0.12 + column * 0.097 + 0.08, 0.28 + row * 0.13 + 0.115, tuple(c // 2 for c in face))
    box(0.30, 0.83, 0.47, 0.895, face)
    box(0.53, 0.83, 0.70, 0.895, accent)
    return img.resize((w * unit, h * unit), Image.Resampling.NEAREST)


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

    stages = compiled.get("stages") or []
    full_polish = any(bool(s.get("full_image_polish")) for s in stages)
    is_anima = pipeline in ("anima", "anima_pose", "anima_inpaint")

    # Keep fixture generation snappy even when testing 4K recipes
    render_w = min(w, 1024 if mode != "sheet" else 1200)
    render_h = min(h, 1024 if mode != "sheet" else 720)
    if mode == "upscale":
        render_w, render_h = min(w, 1536), min(h, 1536)

    salt = f"{mode}:{pipeline}:polish={full_polish}:{compiled['compiled_prompt']['prompt_en'][:40]}"
    c1, c2, c3 = _seed_palette(seed, salt)

    if mode == "edit" and source_image and Path(source_image).exists():
        base = Image.open(source_image).convert("RGB").resize((render_w, render_h), Image.Resampling.BILINEAR)
        arr = np.asarray(base, dtype=np.float32)
        tint = np.array(c3, dtype=np.float32)
        if mask_image and Path(mask_image).exists():
            m = Image.open(mask_image).convert("L").resize((render_w, render_h), Image.Resampling.BILINEAR)
            m_arr = (np.asarray(m, dtype=np.float32) / 255.0)[:, :, None]
            blend = 0.72 if is_anima else 0.65
            edited = arr * (1.0 - m_arr * blend) + tint[None, None, :] * (m_arr * blend)
        else:
            edited = arr * 0.72 + tint[None, None, :] * 0.28
        img = Image.fromarray(np.clip(edited, 0, 255).astype(np.uint8), mode="RGB")
        draw = ImageDraw.Draw(img)
        draw.rectangle([12, 12, min(render_w - 12, 360), 44], fill=(16, 20, 28))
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
    elif is_anima:
        # Crisp 2D cel-shaded anime composition with clean silhouette and sky bands
        yy, xx = np.mgrid[0:render_h, 0:render_w]
        bands = np.floor((yy / max(1, render_h - 1)) * 4.0) / 4.0
        arr = np.zeros((render_h, render_w, 3), dtype=np.float32)
        for ch in range(3):
            arr[:, :, ch] = c1[ch] * (1.0 - bands) + c2[ch] * bands
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
        draw = ImageDraw.Draw(img)
        cx, cy = render_w // 2, int(render_h * 0.45)
        r = min(render_w, render_h) // 5
        outline = (24, 22, 34)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c3, outline=outline, width=5)
        draw.rounded_rectangle([cx - r, cy + r - 8, cx + r, render_h - 40], radius=28, fill=c2, outline=outline, width=5)
        draw.ellipse([cx - r // 2, cy - r // 6, cx - r // 6, cy + r // 5], fill=outline)
        draw.ellipse([cx + r // 6, cy - r // 6, cx + r // 2, cy + r // 5], fill=outline)
        if source_image and Path(source_image).exists() and mode in ("pose", "edit"):
            thumb = Image.open(source_image).convert("RGB").resize((render_w // 4, render_h // 4), Image.Resampling.BILINEAR)
            img.paste(thumb, (render_w - thumb.width - 16, render_h - thumb.height - 16))
        draw.rectangle([12, 12, min(render_w - 12, 440), 46], fill=(16, 20, 28))
        draw.text((22, 22), f"{mode.upper()} | {pipeline} | seed={seed}", fill=(240, 244, 250))
    else:
        # Smooth gradient + geometric concept composition with rich tonal dynamics
        yy, xx = np.mgrid[0:render_h, 0:render_w]
        tx = xx / max(1, render_w - 1)
        ty = yy / max(1, render_h - 1)
        arr = np.zeros((render_h, render_w, 3), dtype=np.float32)
        for ch in range(3):
            arr[:, :, ch] = c1[ch] * (1 - ty) + c2[ch] * ty + 35.0 * np.sin(tx * 6.283 + ch)
        if full_polish:
            # Subtle filmic micro-contrast polish distinct from standard face-ROI mode
            arr = (arr - 127.5) * 1.08 + 127.5 + 6.0 * np.cos((xx + yy) * 0.08)[:, :, None]
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
        draw = ImageDraw.Draw(img)
        cx, cy = render_w // 2, render_h // 2
        r = min(render_w, render_h) // 4
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c3, outline=(245, 240, 230), width=4)
        draw.polygon([(cx, cy - r - 30), (cx + r, cy + r), (cx - r, cy + r)], outline=c1, width=4)
        if source_image and Path(source_image).exists() and mode in ("style", "upscale", "pose"):
            thumb = Image.open(source_image).convert("RGB").resize((render_w // 4, render_h // 4), Image.Resampling.BILINEAR)
            img.paste(thumb, (render_w - thumb.width - 16, render_h - thumb.height - 16))
        tag = f"{pipeline}+polish" if full_polish else pipeline
        draw.rectangle([12, 12, min(render_w - 12, 460), 46], fill=(16, 20, 28))
        draw.text((22, 22), f"{mode.upper()} | {tag} | seed={seed}", fill=(240, 244, 250))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path)
    return output_path
