"""Pluggable domain-specific QA analyzers for The Silent Cartographer V2.1 (CPU-only, <1s)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image


@dataclass
class DomainResult:
    """Mutable scorecard accumulator shared between qa.py Shared Core and domain analyzers."""

    breakdown: dict[str, float] = field(
        default_factory=lambda: {
            "technical_hygiene": 25.0,
            "tonal_and_visual": 25.0,
            "domain_structure": 25.0,
            "fidelity_and_consistency": 25.0,
        }
    )
    metrics: dict[str, Any] = field(default_factory=dict)
    diagnostics: dict[str, Any] = field(default_factory=dict)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    fatal_issues: list[dict[str, Any]] = field(default_factory=list)
    remediations: list[str] = field(default_factory=list)
    fix_actions: list[dict[str, Any]] = field(default_factory=list)

    def add_finding(
        self,
        *,
        code: str,
        severity: str,
        dimension: str,
        deduction: float,
        message: str,
        remediation: str | None = None,
        fix_action: dict[str, Any] | None = None,
    ) -> None:
        self.breakdown[dimension] = max(0.0, self.breakdown[dimension] - float(deduction))
        entry: dict[str, Any] = {
            "code": code,
            "severity": severity,
            "message": message,
            "deduction": round(float(deduction), 1),
        }
        if fix_action is not None:
            entry["fix_action"] = fix_action
            self.fix_actions.append(fix_action)
        if severity == "fatal":
            self.fatal_issues.append(entry)
        else:
            self.warnings.append(entry)
        if remediation:
            self.remediations.append(remediation)


def _luminance(rgb: np.ndarray) -> np.ndarray:
    """Rec.709 luminance in [0, 255] float32."""
    return 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]


def _laplacian(gray: np.ndarray) -> np.ndarray:
    """3x3 discrete Laplacian on float32 2D grayscale image."""
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return np.zeros((1, 1), dtype=np.float32)
    return (
        -4.0 * gray[1:-1, 1:-1]
        + gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
    )


def _rgb_to_lab(rgb_u8_or_f32: np.ndarray) -> np.ndarray:
    """Fast vectorized sRGB [0..255] -> CIE Lab (D65) in pure NumPy."""
    srgb = np.clip(rgb_u8_or_f32.astype(np.float32) / 255.0, 0.0, 1.0)
    lin = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    x = lin[..., 0] * 0.4124564 + lin[..., 1] * 0.3575761 + lin[..., 2] * 0.1804375
    y = lin[..., 0] * 0.2126729 + lin[..., 1] * 0.7151522 + lin[..., 2] * 0.0721750
    z = lin[..., 0] * 0.0193339 + lin[..., 1] * 0.1191920 + lin[..., 2] * 0.9503041
    x /= 0.95047
    z /= 1.08883
    eps = 0.008856
    kappa = 903.3
    fx = np.where(x > eps, np.cbrt(x), (kappa * x + 16.0) / 116.0)
    fy = np.where(y > eps, np.cbrt(y), (kappa * y + 16.0) / 116.0)
    fz = np.where(z > eps, np.cbrt(z), (kappa * z + 16.0) / 116.0)
    L = 116.0 * fy - 16.0
    a = 500.0 * (fx - fy)
    b = 200.0 * (fy - fz)
    return np.stack([L, a, b], axis=-1)


def _otsu_silhouette(gray: np.ndarray) -> tuple[float, float]:
    """Return (silhouette_contrast_0_1, otsu_separation_0_1) on a 25% thumbnail."""
    h, w = gray.shape
    tw, th = max(16, w // 4), max(16, h // 4)
    thumb = np.asarray(
        Image.fromarray(np.clip(gray, 0, 255).astype(np.uint8), mode="L").resize(
            (tw, th), Image.Resampling.BILINEAR
        ),
        dtype=np.float32,
    )
    hist, _ = np.histogram(thumb.ravel(), bins=256, range=(0.0, 256.0))
    total = float(thumb.size)
    if total <= 0:
        return 0.0, 0.0
    probs = hist.astype(np.float64) / total
    bins = np.arange(256, dtype=np.float64)
    omega = np.cumsum(probs)
    mu = np.cumsum(probs * bins)
    mu_t = mu[-1]
    denom = omega * (1.0 - omega)
    valid = denom > 1e-12
    between = np.zeros(256, dtype=np.float64)
    between[valid] = ((mu_t * omega[valid] - mu[valid]) ** 2) / denom[valid]
    best_t = int(np.argmax(between))
    total_var = float(np.var(thumb))
    otsu_sep = float(between[best_t] / (total_var + 1e-6))
    fg = thumb[thumb >= best_t]
    bg = thumb[thumb < best_t]
    contrast = float(abs(float(fg.mean()) - float(bg.mean())) / 255.0) if (fg.size and bg.size) else 0.0
    return round(contrast, 3), round(min(1.0, otsu_sep), 3)


def _detect_corner_watermark(gray: np.ndarray) -> tuple[float, list[str]]:
    """Detect localized high-frequency text/signature anomalies in bottom-left / bottom-right 12% corners."""
    h, w = gray.shape
    if min(h, w) < 128:
        return 0.0, []
    ch = max(16, int(round(h * 0.12)))
    cw = max(16, int(round(w * 0.12)))

    abs_lap = np.abs(_laplacian(gray))
    # Pad back to (h, w)
    edge_map = np.zeros((h, w), dtype=np.float32)
    edge_map[1:-1, 1:-1] = abs_lap

    # Interior reference zone (middle 56% x 56%)
    iy0, iy1 = int(h * 0.22), int(h * 0.78)
    ix0, ix1 = int(w * 0.22), int(w * 0.78)
    interior = edge_map[iy0:iy1, ix0:ix1]
    interior_hf = float((interior > 22.0).mean())
    interior_mean = float(interior.mean())

    corners = {
        "bottom_right": (
            edge_map[h - ch : h, w - cw : w],
            edge_map[max(0, h - 2 * ch) : h - ch, max(0, w - 2 * cw) : w],
        ),
        "bottom_left": (
            edge_map[h - ch : h, 0:cw],
            edge_map[max(0, h - 2 * ch) : h - ch, 0 : min(w, 2 * cw)],
        ),
    }

    max_score = 0.0
    flagged: list[str] = []
    for name, (patch, adjacent) in corners.items():
        corner_hf = float((patch > 22.0).mean())
        corner_mean = float(patch.mean())
        adj_hf = float((adjacent > 22.0).mean()) if adjacent.size else 0.0
        # Watermark signature creates a sharp localized stroke density spike vs BOTH interior and adjacent band
        base_hf = max(interior_hf, adj_hf, 0.008)
        hf_ratio = corner_hf / base_hf
        mean_ratio = corner_mean / max(interior_mean, 1.5)
        score = min(hf_ratio, mean_ratio * 1.4)
        max_score = max(max_score, score)
        if corner_hf >= 0.035 and hf_ratio > 3.2 and corner_mean > 6.5 and corner_hf > adj_hf * 2.5:
            flagged.append(name)

    return round(max_score, 2), flagged


def measure_pixel_grid_metrics(
    rgb: np.ndarray,
    expected_grid: int | None = None,
) -> dict[str, Any]:
    """Ported from pixel-lora-eval with optimal phase search (QA_METHODOLOGY 2.3)."""
    h, w, _ = rgb.shape
    dx = np.mean(np.abs(rgb[:, 1:, :] - rgb[:, :-1, :]), axis=2)  # (h, w-1)
    dy = np.mean(np.abs(rgb[1:, :, :] - rgb[:-1, :, :]), axis=2)  # (h-1, w)

    candidates = [4, 5, 6, 8, 10, 12, 16, 32]
    if expected_grid and expected_grid not in candidates:
        candidates.append(expected_grid)

    best: dict[str, Any] | None = None
    eps = 1e-4

    for g in sorted(set(candidates)):
        if g < 2 or g > min(w, h) // 8:
            continue

        # Optimal phase along X and Y
        best_rx, best_px = 0.0, g - 1
        for px in range(g):
            bx = np.arange(px, w - 1, g)
            if bx.size == 0:
                continue
            mask_x = np.zeros(w - 1, dtype=bool)
            mask_x[bx] = True
            if not (~mask_x).any():
                continue
            edge_x = float(dx[:, mask_x].mean())
            in_x = float(dx[:, ~mask_x].mean())
            rx = edge_x / (in_x + eps)
            if rx > best_rx:
                best_rx, best_px = rx, px

        best_ry, best_py = 0.0, g - 1
        for py in range(g):
            by = np.arange(py, h - 1, g)
            if by.size == 0:
                continue
            mask_y = np.zeros(h - 1, dtype=bool)
            mask_y[by] = True
            if not (~mask_y).any():
                continue
            edge_y = float(dy[mask_y, :].mean())
            in_y = float(dy[~mask_y, :].mean())
            ry = edge_y / (in_y + eps)
            if ry > best_ry:
                best_ry, best_py = ry, py

        edge_ratio = min(best_rx, best_ry)

        # Phase-aligned nearest-neighbor roundtrip
        ox = (best_px + 1) % g
        oy = (best_py + 1) % g
        cw = ((w - ox) // g) * g
        ch = ((h - oy) // g) * g
        if cw < g or ch < g:
            continue
        cropped = rgb[oy : oy + ch, ox : ox + cw, :]
        blocks = cropped.reshape(ch // g, g, cw // g, g, 3)
        centers = blocks[:, g // 2, :, g // 2, :]
        reconstructed = np.repeat(np.repeat(centers, g, axis=0), g, axis=1)
        diff = np.abs(cropped - reconstructed)
        nn_mae = float(diff.mean())
        dirty_pct = float((diff.max(axis=2) > 15.0).mean() * 100.0)

        cand = {
            "grid": g,
            "phase_x": best_px,
            "phase_y": best_py,
            "native_res": f"{cw // g}x{ch // g}",
            "edge_ratio": round(edge_ratio, 2),
            "edge_ratio_x": round(best_rx, 2),
            "edge_ratio_y": round(best_ry, 2),
            "nn_mae": round(nn_mae, 2),
            "dirty_pct": round(dirty_pct, 2),
        }
        if best is None or cand["edge_ratio"] > best["edge_ratio"]:
            best = cand

    return best or {
        "grid": 1,
        "phase_x": 0,
        "phase_y": 0,
        "native_res": f"{w}x{h}",
        "edge_ratio": 1.0,
        "nn_mae": 0.0,
        "dirty_pct": 0.0,
    }


def analyze_concept_style(
    img: Image.Image,
    rgb: np.ndarray,
    alpha: np.ndarray,
    res: DomainResult,
    *,
    mode: str = "concept",
    pipeline: str | None = None,
    reference_path: Path | str | None = None,
) -> None:
    """Domain 2: concept / style / pose / anima analyzer."""
    h, w, _ = rgb.shape
    gray = _luminance(rgb)
    rgb_std = float(rgb.std())

    # 1. Sharpness / Laplacian variance blur guard
    lap = _laplacian(gray)
    lap_var = float(np.var(lap))
    lap_p98 = float(np.percentile(np.abs(lap), 98))
    res.metrics["laplacian_var"] = round(lap_var, 2)
    res.metrics["laplacian_p98"] = round(lap_p98, 2)
    if rgb_std >= 8.0:
        # Clean flat illustrations retain crisp edge jumps (high lap_p98) despite flat fills;
        # true blur suppresses BOTH overall Laplacian variance and 98th-percentile edge strength.
        if (lap_var < 18.0 and lap_p98 < 18.0) or lap_var < 4.0:
            res.add_finding(
                code="severe_blur",
                severity="fatal",
                dimension="technical_hygiene",
                deduction=14.0,
                message=f"Image is severely blurred / out-of-focus (laplacian_var={lap_var:.1f}, p98={lap_p98:.1f}).",
                remediation="Re-render with a fresh seed or higher detail steps / dual-pass polish.",
                fix_action={
                    "id": "fix_blur_reroll",
                    "issue_code": "severe_blur",
                    "severity": "fatal",
                    "label_zh": "更换种子重新渲染以消除失焦",
                    "label_en": "Reroll seed to fix severe blur",
                    "auto_applicable": True,
                    "requires_rerender": True,
                    "op": "vary_seed",
                    "params": {"seed_delta": 1},
                },
            )
        elif lap_var < 45.0 and lap_p98 < 28.0:
            res.add_finding(
                code="soft_blur",
                severity="warning",
                dimension="technical_hygiene",
                deduction=6.0,
                message=f"Image sharpness is soft (laplacian_var={lap_var:.1f}, p98={lap_p98:.1f}).",
                remediation="Consider enabling dual-pass micro-texture polish.",
                fix_action={
                    "id": "fix_soft_dual_pass",
                    "issue_code": "soft_blur",
                    "severity": "warning",
                    "label_zh": "开启双阶精修提升清晰度",
                    "label_en": "Enable dual-pass polish for sharpness",
                    "auto_applicable": True,
                    "requires_rerender": True,
                    "op": "enable_dual_pass",
                    "params": {"polish_denoise": 0.25},
                },
            )

    # 2. Corner signature / watermark anomaly detector
    wm_score, flagged_corners = _detect_corner_watermark(gray)
    res.metrics["corner_watermark_score"] = wm_score
    res.diagnostics["corner_watermark"] = {
        "anomaly_score": wm_score,
        "flagged_corners": flagged_corners,
    }
    if flagged_corners:
        res.add_finding(
            code="corner_watermark_anomaly",
            severity="fatal",
            dimension="domain_structure",
            deduction=20.0,
            message=f"Corner signature/watermark anomaly detected in {', '.join(flagged_corners)} (score={wm_score:.2f}).",
            remediation="Reroll seed or remove watermark-prone LoRA.",
            fix_action={
                "id": "fix_watermark_reroll",
                "issue_code": "corner_watermark_anomaly",
                "severity": "fatal",
                "label_zh": "更换种子以避开角落签名水印",
                "label_en": "Reroll seed to clear corner watermark",
                "auto_applicable": True,
                "requires_rerender": True,
                "op": "vary_seed",
                "params": {"seed_delta": 1},
            },
        )

    # 3. 25% thumbnail silhouette readability
    sil_contrast, otsu_sep = _otsu_silhouette(gray)
    res.metrics["silhouette_contrast"] = sil_contrast
    res.diagnostics["silhouette_25pct"] = {
        "contrast": sil_contrast,
        "otsu_separation": otsu_sep,
    }
    if rgb_std >= 8.0 and sil_contrast < 0.14:
        res.add_finding(
            code="weak_thumbnail_silhouette",
            severity="warning",
            dimension="tonal_and_visual",
            deduction=5.0,
            message=f"Weak 25% thumbnail silhouette readability (contrast={sil_contrast:.3f}).",
            remediation="Increase figure-ground lighting separation or rim light.",
        )

    # 4. Grayscale value-focus check (top 10% brightest pixels concentration in core region)
    y_std = float(gray.std())
    if y_std >= 12.0:
        p90 = float(np.percentile(gray, 90))
        bright = gray >= p90
        y0, y1 = int(h * 0.15), int(h * 0.85)
        x0, x1 = int(w * 0.15), int(w * 0.85)
        core_mask = np.zeros((h, w), dtype=bool)
        core_mask[y0:y1, x0:x1] = True
        bright_count = int(bright.sum())
        vfr = float((bright & core_mask).sum()) / max(1, bright_count)
    else:
        vfr = 0.5
    res.metrics["value_focus_ratio"] = round(vfr, 3)
    res.diagnostics["value_focus"] = {"top10_center_ratio": round(vfr, 3)}
    if y_std >= 15.0 and vfr < 0.18:
        res.add_finding(
            code="scattered_value_focus",
            severity="warning",
            dimension="tonal_and_visual",
            deduction=4.0,
            message=f"Brightest highlights sit mostly outside the core visual area (value_focus_ratio={vfr:.2f}).",
            remediation="Refocus key lighting onto the central subject.",
        )

    # 5. Reference / style-transfer delta
    if reference_path and Path(reference_path).exists():
        rw, rh = min(256, w), min(256, h)
        ref = np.asarray(
            Image.open(reference_path).convert("RGB").resize((rw, rh), Image.Resampling.BILINEAR),
            dtype=np.float32,
        )
        cur = np.asarray(
            img.convert("RGB").resize((rw, rh), Image.Resampling.BILINEAR),
            dtype=np.float32,
        )
        delta_pct = float(np.abs(cur - ref).mean() / 255.0 * 100.0)
        mean_diff = float(np.linalg.norm(ref.mean(axis=(0, 1)) - cur.mean(axis=(0, 1))))
        res.metrics["delta_pct"] = round(delta_pct, 2)
        res.metrics["color_mean_diff"] = round(mean_diff, 2)
        if mode == "style":
            if delta_pct < 4.0:
                res.add_finding(
                    code="low_style_transfer_delta",
                    severity="warning",
                    dimension="fidelity_and_consistency",
                    deduction=8.0,
                    message=f"Style transfer change vs reference is very low (delta_pct={delta_pct:.2f}%).",
                    remediation="Increase style strength or adjust style prompt.",
                )
            if mean_diff > 105.0:
                res.add_finding(
                    code="color_drift_vs_reference",
                    severity="warning",
                    dimension="fidelity_and_consistency",
                    deduction=8.0,
                    message=f"Large color shift vs reference (RGB mean diff={mean_diff:.1f}).",
                    remediation="Enable MKL color match if palette fidelity is desired.",
                    fix_action={
                        "id": "fix_style_color_match",
                        "issue_code": "color_drift_vs_reference",
                        "severity": "warning",
                        "label_zh": "开启 MKL 色彩对齐",
                        "label_en": "Enable MKL color match",
                        "auto_applicable": True,
                        "requires_rerender": False,
                        "op": "toggle_color_match",
                        "params": {"enabled": True, "strength": 0.70},
                    },
                )
        elif mean_diff > 75.0:
            res.add_finding(
                code="color_drift_vs_reference",
                severity="warning",
                dimension="fidelity_and_consistency",
                deduction=10.0,
                message=f"Significant color drift vs reference (RGB mean diff={mean_diff:.1f}).",
                remediation="Enable MKL color match to preserve reference tones.",
                fix_action={
                    "id": "fix_ref_color_match",
                    "issue_code": "color_drift_vs_reference",
                    "severity": "warning",
                    "label_zh": "开启 MKL 色彩对齐",
                    "label_en": "Enable MKL color match",
                    "auto_applicable": True,
                    "requires_rerender": False,
                    "op": "toggle_color_match",
                    "params": {"enabled": True, "strength": 0.70},
                },
            )

    # 6. Anima 16px divisibility check
    if pipeline and "anima" in pipeline.lower():
        aligned = (w % 16 == 0) and (h % 16 == 0)
        res.metrics["anima_aligned_16"] = aligned
        if not aligned:
            res.add_finding(
                code="anima_resolution_unaligned",
                severity="fatal",
                dimension="technical_hygiene",
                deduction=15.0,
                message=f"Anima output dimensions {w}x{h} are not multiples of 16.",
                remediation="Align output width and height to 16px multiples.",
                fix_action={
                    "id": "fix_anima_dims_16",
                    "issue_code": "anima_resolution_unaligned",
                    "severity": "fatal",
                    "label_zh": "将 Anima 输出分辨率对齐为 16 的倍数",
                    "label_en": "Align Anima dimensions to multiples of 16",
                    "auto_applicable": True,
                    "requires_rerender": True,
                    "op": "align_dims_16",
                    "params": {},
                },
            )

    border_std = float(np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]], axis=0).std())
    res.metrics["border_std"] = round(border_std, 2)


def analyze_pixel_art(
    img: Image.Image,
    rgb: np.ndarray,
    alpha: np.ndarray,
    res: DomainResult,
    *,
    max_colors: int = 32,
    expected_grid: int | None = None,
) -> None:
    """Domain 3: True pixel-art analyzer with pixel-lora-eval grid metrics."""
    h, w, _ = rgb.shape
    arr_u8 = np.clip(rgb, 0, 255).astype(np.uint8)
    has_transparency = bool((alpha < 255).any())

    # 1. Hard binary alpha
    semi_alpha = int(np.sum((alpha > 0) & (alpha < 255)))
    fg_mask = (alpha == 255) if has_transparency else np.ones((h, w), dtype=bool)
    opaque_count = int(fg_mask.sum())
    fg_pixels = arr_u8[fg_mask]
    unique_colors = int(len(np.unique(fg_pixels, axis=0))) if opaque_count > 0 else 0

    res.metrics["unique_colors"] = unique_colors
    res.metrics["semi_transparent_pixels"] = semi_alpha
    res.metrics["opaque_pixels"] = opaque_count

    if opaque_count == 0:
        res.add_finding(
            code="empty_pixel_sprite",
            severity="fatal",
            dimension="domain_structure",
            deduction=25.0,
            message="Sprite has zero opaque foreground pixels.",
            remediation="Re-render sprite with clearer foreground/background contrast.",
            fix_action={
                "id": "fix_empty_sprite_reroll",
                "issue_code": "empty_pixel_sprite",
                "severity": "fatal",
                "label_zh": "更换种子重新生成精灵",
                "label_en": "Reroll seed for empty sprite",
                "auto_applicable": True,
                "requires_rerender": True,
                "op": "vary_seed",
                "params": {"seed_delta": 1},
            },
        )
        return

    if semi_alpha > 0:
        res.add_finding(
            code="pixel_semi_alpha",
            severity="fatal",
            dimension="domain_structure",
            deduction=15.0,
            message=f"Found {semi_alpha} semi-transparent pixels; pixel art requires hard binary alpha.",
            remediation="Run hard binary alpha threshold + re-quantize.",
            fix_action={
                "id": "fix_pixel_binary_alpha",
                "issue_code": "pixel_semi_alpha",
                "severity": "fatal",
                "label_zh": "强制硬二值透明通道并重新量化",
                "label_en": "Enforce hard binary alpha and re-quantize",
                "auto_applicable": True,
                "requires_rerender": False,
                "op": "re_quantize_palette",
                "params": {"max_colors": max_colors},
            },
        )

    # 2. Palette limit
    if unique_colors > max_colors:
        excess = unique_colors - max_colors
        sev = "fatal" if excess > 8 else "warning"
        ded = 12.0 if excess > 8 else 5.0
        res.add_finding(
            code="pixel_palette_overflow" if excess > 8 else "pixel_palette_exceeded",
            severity=sev,
            dimension="tonal_and_visual",
            deduction=ded,
            message=f"Palette has {unique_colors} colors, exceeding limit {max_colors}.",
            remediation=f"Re-quantize sprite palette to <= {max_colors} colors.",
            fix_action={
                "id": "fix_pixel_requantize",
                "issue_code": "pixel_palette_overflow" if excess > 8 else "pixel_palette_exceeded",
                "severity": sev,
                "label_zh": f"重新量化调色板至 {max_colors} 色以内",
                "label_en": f"Re-quantize palette to <= {max_colors} colors",
                "auto_applicable": True,
                "requires_rerender": False,
                "op": "re_quantize_palette",
                "params": {"max_colors": max_colors},
            },
        )

    # 3. True pixel grid lock metrics (for raw / upscaled renders >= 192px)
    if max(w, h) >= 192:
        grid_info = measure_pixel_grid_metrics(rgb, expected_grid=expected_grid)
        edge_ratio = float(grid_info["edge_ratio"])
        nn_mae = float(grid_info["nn_mae"])
        dirty_pct = float(grid_info["dirty_pct"])
        res.metrics["grid_cell"] = grid_info["grid"]
        res.metrics["edge_ratio"] = edge_ratio
        res.metrics["nn_mae"] = nn_mae
        res.metrics["dirty_pct"] = dirty_pct
        res.metrics["is_native_1x"] = False

        if edge_ratio < 1.45:
            res.add_finding(
                code="pixel_fake_grid",
                severity="fatal",
                dimension="domain_structure",
                deduction=18.0,
                message=(
                    f"Non-grid / mixel pixel art detected (edge_ratio={edge_ratio:.2f} < 1.45, "
                    f"dirty_pct={dirty_pct:.1f}%)."
                ),
                remediation="Use a true grid-locked pixel LoRA or run pixel re-grid quantization.",
                fix_action={
                    "id": "fix_pixel_regrid",
                    "issue_code": "pixel_fake_grid",
                    "severity": "fatal",
                    "label_zh": "执行网格锁定采样与色板量化",
                    "label_en": "Re-grid and re-quantize pixel sprite",
                    "auto_applicable": True,
                    "requires_rerender": False,
                    "op": "re_quantize_palette",
                    "params": {"max_colors": max_colors, "strip_orphans": True},
                },
            )
        elif edge_ratio < 2.0:
            res.add_finding(
                code="pixel_semi_aligned_grid",
                severity="warning",
                dimension="domain_structure",
                deduction=7.0,
                message=f"Semi-aligned pixel grid (edge_ratio={edge_ratio:.2f}, target >= 2.0).",
                remediation="Re-sample on detected integer pixel grid.",
                fix_action={
                    "id": "fix_pixel_regrid_warn",
                    "issue_code": "pixel_semi_aligned_grid",
                    "severity": "warning",
                    "label_zh": "对齐整数像素网格",
                    "label_en": "Snap sprite to integer pixel grid",
                    "auto_applicable": True,
                    "requires_rerender": False,
                    "op": "re_quantize_palette",
                    "params": {"max_colors": max_colors},
                },
            )

        if dirty_pct > 20.0:
            res.add_finding(
                code="pixel_high_dirty_pct",
                severity="fatal",
                dimension="fidelity_and_consistency",
                deduction=14.0,
                message=f"Pixel block internal variance too high (dirty_pct={dirty_pct:.1f}% > 20%).",
                remediation="Re-sample cells at grid center and re-quantize.",
                fix_action={
                    "id": "fix_pixel_dirty",
                    "issue_code": "pixel_high_dirty_pct",
                    "severity": "fatal",
                    "label_zh": "格心采样清除脏像素",
                    "label_en": "Center-sample grid cells to eliminate dirty pixels",
                    "auto_applicable": True,
                    "requires_rerender": False,
                    "op": "re_quantize_palette",
                    "params": {"max_colors": max_colors},
                },
            )
        elif dirty_pct > 12.0:
            res.add_finding(
                code="pixel_moderate_dirty_pct",
                severity="warning",
                dimension="fidelity_and_consistency",
                deduction=6.0,
                message=f"Pixel block dirty_pct={dirty_pct:.1f}% exceeds target 12%.",
                remediation="Re-quantize and snap to pixel grid.",
            )

        if nn_mae > 10.0:
            res.add_finding(
                code="pixel_high_nn_mae",
                severity="warning",
                dimension="fidelity_and_consistency",
                deduction=8.0,
                message=f"Nearest-neighbor roundtrip error is high (nn_mae={nn_mae:.2f} > 10.0).",
                remediation="Snap blocks to solid pixel colors.",
            )
        elif nn_mae > 6.5:
            res.add_finding(
                code="pixel_moderate_nn_mae",
                severity="warning",
                dimension="fidelity_and_consistency",
                deduction=5.0,
                message=f"Nearest-neighbor roundtrip error nn_mae={nn_mae:.2f} exceeds target 6.5.",
                remediation="Tighten palette quantization.",
            )
    else:
        # Native 1:1 sprite (e.g. 32x32, 64x64, 128x128)
        res.metrics["grid_cell"] = 1
        res.metrics["is_native_1x"] = True
        res.metrics["edge_ratio"] = None
        res.metrics["nn_mae"] = 0.0
        res.metrics["dirty_pct"] = 0.0

    # 4. touches_edge (foreground clipping against canvas borders)
    if has_transparency:
        top = fg_mask[0, :]
        bottom = fg_mask[-1, :]
        left = fg_mask[1:-1, 0] if h > 2 else np.zeros(0, dtype=bool)
        right = fg_mask[1:-1, -1] if h > 2 else np.zeros(0, dtype=bool)
        border_fg = int(top.sum() + bottom.sum() + left.sum() + right.sum())
        perim = max(1, 2 * (w + h) - 4)
        touches_pct = round(border_fg / perim * 100.0, 2)
        touches = touches_pct > 1.0
        res.metrics["touches_edge_pct"] = touches_pct
        res.metrics["touches_edge"] = touches
        if touches_pct > 5.0:
            res.add_finding(
                code="pixel_touches_edge",
                severity="warning",
                dimension="domain_structure",
                deduction=10.0,
                message=f"Sprite foreground clips against canvas edges ({touches_pct:.1f}% of perimeter).",
                remediation="Add margin / zoom out slightly or reroll seed so sprite is unclipped.",
                fix_action={
                    "id": "fix_edge_clip_reroll",
                    "issue_code": "pixel_touches_edge",
                    "severity": "warning",
                    "label_zh": "更换种子避免精灵贴边裁切",
                    "label_en": "Reroll seed to prevent edge clipping",
                    "auto_applicable": True,
                    "requires_rerender": True,
                    "op": "vary_seed",
                    "params": {"seed_delta": 1},
                },
            )
        elif touches_pct > 1.0:
            res.add_finding(
                code="pixel_minor_edge_touch",
                severity="warning",
                dimension="domain_structure",
                deduction=5.0,
                message=f"Sprite foreground slightly touches canvas edge ({touches_pct:.1f}% of perimeter).",
                remediation="Keep slight padding around sprite.",
            )

        # 5. orphan_1px_ratio (8-neighbor isolated foreground specks)
        pad = np.pad(fg_mask.astype(np.uint8), 1, mode="constant", constant_values=0)
        neighbors = (
            pad[:-2, :-2]
            + pad[:-2, 1:-1]
            + pad[:-2, 2:]
            + pad[1:-1, :-2]
            + pad[1:-1, 2:]
            + pad[2:, :-2]
            + pad[2:, 1:-1]
            + pad[2:, 2:]
        )
        orphans = int(np.sum(fg_mask & (neighbors == 0)))
        orphan_ratio = orphans / max(1, opaque_count)
        orphan_pct = round(orphan_ratio * 100.0, 2)
        res.metrics["orphan_1px_count"] = orphans
        res.metrics["orphan_1px_ratio"] = round(orphan_ratio, 4)
        res.metrics["orphan_1px_pct"] = orphan_pct
        if orphan_pct > 2.0:
            res.add_finding(
                code="pixel_orphan_noise",
                severity="warning",
                dimension="technical_hygiene",
                deduction=8.0,
                message=f"Detected {orphans} isolated 1px foreground specks ({orphan_pct:.2f}% of foreground).",
                remediation="Strip isolated 1px orphan noise pixels.",
                fix_action={
                    "id": "fix_strip_orphans",
                    "issue_code": "pixel_orphan_noise",
                    "severity": "warning",
                    "label_zh": "清理孤立 1px 噪点",
                    "label_en": "Remove isolated 1px orphan pixels",
                    "auto_applicable": True,
                    "requires_rerender": False,
                    "op": "re_quantize_palette",
                    "params": {"max_colors": max_colors, "strip_orphans": True},
                },
            )
        elif orphan_pct > 0.5:
            res.add_finding(
                code="pixel_minor_orphans",
                severity="warning",
                dimension="technical_hygiene",
                deduction=3.0,
                message=f"Detected {orphans} isolated 1px foreground specks ({orphan_pct:.2f}%).",
                remediation="Optionally strip stray 1px specks.",
                fix_action={
                    "id": "fix_strip_orphans_minor",
                    "issue_code": "pixel_minor_orphans",
                    "severity": "warning",
                    "label_zh": "清理少量孤立 1px 杂点",
                    "label_en": "Remove stray 1px specks",
                    "auto_applicable": True,
                    "requires_rerender": False,
                    "op": "re_quantize_palette",
                    "params": {"max_colors": max_colors, "strip_orphans": True},
                },
            )
    else:
        res.metrics["touches_edge_pct"] = 0.0
        res.metrics["touches_edge"] = False
        res.metrics["orphan_1px_count"] = 0
        res.metrics["orphan_1px_ratio"] = 0.0
        res.metrics["orphan_1px_pct"] = 0.0


def analyze_character_sheet(
    img: Image.Image,
    rgb: np.ndarray,
    alpha: np.ndarray,
    res: DomainResult,
) -> None:
    """Domain 4: 4-view character turnaround sheet analyzer."""
    h, w, _ = rgb.shape
    ratio = w / max(1, h)
    res.metrics["aspect_ratio"] = round(ratio, 3)

    # 1. Wide aspect ratio (>= 1.3)
    if ratio < 1.0:
        res.add_finding(
            code="sheet_narrow_aspect",
            severity="fatal",
            dimension="technical_hygiene",
            deduction=15.0,
            message=f"Turnaround sheet aspect ratio {ratio:.2f} is vertical/square; requires wide >= 1.30.",
            remediation="Use wide sheet aspect (e.g. 2000x1200).",
        )
    elif ratio < 1.3:
        res.add_finding(
            code="sheet_narrow_aspect",
            severity="warning",
            dimension="technical_hygiene",
            deduction=10.0,
            message=f"Turnaround sheet aspect ratio {ratio:.2f} is too narrow for 4 horizontal views.",
            remediation="Use wide sheet aspect (>= 1.30).",
        )

    gray = _luminance(rgb)
    chroma = rgb.max(axis=2) - rgb.min(axis=2)

    # 2. Pure white/neutral background cleanliness (outer borders + quarter gutters)
    bm_y = max(2, int(h * 0.025))
    bm_x = max(2, int(w * 0.012))
    bg_samples: list[np.ndarray] = [
        gray[:bm_y, :].ravel(),
        gray[-bm_y:, :].ravel(),
        gray[:, :bm_x].ravel(),
        gray[:, -bm_x:].ravel(),
    ]
    bg_chroma: list[np.ndarray] = [
        chroma[:bm_y, :].ravel(),
        chroma[-bm_y:, :].ravel(),
        chroma[:, :bm_x].ravel(),
        chroma[:, -bm_x:].ravel(),
    ]
    gw = max(2, int(w * 0.008))
    for k in (1, 2, 3):
        gx = (w * k) // 4
        bg_samples.append(gray[:, max(0, gx - gw) : min(w, gx + gw)].ravel())
        bg_chroma.append(chroma[:, max(0, gx - gw) : min(w, gx + gw)].ravel())
    all_bg_l = np.concatenate(bg_samples)
    all_bg_c = np.concatenate(bg_chroma)
    bg_clean_pct = float(((all_bg_l >= 236.0) & (all_bg_c <= 22.0)).mean() * 100.0)
    res.metrics["background_clean_pct"] = round(bg_clean_pct, 2)

    if bg_clean_pct < 75.0:
        res.add_finding(
            code="sheet_background_leak",
            severity="fatal",
            dimension="tonal_and_visual",
            deduction=14.0,
            message=f"Sheet background is not clean white/neutral ({bg_clean_pct:.1f}% clean, target >= 90%).",
            remediation="Set grounding_px=0 to eliminate source background bleed.",
            fix_action={
                "id": "fix_sheet_bg_grounding",
                "issue_code": "sheet_background_leak",
                "severity": "fatal",
                "label_zh": "将 grounding_px 设为 0 以恢复纯白底",
                "label_en": "Set grounding_px=0 for clean white background",
                "auto_applicable": True,
                "requires_rerender": True,
                "op": "set_grounding_zero",
                "params": {"grounding_px": 0},
            },
        )
    elif bg_clean_pct < 90.0:
        res.add_finding(
            code="sheet_background_tint",
            severity="warning",
            dimension="tonal_and_visual",
            deduction=6.0,
            message=f"Sheet background has mild tint/clutter ({bg_clean_pct:.1f}% clean).",
            remediation="Ensure grounding_px=0 for pure studio white background.",
            fix_action={
                "id": "fix_sheet_bg_grounding_warn",
                "issue_code": "sheet_background_tint",
                "severity": "warning",
                "label_zh": "将 grounding_px 归零",
                "label_en": "Set grounding_px=0",
                "auto_applicable": True,
                "requires_rerender": True,
                "op": "set_grounding_zero",
                "params": {"grounding_px": 0},
            },
        )

    # 3. 4 horizontal quarter panels foreground presence
    # Subject pixels are distinctly non-white / non-pale-gray
    fg_global = (gray < 200.0) | (chroma > 24.0)
    pw = w // 4
    inset_x = max(4, int(pw * 0.08))
    inset_y = max(4, int(h * 0.06))
    panel_coverages: list[float] = []
    panel_present: list[bool] = []
    panel_hists: list[np.ndarray] = []
    body_tops: list[int] = []
    body_bottoms: list[int] = []

    for i in range(4):
        x0 = i * pw + inset_x
        x1 = (i + 1) * pw - inset_x if i < 3 else w - inset_x
        sub_fg = fg_global[inset_y : h - inset_y, x0:x1]
        sub_rgb = rgb[inset_y : h - inset_y, x0:x1, :]
        cov = float(sub_fg.mean()) if sub_fg.size else 0.0
        panel_coverages.append(round(cov * 100.0, 2))
        present = cov >= 0.015
        panel_present.append(present)

        if present:
            # Quantized 4x4x4 = 64-bin RGB histogram on foreground pixels
            fg_vals = sub_rgb[sub_fg]
            bins = (
                np.minimum(3, (fg_vals[:, 0] // 64).astype(np.int32)) * 16
                + np.minimum(3, (fg_vals[:, 1] // 64).astype(np.int32)) * 4
                + np.minimum(3, (fg_vals[:, 2] // 64).astype(np.int32))
            )
            hist = np.bincount(bins, minlength=64).astype(np.float64)
            hist /= max(1.0, hist.sum())
            panel_hists.append(hist)

            # Body panels 2-4 (indices 1, 2, 3): head-to-foot vertical span
            if i >= 1:
                row_frac = sub_fg.mean(axis=1)
                active_rows = np.where(row_frac >= 0.05)[0]
                if active_rows.size > 0:
                    body_tops.append(int(active_rows[0]))
                    body_bottoms.append(int(active_rows[-1]))

    present_count = sum(panel_present)
    res.metrics["panels_present"] = present_count
    res.metrics["panel_coverages_pct"] = panel_coverages

    if present_count < 4:
        missing = 4 - present_count
        res.add_finding(
            code="sheet_missing_panel",
            severity="fatal",
            dimension="domain_structure",
            deduction=min(25.0, 10.0 * missing),
            message=f"Character sheet is missing {missing} of 4 horizontal panels (detected {present_count}/4).",
            remediation="Reroll seed to generate all 4 turnaround views.",
            fix_action={
                "id": "fix_sheet_missing_panel",
                "issue_code": "sheet_missing_panel",
                "severity": "fatal",
                "label_zh": "更换种子重新生成完整四视图",
                "label_en": "Reroll seed for complete 4-panel sheet",
                "auto_applicable": True,
                "requires_rerender": True,
                "op": "vary_seed",
                "params": {"seed_delta": 1},
            },
        )

    # 4. Head-to-foot vertical span consistency across body panels 2-4
    if len(body_tops) >= 2:
        inner_h = max(1, h - 2 * inset_y)
        top_spread_pct = (max(body_tops) - min(body_tops)) / inner_h * 100.0
        bot_spread_pct = (max(body_bottoms) - min(body_bottoms)) / inner_h * 100.0
        span_spread_pct = round(max(top_spread_pct, bot_spread_pct), 2)
        res.metrics["body_vertical_spread_pct"] = span_spread_pct
        if span_spread_pct > 10.0:
            res.add_finding(
                code="sheet_height_inconsistent",
                severity="fatal",
                dimension="domain_structure",
                deduction=12.0,
                message=f"Body panels 2-4 vertical head/foot alignment drifts by {span_spread_pct:.1f}% (> 10%).",
                remediation="Reroll seed with tighter turnaround alignment prompt.",
                fix_action={
                    "id": "fix_sheet_height_reroll",
                    "issue_code": "sheet_height_inconsistent",
                    "severity": "fatal",
                    "label_zh": "更换种子对齐四视图身高基线",
                    "label_en": "Reroll seed to align body panel heights",
                    "auto_applicable": True,
                    "requires_rerender": True,
                    "op": "vary_seed",
                    "params": {"seed_delta": 1},
                },
            )
        elif span_spread_pct > 5.0:
            res.add_finding(
                code="sheet_height_drift",
                severity="warning",
                dimension="domain_structure",
                deduction=6.0,
                message=f"Body panels 2-4 vertical head/foot span varies by {span_spread_pct:.1f}%.",
                remediation="Check front/side/back standing baseline alignment.",
            )
    else:
        res.metrics["body_vertical_spread_pct"] = 0.0

    # 5. Cross-panel foreground color histogram consistency (Bhattacharyya coefficient)
    if len(panel_hists) >= 2:
        sims: list[float] = []
        for a in range(len(panel_hists)):
            for b in range(a + 1, len(panel_hists)):
                sims.append(float(np.sum(np.sqrt(panel_hists[a] * panel_hists[b]))))
        mean_sim = round(float(np.mean(sims)), 3)
        res.metrics["panel_color_similarity"] = mean_sim
        if mean_sim < 0.60:
            res.add_finding(
                code="sheet_palette_drift",
                severity="fatal",
                dimension="fidelity_and_consistency",
                deduction=15.0,
                message=f"Cross-panel foreground palette consistency is low (similarity={mean_sim:.3f} < 0.60).",
                remediation="Reroll seed or anchor identity reference to prevent costume/color drift.",
                fix_action={
                    "id": "fix_sheet_palette_reroll",
                    "issue_code": "sheet_palette_drift",
                    "severity": "fatal",
                    "label_zh": "更换种子修复四视图配色漂移",
                    "label_en": "Reroll seed to fix cross-panel palette drift",
                    "auto_applicable": True,
                    "requires_rerender": True,
                    "op": "vary_seed",
                    "params": {"seed_delta": 1},
                },
            )
        elif mean_sim < 0.75:
            res.add_finding(
                code="sheet_palette_variation",
                severity="warning",
                dimension="fidelity_and_consistency",
                deduction=7.0,
                message=f"Mild color variation across turnaround panels (similarity={mean_sim:.3f}).",
                remediation="Verify outfit colors stay consistent across views.",
            )
    else:
        res.metrics["panel_color_similarity"] = 0.0


def _binary_dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    """Fast pure-NumPy square morphological dilation."""
    out = mask.copy()
    for _ in range(radius):
        p = np.pad(out, 1, mode="constant", constant_values=False)
        out = (
            p[:-2, :-2]
            | p[:-2, 1:-1]
            | p[:-2, 2:]
            | p[1:-1, :-2]
            | p[1:-1, 1:-1]
            | p[1:-1, 2:]
            | p[2:, :-2]
            | p[2:, 1:-1]
            | p[2:, 2:]
        )
    return out


def _binary_erode(mask: np.ndarray, radius: int) -> np.ndarray:
    """Fast pure-NumPy square morphological erosion."""
    out = mask.copy()
    for _ in range(radius):
        p = np.pad(out, 1, mode="constant", constant_values=False)
        out = (
            p[:-2, :-2]
            & p[:-2, 1:-1]
            & p[:-2, 2:]
            & p[1:-1, :-2]
            & p[1:-1, 1:-1]
            & p[1:-1, 2:]
            & p[2:, :-2]
            & p[2:, 1:-1]
            & p[2:, 2:]
        )
    return out


def analyze_edit_inpaint(
    img: Image.Image,
    rgb: np.ndarray,
    alpha: np.ndarray,
    res: DomainResult,
    *,
    reference_path: Path | str | None = None,
    mask_path: Path | str | None = None,
    pipeline: str | None = None,
) -> None:
    """Domain 5: Edit & local mask inpainting analyzer."""
    h, w, _ = rgb.shape

    if reference_path and Path(reference_path).exists():
        ref_img = Image.open(reference_path).convert("RGB").resize((w, h), Image.Resampling.BILINEAR)
        ref_rgb = np.asarray(ref_img, dtype=np.float32)

        if mask_path and Path(mask_path).exists():
            m_img = Image.open(mask_path).convert("L").resize((w, h), Image.Resampling.BILINEAR)
            m_arr = np.asarray(m_img, dtype=np.float32) / 255.0
            edited_mask = m_arr >= 0.5
            unmasked = m_arr < 0.1

            diff = np.abs(rgb - ref_rgb)
            outside_mae = float(diff[unmasked].mean()) if unmasked.any() else 0.0
            inside_mae = float(diff[edited_mask].mean()) if edited_mask.any() else 0.0
            res.metrics["outside_mae"] = round(outside_mae, 2)
            res.metrics["inside_mae"] = round(inside_mae, 2)

            # 1. Unmasked region preservation (<= 8.0 target; > 18.0 fatal)
            if unmasked.any():
                if outside_mae > 18.0:
                    res.add_finding(
                        code="inpaint_outside_drift",
                        severity="fatal",
                        dimension="fidelity_and_consistency",
                        deduction=20.0,
                        message=(
                            f"Severe unmasked region drift detected (outside_mae={outside_mae:.2f} > 18.0; "
                            "target <= 8.0)."
                        ),
                        remediation="Composite unmasked pixels directly from source or feather mask cleanly.",
                        fix_action={
                            "id": "fix_inpaint_outside_drift",
                            "issue_code": "inpaint_outside_drift",
                            "severity": "fatal",
                            "label_zh": "羽化遮罩并保护未遮罩区域",
                            "label_en": "Feather mask and lock unmasked region",
                            "auto_applicable": True,
                            "requires_rerender": True,
                            "op": "feather_mask",
                            "params": {"feather_px": 6, "denoise": 0.65},
                        },
                    )
                elif outside_mae > 8.0:
                    res.add_finding(
                        code="inpaint_outside_mild_drift",
                        severity="warning",
                        dimension="fidelity_and_consistency",
                        deduction=8.0,
                        message=f"Unmasked region shows drift (outside_mae={outside_mae:.2f}, target <= 8.0).",
                        remediation="Reduce feather radius or tighten unmasked pixel preservation.",
                        fix_action={
                            "id": "fix_inpaint_outside_mild",
                            "issue_code": "inpaint_outside_mild_drift",
                            "severity": "warning",
                            "label_zh": "收紧遮罩羽化以减少未遮罩漂移",
                            "label_en": "Adjust mask feathering to reduce outside drift",
                            "auto_applicable": True,
                            "requires_rerender": True,
                            "op": "feather_mask",
                            "params": {"feather_px": 4},
                        },
                    )

            # 2. Edited-area effective change rate
            if edited_mask.any() and inside_mae < 3.0:
                res.add_finding(
                    code="inpaint_no_effect",
                    severity="warning",
                    dimension="domain_structure",
                    deduction=10.0,
                    message=f"Edited mask region shows negligible change (inside_mae={inside_mae:.2f} < 3.0).",
                    remediation="Increase denoise strength or strengthen edit prompt.",
                    fix_action={
                        "id": "fix_inpaint_noop_reroll",
                        "issue_code": "inpaint_no_effect",
                        "severity": "warning",
                        "label_zh": "更换种子重新局部重绘",
                        "label_en": "Reroll seed for stronger inpaint change",
                        "auto_applicable": True,
                        "requires_rerender": True,
                        "op": "vary_seed",
                        "params": {"seed_delta": 1},
                    },
                )

            # 3. Mask boundary seam gradient ratio
            if edited_mask.any() and unmasked.any():
                seam_band = _binary_dilate(edited_mask, 2) & ~_binary_erode(edited_mask, 2)
                outer_ring = _binary_dilate(edited_mask, 10) & ~_binary_dilate(edited_mask, 3)
                grad_x = np.abs(rgb[:, 1:, :] - rgb[:, :-1, :]).mean(axis=2)
                grad_y = np.abs(rgb[1:, :, :] - rgb[:-1, :, :]).mean(axis=2)
                grad_mag = np.zeros((h, w), dtype=np.float32)
                grad_mag[:, :-1] += grad_x
                grad_mag[:-1, :] += grad_y
                seam_grad = float(grad_mag[seam_band].mean()) if seam_band.any() else 0.0
                ring_grad = float(grad_mag[outer_ring].mean()) if outer_ring.any() else 0.0
                seam_ratio = round(seam_grad / max(ring_grad, 2.5), 2)
                res.metrics["seam_gradient_ratio"] = seam_ratio
                if seam_ratio > 3.5 and seam_grad > 18.0:
                    res.add_finding(
                        code="inpaint_hard_seam",
                        severity="fatal",
                        dimension="domain_structure",
                        deduction=14.0,
                        message=f"Visible hard sticker seam along mask boundary (seam_gradient_ratio={seam_ratio:.2f}).",
                        remediation="Feather the inpaint mask by 4-8px and re-blend.",
                        fix_action={
                            "id": "fix_inpaint_seam",
                            "issue_code": "inpaint_hard_seam",
                            "severity": "fatal",
                            "label_zh": "对遮罩边缘施加 6px 柔化羽化",
                            "label_en": "Apply 6px feathering to mask boundary",
                            "auto_applicable": True,
                            "requires_rerender": True,
                            "op": "feather_mask",
                            "params": {"feather_px": 6},
                        },
                    )
                elif seam_ratio > 2.2 and seam_grad > 12.0:
                    res.add_finding(
                        code="inpaint_visible_seam",
                        severity="warning",
                        dimension="domain_structure",
                        deduction=6.0,
                        message=f"Mild boundary seam along mask edge (seam_gradient_ratio={seam_ratio:.2f}).",
                        remediation="Increase mask feathering slightly.",
                    )
        else:
            # Whole-image edit without explicit mask
            delta_pct = float(np.abs(rgb - ref_rgb).mean() / 255.0 * 100.0)
            mean_diff = float(np.linalg.norm(ref_rgb.mean(axis=(0, 1)) - rgb.mean(axis=(0, 1))))
            res.metrics["delta_pct"] = round(delta_pct, 2)
            res.metrics["color_mean_diff"] = round(mean_diff, 2)
            if delta_pct < 1.5:
                res.add_finding(
                    code="edit_no_effect",
                    severity="warning",
                    dimension="domain_structure",
                    deduction=8.0,
                    message=f"Edit produced negligible change vs source (delta_pct={delta_pct:.2f}%).",
                    remediation="Clarify edit instruction or increase edit strength.",
                )
            elif mean_diff > 85.0:
                res.add_finding(
                    code="edit_color_drift",
                    severity="warning",
                    dimension="fidelity_and_consistency",
                    deduction=8.0,
                    message=f"Noticeable global color shift vs source (RGB mean diff={mean_diff:.1f}).",
                    remediation="Enable MKL color match if original tones should stay locked.",
                    fix_action={
                        "id": "fix_edit_color_match",
                        "issue_code": "edit_color_drift",
                        "severity": "warning",
                        "label_zh": "开启色彩对齐保持源图影调",
                        "label_en": "Enable color match to preserve source tones",
                        "auto_applicable": True,
                        "requires_rerender": False,
                        "op": "toggle_color_match",
                        "params": {"enabled": True, "strength": 0.70},
                    },
                )

    if pipeline and "anima" in pipeline.lower():
        aligned = (w % 16 == 0) and (h % 16 == 0)
        res.metrics["anima_aligned_16"] = aligned
        if not aligned:
            res.add_finding(
                code="anima_resolution_unaligned",
                severity="fatal",
                dimension="technical_hygiene",
                deduction=15.0,
                message=f"Anima inpaint output dimensions {w}x{h} are not multiples of 16.",
                remediation="Align dimensions to 16px multiples.",
                fix_action={
                    "id": "fix_anima_inpaint_dims",
                    "issue_code": "anima_resolution_unaligned",
                    "severity": "fatal",
                    "label_zh": "将分辨率对齐为 16 的倍数",
                    "label_en": "Align dimensions to multiples of 16",
                    "auto_applicable": True,
                    "requires_rerender": True,
                    "op": "align_dims_16",
                    "params": {},
                },
            )


def _extract_ui_part_name(message: str) -> str | None:
    if ":" in message:
        prefix = message.split(":", 1)[0].strip()
        if prefix and " " not in prefix and len(prefix) <= 24:
            return prefix
    return None


def analyze_ui_kit(
    img: Image.Image,
    rgb: np.ndarray,
    alpha: np.ndarray,
    res: DomainResult,
    *,
    ui_report: dict[str, Any] | None = None,
) -> None:
    """Domain 6: Game UI kit / screen / icons analyzer integrating ui_kit.py reports."""
    report = ui_report or {}
    for k, v in report.items():
        if k not in ("issues", "warnings"):
            res.metrics[k] = v

    for msg in report.get("issues", []):
        msg_str = str(msg)
        part = _extract_ui_part_name(msg_str)
        fix = (
            {
                "id": f"fix_redo_ui_{part}",
                "issue_code": "ui_kit_blocking_issue",
                "severity": "fatal",
                "label_zh": f"定向重画不合格的 UI 部件：{part}",
                "label_en": f"Redo flagged UI part: {part}",
                "auto_applicable": True,
                "requires_rerender": True,
                "op": "redo_ui_part",
                "params": {"parts": [part]},
            }
            if part
            else None
        )
        res.add_finding(
            code="ui_kit_blocking_issue",
            severity="fatal",
            dimension="domain_structure",
            deduction=16.0,
            message=msg_str,
            remediation=f"Redo UI part '{part}' while keeping the rest of the kit." if part else "Inspect and redraw the flagged UI asset.",
            fix_action=fix,
        )

    for msg in report.get("warnings", []):
        msg_str = str(msg)
        part = _extract_ui_part_name(msg_str)
        fix = (
            {
                "id": f"fix_redo_ui_{part}",
                "issue_code": "ui_kit_part_warning",
                "severity": "warning",
                "label_zh": f"定向重画 UI 部件以恢复九宫格拉伸：{part}",
                "label_en": f"Redo UI part for nine-slice stretching: {part}",
                "auto_applicable": True,
                "requires_rerender": True,
                "op": "redo_ui_part",
                "params": {"parts": [part]},
            }
            if part
            else None
        )
        res.add_finding(
            code="ui_kit_part_warning",
            severity="warning",
            dimension="domain_structure",
            deduction=5.0,
            message=msg_str,
            remediation=f"Redo UI part '{part}' via redo_ui_part to restore clean nine-slice stretch." if part else "Inspect UI part margins.",
            fix_action=fix,
        )

    # Optional 4-state alpha consistency check when reported
    alpha_diff = int(report.get("state_alpha_diff_pixels") or 0)
    if alpha_diff > 0:
        res.add_finding(
            code="ui_state_alpha_mismatch",
            severity="fatal",
            dimension="fidelity_and_consistency",
            deduction=15.0,
            message=f"UI 4-state alpha masks differ by {alpha_diff} pixels.",
            remediation="Regenerate state variants from the same normal-state alpha mask.",
            fix_action={
                "id": "fix_ui_state_alpha",
                "issue_code": "ui_state_alpha_mismatch",
                "severity": "fatal",
                "label_zh": "重画异常四态 UI 部件",
                "label_en": "Redo UI part with mismatched state alpha",
                "auto_applicable": True,
                "requires_rerender": True,
                "op": "redo_ui_part",
                "params": {"parts": list(report.get("flagged_parts") or ["button"])},
            },
        )


def _measure_tile_seam_ratio(rgb: np.ndarray, strides: tuple[int, ...] = (512, 1024)) -> float:
    """Measure max gradient discontinuity ratio along regular 512/1024px tile boundaries."""
    h, w, _ = rgb.shape
    max_ratio = 0.0
    for stride in strides:
        # Vertical seams at x = k * stride - 1 (between col k*stride-1 and k*stride).
        # Use median across the full seam line so an isolated object edge crossing x=512
        # does not false-flag, whereas a true tile seam shifts most of the line.
        xs = [k * stride - 1 for k in range(1, w // stride) if 4 <= k * stride - 1 < w - 5]
        for x in xs:
            sg = float(np.median(np.abs(rgb[:, x + 1, :] - rgb[:, x, :]).mean(axis=1)))
            rg = 0.5 * (
                float(np.median(np.abs(rgb[:, x - 3, :] - rgb[:, x - 4, :]).mean(axis=1)))
                + float(np.median(np.abs(rgb[:, x + 4, :] - rgb[:, x + 3, :]).mean(axis=1)))
            )
            if sg > 8.0:
                max_ratio = max(max_ratio, sg / max(rg, 1.5))

        # Horizontal seams at y = k * stride - 1
        ys = [k * stride - 1 for k in range(1, h // stride) if 4 <= k * stride - 1 < h - 5]
        for y in ys:
            sg = float(np.median(np.abs(rgb[y + 1, :, :] - rgb[y, :, :]).mean(axis=1)))
            rg = 0.5 * (
                float(np.median(np.abs(rgb[y - 3, :, :] - rgb[y - 4, :, :]).mean(axis=1)))
                + float(np.median(np.abs(rgb[y + 4, :, :] - rgb[y + 3, :, :]).mean(axis=1)))
            )
            if sg > 8.0:
                max_ratio = max(max_ratio, sg / max(rg, 1.5))
    return round(max_ratio, 3)


def analyze_upscale(
    img: Image.Image,
    rgb: np.ndarray,
    alpha: np.ndarray,
    res: DomainResult,
    *,
    reference_path: Path | str | None = None,
    recipe: dict[str, Any] | None = None,
) -> None:
    """Domain 7: 4K/6K super-resolution analyzer."""
    h, w, _ = rgb.shape
    actual_mp = (w * h) / 1_000_000.0
    res.metrics["megapixels"] = round(actual_mp, 3)
    rec = recipe or {}

    # 1. Target MP / scale compliance
    target_mp = rec.get("target_mp")
    if target_mp is not None and actual_mp < float(target_mp) * 0.90:
        res.add_finding(
            code="upscale_resolution_shortfall",
            severity="fatal",
            dimension="technical_hygiene",
            deduction=12.0,
            message=f"Upscale output is {actual_mp:.2f} MP, below target {float(target_mp):.2f} MP.",
            remediation="Increase upscale factor or verify target_mp setting.",
        )

    # 2. High-frequency sharpness gain & Lab color fidelity vs reference
    if reference_path and Path(reference_path).exists():
        ref_orig = Image.open(reference_path).convert("RGB")
        rw, rh = ref_orig.size
        res.metrics["scale_factor"] = round(min(w / max(1, rw), h / max(1, rh)), 3)

        scale_by = rec.get("scale_by")
        if scale_by is not None and min(w / max(1, rw), h / max(1, rh)) < float(scale_by) * 0.95:
            res.add_finding(
                code="upscale_scale_shortfall",
                severity="fatal",
                dimension="technical_hygiene",
                deduction=12.0,
                message=f"Upscale factor {res.metrics['scale_factor']}x is below target {scale_by}x.",
                remediation="Verify upscale_by parameter.",
            )

        # Evaluate sharpness gain on capped 1024px comparison window for <300ms CPU budget
        eval_w, eval_h = min(w, 1024), min(h, 1024)
        cur_eval = (
            rgb
            if (w == eval_w and h == eval_h)
            else np.asarray(img.convert("RGB").resize((eval_w, eval_h), Image.Resampling.BILINEAR), dtype=np.float32)
        )
        ref_bic = np.asarray(
            ref_orig.resize((eval_w, eval_h), Image.Resampling.BICUBIC),
            dtype=np.float32,
        )
        lap_out = float(np.var(_laplacian(_luminance(cur_eval))))
        lap_ref = float(np.var(_laplacian(_luminance(ref_bic))))
        sharpness_gain = (lap_out + 1e-4) / (lap_ref + 1e-4)
        res.metrics["sharpness_gain"] = round(sharpness_gain, 3)

        if sharpness_gain < 0.95:
            res.add_finding(
                code="upscale_blur_regression",
                severity="fatal",
                dimension="tonal_and_visual",
                deduction=16.0,
                message=f"Upscaled image is softer than bicubic reference (sharpness_gain={sharpness_gain:.2f} < 0.95).",
                remediation="Lower USDU denoise or sharpen upscale pass.",
                fix_action={
                    "id": "fix_upscale_denoise",
                    "issue_code": "upscale_blur_regression",
                    "severity": "fatal",
                    "label_zh": "降低超分去噪幅度以保真锐度",
                    "label_en": "Lower USDU denoise to preserve sharpness",
                    "auto_applicable": True,
                    "requires_rerender": True,
                    "op": "lower_usdu_denoise",
                    "params": {"denoise": 0.25},
                },
            )
        elif sharpness_gain < 1.15:
            res.add_finding(
                code="upscale_weak_sharpness_gain",
                severity="warning",
                dimension="tonal_and_visual",
                deduction=6.0,
                message=f"Modest high-frequency sharpness gain (sharpness_gain={sharpness_gain:.2f}, target >= 1.15).",
                remediation="Tune USDU denoise (0.22-0.32) for stronger micro-detail.",
                fix_action={
                    "id": "fix_upscale_denoise_warn",
                    "issue_code": "upscale_weak_sharpness_gain",
                    "severity": "warning",
                    "label_zh": "微调超分去噪参数",
                    "label_en": "Tune USDU denoise",
                    "auto_applicable": True,
                    "requires_rerender": True,
                    "op": "lower_usdu_denoise",
                    "params": {"denoise": 0.25},
                },
            )

        # RGB & Lab color fidelity
        cw, ch = min(256, rw), min(256, rh)
        ref_sm = np.asarray(ref_orig.resize((cw, ch), Image.Resampling.BILINEAR), dtype=np.float32)
        cur_sm = np.asarray(img.convert("RGB").resize((cw, ch), Image.Resampling.BILINEAR), dtype=np.float32)
        mean_diff = float(np.linalg.norm(ref_sm.mean(axis=(0, 1)) - cur_sm.mean(axis=(0, 1))))
        lab_ref = _rgb_to_lab(ref_sm).mean(axis=(0, 1))
        lab_cur = _rgb_to_lab(cur_sm).mean(axis=(0, 1))
        lab_de = float(np.linalg.norm(lab_ref - lab_cur))
        res.metrics["color_mean_diff"] = round(mean_diff, 2)
        res.metrics["lab_delta_e"] = round(lab_de, 2)

        if lab_de > 12.0:
            res.add_finding(
                code="upscale_color_shift",
                severity="fatal",
                dimension="fidelity_and_consistency",
                deduction=14.0,
                message=f"Severe color shift during upscale (Lab deltaE={lab_de:.2f} > 12.0).",
                remediation="Apply MKL color match against the source image.",
                fix_action={
                    "id": "fix_upscale_mkl",
                    "issue_code": "upscale_color_shift",
                    "severity": "fatal",
                    "label_zh": "应用 MKL 色彩校准对齐源图",
                    "label_en": "Apply MKL color match to restore fidelity",
                    "auto_applicable": True,
                    "requires_rerender": False,
                    "op": "toggle_color_match",
                    "params": {"enabled": True, "strength": 0.75},
                },
            )
        elif lab_de > 6.5:
            res.add_finding(
                code="upscale_mild_color_shift",
                severity="warning",
                dimension="fidelity_and_consistency",
                deduction=6.0,
                message=f"Mild color shift during upscale (Lab deltaE={lab_de:.2f}, target <= 6.5).",
                remediation="Enable MKL color match.",
                fix_action={
                    "id": "fix_upscale_mkl_warn",
                    "issue_code": "upscale_mild_color_shift",
                    "severity": "warning",
                    "label_zh": "开启 MKL 色彩校准",
                    "label_en": "Enable MKL color match",
                    "auto_applicable": True,
                    "requires_rerender": False,
                    "op": "toggle_color_match",
                    "params": {"enabled": True, "strength": 0.70},
                },
            )

    # 3. Tile-seam discontinuity check along regular 512/1024px grid lines
    tile_seam_ratio = _measure_tile_seam_ratio(rgb, strides=(512, 1024))
    res.metrics["tile_seam_ratio"] = tile_seam_ratio
    if tile_seam_ratio > 2.5:
        res.add_finding(
            code="upscale_tile_seam",
            severity="fatal",
            dimension="domain_structure",
            deduction=16.0,
            message=f"Tile seam discontinuity detected along 512/1024px boundaries (ratio={tile_seam_ratio:.2f} > 2.5).",
            remediation="Lower USDU denoise and increase tile overlap (Tiled VAE 512/64).",
            fix_action={
                "id": "fix_upscale_tile_seam",
                "issue_code": "upscale_tile_seam",
                "severity": "fatal",
                "label_zh": "降低超分去噪并启用 512/64 重叠瓦片",
                "label_en": "Lower USDU denoise and enable 512/64 tiled overlap",
                "auto_applicable": True,
                "requires_rerender": True,
                "op": "lower_usdu_denoise",
                "params": {"denoise": 0.22},
            },
        )
    elif tile_seam_ratio > 1.8:
        res.add_finding(
            code="upscale_mild_tile_seam",
            severity="warning",
            dimension="domain_structure",
            deduction=7.0,
            message=f"Mild tile boundary discontinuity detected (ratio={tile_seam_ratio:.2f}, target <= 1.8).",
            remediation="Lower USDU denoise slightly.",
            fix_action={
                "id": "fix_upscale_tile_seam_warn",
                "issue_code": "upscale_mild_tile_seam",
                "severity": "warning",
                "label_zh": "微调超分去噪平滑瓦片接缝",
                "label_en": "Lower USDU denoise to soften tile seams",
                "auto_applicable": True,
                "requires_rerender": True,
                "op": "lower_usdu_denoise",
                "params": {"denoise": 0.25},
            },
        )
