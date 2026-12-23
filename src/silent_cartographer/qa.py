"""Objective 100-point QA evaluator for generated images, pixel art sprites, and 4-view sheets."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image


def evaluate_artifact(
    image_path: Path | str,
    *,
    mode: str = "concept",
    expected_width: int | None = None,
    expected_height: int | None = None,
    reference_path: Path | str | None = None,
    max_colors: int = 32,
    ui_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Artifact not found: {path}")

    img = Image.open(path)
    w, h = img.size
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba, dtype=np.uint8)
    rgb = arr[:, :, :3].astype(np.float32)
    alpha = arr[:, :, 3]

    issues: list[str] = []
    scores: dict[str, float] = {}

    # 1. Resolution & aspect score (25 pts)
    res_score = 25.0
    if expected_width and expected_height:
        if w != expected_width or h != expected_height:
            res_score -= 10.0
            issues.append(f"Resolution mismatch: got {w}x{h}, expected {expected_width}x{expected_height}")
    elif w < 64 or h < 64:
        res_score -= 10.0
        issues.append(f"Image unusually small ({w}x{h})")
    scores["resolution"] = max(0.0, res_score)

    # 2. Dynamic range & non-blank check (25 pts)
    std = float(rgb.std())
    dyn_score = 25.0
    if std < 8.0:
        dyn_score = 5.0
        issues.append(f"Very low contrast / near-flat image (std={std:.1f})")
    elif std < 18.0:
        dyn_score = 18.0
        issues.append(f"Low tonal contrast (std={std:.1f})")
    scores["tonal_dynamics"] = dyn_score

    # 3. Mode-specific structural quality (25 pts)
    struct_score = 25.0
    extra_metrics: dict[str, Any] = {}
    if mode == "pixel":
        semi_alpha = int(np.sum((alpha > 0) & (alpha < 255)))
        fg = arr[alpha == 255, :3]
        unique_colors = int(len(np.unique(fg, axis=0))) if len(fg) > 0 else 0
        extra_metrics["unique_colors"] = unique_colors
        extra_metrics["semi_transparent_pixels"] = semi_alpha
        if semi_alpha > 0:
            struct_score -= 12.0
            issues.append(f"Found {semi_alpha} semi-transparent pixels; pixel art requires hard binary alpha")
        if unique_colors > max_colors:
            struct_score -= 10.0
            issues.append(f"Palette has {unique_colors} colors, exceeding limit {max_colors}")
        if unique_colors == 0:
            struct_score = 0.0
            issues.append("Sprite has zero opaque foreground pixels")
    elif mode == "ui":
        report = ui_report or {}
        extra_metrics.update({k: v for k, v in report.items() if k not in ("issues", "warnings")})
        # A piece that cannot be used as it is weighs more than one that only keeps a fixed size.
        struct_score -= min(25.0, 16.0 * len(report.get("issues", [])) + 5.0 * len(report.get("warnings", [])))
        issues.extend([*report.get("issues", []), *report.get("warnings", [])])
    elif mode == "sheet":
        ratio = w / max(1, h)
        extra_metrics["aspect_ratio"] = round(ratio, 3)
        if ratio < 1.3:
            struct_score -= 10.0
            issues.append(f"Turnaround sheet aspect ratio {ratio:.2f} is too narrow for 4 horizontal views")
    else:
        # Edge clipping heuristic: check if subject touches all 4 outer edges uniformly
        border_std = float(np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]], axis=0).std())
        extra_metrics["border_std"] = round(border_std, 2)
    scores["structure"] = max(0.0, struct_score)

    # 4. Color fidelity / reference consistency (25 pts)
    ref_score = 25.0
    if reference_path and Path(reference_path).exists():
        ref = Image.open(reference_path).convert("RGB").resize((min(256, w), min(256, h)), Image.Resampling.BILINEAR)
        cur = img.convert("RGB").resize((min(256, w), min(256, h)), Image.Resampling.BILINEAR)
        r_arr = np.asarray(ref, dtype=np.float32)
        c_arr = np.asarray(cur, dtype=np.float32)
        mean_diff = float(np.linalg.norm(r_arr.mean(axis=(0, 1)) - c_arr.mean(axis=(0, 1))))
        extra_metrics["color_mean_diff"] = round(mean_diff, 2)
        if mean_diff > 75.0:
            ref_score -= 10.0
            issues.append(f"Significant color drift vs reference (RGB mean diff={mean_diff:.1f})")
    scores["fidelity"] = max(0.0, ref_score)

    total = round(sum(scores.values()), 1)
    return {
        "path": str(path),
        "mode": mode,
        "width": w,
        "height": h,
        "total_score": total,
        "passed": total >= 85.0 and len([i for i in issues if "zero opaque" in i]) == 0,
        "scores": scores,
        "metrics": extra_metrics,
        "issues": issues,
    }
