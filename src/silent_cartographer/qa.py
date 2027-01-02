"""Objective 100-point QA evaluator (Shared Core + 7 pluggable domain analyzers + Two-Tier Severity)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from .qa_domains import (
    DomainResult,
    _luminance,
    analyze_character_sheet,
    analyze_concept_style,
    analyze_edit_inpaint,
    analyze_pixel_art,
    analyze_ui_kit,
    analyze_upscale,
    measure_pixel_grid_metrics,
)
from .qa_linter import ALLOWED_FIX_OPS, apply_qa_fix, lint_recipe, lint_recipe_before_render

__all__ = [
    "ALLOWED_FIX_OPS",
    "apply_qa_fix",
    "evaluate_artifact",
    "lint_recipe",
    "lint_recipe_before_render",
    "measure_pixel_grid_metrics",
    "resolve_analyzer_domain",
]


def resolve_analyzer_domain(mode: str, pipeline: str | None = None) -> str:
    """Map mode (and optional pipeline) to one of the 6 image QA analyzer domains."""
    m = (mode or "concept").strip().lower()
    if m == "pixel":
        return "pixel_art"
    if m == "sheet":
        return "character_sheet"
    if m in ("edit", "inpaint"):
        return "edit_inpaint"
    if m == "ui":
        return "ui_kit"
    if m == "upscale":
        return "upscale"
    return "concept_style"


def _grade_for(score: float, has_fatal: bool) -> str:
    if has_fatal or score < 80.0:
        return "C"
    if score >= 95.0:
        return "S"
    if score >= 90.0:
        return "A"
    return "B"


def evaluate_artifact(
    image_path: Path | str,
    *,
    mode: str = "concept",
    expected_width: int | None = None,
    expected_height: int | None = None,
    reference_path: Path | str | None = None,
    mask_path: Path | str | None = None,
    max_colors: int = 32,
    ui_report: dict[str, Any] | None = None,
    pipeline: str | None = None,
    recipe: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run Shared Core + domain-specific QA analysis and return unified V2.1 scorecard."""
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Artifact not found: {path}")

    eff_pipeline = pipeline or (str(recipe["pipeline"]) if recipe and recipe.get("pipeline") else None)
    domain = resolve_analyzer_domain(mode, eff_pipeline)

    img = Image.open(path)
    w, h = img.size
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba, dtype=np.uint8)
    rgb = arr[:, :, :3].astype(np.float32)
    alpha = arr[:, :, 3]

    res = DomainResult()

    # --- Shared Core 1: Resolution & container hygiene ---
    if w < 16 or h < 16 or (domain != "pixel_art" and (w < 32 or h < 32)):
        res.add_finding(
            code="image_too_small",
            severity="fatal",
            dimension="technical_hygiene",
            deduction=15.0,
            message=f"Image dimensions too small ({w}x{h}).",
            remediation="Render at valid target dimensions.",
        )
    elif expected_width and expected_height:
        if w != expected_width or h != expected_height:
            res.add_finding(
                code="resolution_mismatch",
                severity="warning",
                dimension="technical_hygiene",
                deduction=10.0,
                message=f"Resolution mismatch: got {w}x{h}, expected {expected_width}x{expected_height}",
                remediation=f"Check target dimensions ({expected_width}x{expected_height}).",
            )
    elif domain != "pixel_art" and (w < 64 or h < 64):
        res.add_finding(
            code="small_image",
            severity="warning",
            dimension="technical_hygiene",
            deduction=10.0,
            message=f"Image unusually small ({w}x{h})",
        )

    # --- Shared Core 2: Global dynamic range & clipping guard ---
    has_alpha = bool((alpha < 255).any())
    if has_alpha and (alpha == 255).any():
        eval_rgb = rgb[alpha == 255]
        rgb_std = float(eval_rgb.std()) if eval_rgb.size else 0.0
    else:
        rgb_std = float(rgb.std())
    res.metrics["rgb_std"] = round(rgb_std, 2)

    if domain != "ui_kit":
        if rgb_std < 8.0 and (not has_alpha or (alpha == 255).any()):
            res.add_finding(
                code="blank_or_flat_image",
                severity="fatal",
                dimension="tonal_and_visual",
                deduction=20.0,
                message=f"Very low contrast / near-flat image (std={rgb_std:.1f})",
                remediation="Reroll seed or check prompt/CFG for collapsed generation.",
                fix_action={
                    "id": "fix_flat_reroll",
                    "issue_code": "blank_or_flat_image",
                    "severity": "fatal",
                    "label_zh": "更换种子重新生成",
                    "label_en": "Reroll seed for flat/blank image",
                    "auto_applicable": True,
                    "requires_rerender": True,
                    "op": "vary_seed",
                    "params": {"seed_delta": 1},
                },
            )
        elif rgb_std < 18.0 and domain not in ("pixel_art", "character_sheet"):
            res.add_finding(
                code="low_tonal_contrast",
                severity="warning",
                dimension="tonal_and_visual",
                deduction=7.0,
                message=f"Low tonal contrast / grey mud (std={rgb_std:.1f})",
                remediation="Increase lighting contrast or dynamic range.",
            )

    # Highlight/shadow hard clipping (skip white-background sheets, transparent sprites, and UI kits)
    if domain in ("concept_style", "edit_inpaint", "upscale"):
        gray = _luminance(rgb)
        hi_clip = float((gray >= 253.0).mean() * 100.0)
        lo_clip = float((gray <= 2.0).mean() * 100.0)
        res.metrics["highlight_clip_pct"] = round(hi_clip, 2)
        res.metrics["shadow_clip_pct"] = round(lo_clip, 2)
        if rgb_std >= 8.0:
            if hi_clip > 35.0:
                res.add_finding(
                    code="severe_highlight_clipping",
                    severity="fatal",
                    dimension="tonal_and_visual",
                    deduction=12.0,
                    message=f"Severe highlight blowout ({hi_clip:.1f}% pixels >= 253).",
                    remediation="Lower CFG or reduce LoRA strength to avoid blown highlights.",
                    fix_action={
                        "id": "fix_clip_lower_lora",
                        "issue_code": "severe_highlight_clipping",
                        "severity": "fatal",
                        "label_zh": "降低 LoRA 强度缓解过曝",
                        "label_en": "Lower LoRA strength to reduce blowout",
                        "auto_applicable": True,
                        "requires_rerender": True,
                        "op": "lower_lora_strength",
                        "params": {"target_strength": 0.70},
                    },
                )
            elif hi_clip > 18.0:
                res.add_finding(
                    code="highlight_clipping",
                    severity="warning",
                    dimension="tonal_and_visual",
                    deduction=6.0,
                    message=f"Highlight clipping ({hi_clip:.1f}% pixels >= 253).",
                    remediation="Soften lighting intensity or lower CFG.",
                )

            if lo_clip > 35.0:
                res.add_finding(
                    code="severe_shadow_clipping",
                    severity="fatal",
                    dimension="tonal_and_visual",
                    deduction=12.0,
                    message=f"Severe crushed shadows ({lo_clip:.1f}% pixels <= 2).",
                    remediation="Add fill light or adjust dark exposure.",
                )
            elif lo_clip > 22.0:
                res.add_finding(
                    code="shadow_clipping",
                    severity="warning",
                    dimension="tonal_and_visual",
                    deduction=6.0,
                    message=f"Shadow clipping ({lo_clip:.1f}% pixels <= 2).",
                    remediation="Lift shadows slightly for better dark detail.",
                )

    # --- Dispatch to Domain Analyzer ---
    if domain == "pixel_art":
        expected_grid = int(recipe["pixel_grid"]) if recipe and recipe.get("pixel_grid") else None
        analyze_pixel_art(img, rgb, alpha, res, max_colors=max_colors, expected_grid=expected_grid)
    elif domain == "character_sheet":
        analyze_character_sheet(img, rgb, alpha, res)
    elif domain == "edit_inpaint":
        analyze_edit_inpaint(
            img,
            rgb,
            alpha,
            res,
            reference_path=reference_path,
            mask_path=mask_path,
            pipeline=eff_pipeline,
        )
    elif domain == "ui_kit":
        analyze_ui_kit(img, rgb, alpha, res, ui_report=ui_report)
    elif domain == "upscale":
        analyze_upscale(img, rgb, alpha, res, reference_path=reference_path, recipe=recipe)
    else:
        analyze_concept_style(
            img,
            rgb,
            alpha,
            res,
            mode=mode,
            pipeline=eff_pipeline,
            reference_path=reference_path,
        )

    # --- Two-Tier Severity Aggregation & Unified V2.1 Contract ---
    breakdown = {k: round(max(0.0, min(25.0, float(v))), 1) for k, v in res.breakdown.items()}
    raw_total = round(sum(breakdown.values()), 1)
    has_fatal = len(res.fatal_issues) > 0

    if has_fatal:
        total_score = min(raw_total, 79.9)
        grade = "C"
        passed = False
        release_gate_passed = False
    else:
        total_score = raw_total
        grade = _grade_for(total_score, False)
        passed = total_score >= 85.0
        release_gate_passed = total_score >= 90.0

    # Preserve legacy `scores` and flat `issues` keys for 100% V1 backward compatibility
    scores = {
        "resolution": breakdown["technical_hygiene"],
        "tonal_dynamics": breakdown["tonal_and_visual"],
        "structure": breakdown["domain_structure"],
        "fidelity": breakdown["fidelity_and_consistency"],
    }
    issues = [entry["message"] for entry in res.fatal_issues] + [entry["message"] for entry in res.warnings]

    return {
        "schema_version": 2,
        "analyzer_domain": domain,
        "path": str(path),
        "mode": mode,
        "pipeline": eff_pipeline,
        "width": w,
        "height": h,
        "total_score": total_score,
        "grade": grade,
        "passed": passed,
        "release_gate_passed": release_gate_passed,
        "breakdown": breakdown,
        "scores": scores,
        "metrics": res.metrics,
        "diagnostics": res.diagnostics,
        "fatal_issues": res.fatal_issues,
        "warnings": res.warnings,
        "issues": issues,
        "remediations": res.remediations,
        "fix_actions": res.fix_actions,
    }
