"""Comprehensive V2.1 QA tests: 7 domains, pre-render linter, apply_qa_fix, two-tier severity, and gates."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from silent_cartographer.qa import evaluate_artifact
from silent_cartographer.qa_gate import (
    check_reverse_benchmark,
    check_static_catalog,
    compute_overall_release_score,
)
from silent_cartographer.qa_linter import (
    ALLOWED_FIX_OPS,
    apply_qa_fix,
    lint_recipe_before_render,
)


def _make_clean_concept(path: Path, size: tuple[int, int] = (512, 512)) -> Path:
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w]
    arr = np.zeros((h, w, 3), dtype=np.float32)
    arr[:, :, 0] = 45 + 65 * (yy / max(1, h - 1)) + 18 * np.sin(xx / 28.0)
    arr[:, :, 1] = 55 + 55 * (xx / max(1, w - 1))
    arr[:, :, 2] = 85 + 45 * (1.0 - yy / max(1, h - 1))
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    d = ImageDraw.Draw(img)
    cx, cy = w // 2, h // 2
    r = min(w, h) // 4
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(225, 195, 155), outline=(28, 22, 34), width=5)
    d.polygon([(cx, cy - r - 20), (cx + r, cy + r), (cx - r, cy + r)], outline=(240, 225, 190), width=4)
    # Crisp interior detail lines
    for k in range(-3, 4):
        d.line([(cx - r + 20, cy + k * 14), (cx + r - 20, cy + k * 14)], fill=(70, 50, 45), width=2)
    img.save(path)
    return path


def _make_clean_sheet(path: Path, *, missing_panel: int | None = None, dirty_bg: bool = False, drift_panel_color: bool = False, height_mismatch: bool = False) -> Path:
    w, h = 1200, 720
    bg = (110, 125, 145) if dirty_bg else (248, 248, 250)
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    pw = w // 4
    c_body = (72, 118, 184)
    c_head = (228, 186, 152)
    c_out = (34, 42, 60)
    for i in range(4):
        if missing_panel is not None and i == missing_panel:
            continue
        x0 = i * pw + 24
        x1 = (i + 1) * pw - 24
        cx = (x0 + x1) // 2
        body_col = (210, 40, 180) if (drift_panel_color and i == 3) else c_body
        head_col = (30, 210, 60) if (drift_panel_color and i == 3) else c_head
        if i == 0:
            d.ellipse([cx - 56, 140, cx + 56, 252], fill=head_col, outline=c_out, width=3)
            d.rounded_rectangle([cx - 88, 260, cx + 88, 620], radius=16, fill=body_col, outline=c_out, width=3)
        else:
            top = 120 if not (height_mismatch and i == 2) else 280
            bot = 630 if not (height_mismatch and i == 2) else 500
            hr = 36
            d.ellipse([cx - hr, top, cx + hr, top + 2 * hr], fill=head_col, outline=c_out, width=3)
            bw = 54 if i != 2 else 34
            d.rounded_rectangle([cx - bw, top + 2 * hr + 8, cx + bw, bot], radius=12, fill=body_col, outline=c_out, width=3)
    img.save(path)
    return path


def _make_true_pixel_grid_image(path: Path, grid: int = 8, cells: int = 64) -> Path:
    rng = np.random.default_rng(7)
    palette = np.array(
        [
            [24, 34, 48],
            [232, 194, 152],
            [62, 124, 214],
            [218, 72, 68],
            [240, 200, 64],
            [42, 46, 58],
            [140, 185, 92],
            [245, 245, 248],
        ],
        dtype=np.uint8,
    )
    small = np.zeros((cells, cells, 3), dtype=np.uint8)
    small[:, :] = palette[0]
    for y in range(8, cells - 8):
        for x in range(10, cells - 10):
            idx = int(((x // 4) + (y // 4)) % (len(palette) - 1)) + 1
            small[y, x] = palette[idx]
    # Add a few deterministic contrasting pixels
    for _ in range(40):
        y, x = int(rng.integers(10, cells - 10)), int(rng.integers(10, cells - 10))
        small[y, x] = palette[int(rng.integers(1, len(palette)))]
    big = np.repeat(np.repeat(small, grid, axis=0), grid, axis=1)
    Image.fromarray(big, mode="RGB").save(path)
    return path


class TestPreRenderLinterAndFixOps(unittest.TestCase):
    def test_clean_recipe_passes_100(self) -> None:
        res = lint_recipe_before_render(
            {
                "mode": "concept",
                "pipeline": "krea2",
                "prompt": "silver haired swordswoman standing on a snowy cliff, crisp cel shading",
                "cfg": 1.0,
                "width": 1024,
                "height": 1024,
                "loras": [{"filename": "style_a.safetensors", "family": "krea2", "strength": 0.8}],
            }
        )
        self.assertTrue(res["passed"])
        self.assertEqual(res["score"], 100.0)
        self.assertEqual(res["fatal_issues"], [])
        self.assertEqual(res["warnings"], [])

    def test_mutually_exclusive_edit_loras_fatal_and_fixable(self) -> None:
        recipe = {
            "mode": "edit",
            "pipeline": "krea2_edit_v2",
            "prompt": "change cloak color to emerald",
            "cfg": 1.0,
            "loras": [
                {"filename": "krea2_identity_edit_v2_r64.safetensors", "family": "krea2", "strength": 1.0},
                {"filename": "krea2_general_edit_v2_r64.safetensors", "family": "krea2", "strength": 1.0},
            ],
        }
        res = lint_recipe_before_render(recipe)
        self.assertFalse(res["passed"])
        self.assertLessEqual(res["score"], 79.9)
        self.assertEqual(res["grade"], "C")
        codes = {f["code"] for f in res["fatal_issues"]}
        self.assertIn("mutually_exclusive_edit_loras", codes)

        fix = res["fatal_issues"][0]["fix_action"]
        patched = apply_qa_fix(recipe, fix)
        self.assertEqual(len(patched["loras"]), 1)
        self.assertTrue(lint_recipe_before_render(patched)["passed"])

    def test_krea2_and_anima_cfg_and_dims_and_grounding_and_blocks(self) -> None:
        # Krea 2 Turbo high CFG
        r_krea = {"mode": "concept", "pipeline": "krea2", "prompt": "landscape", "cfg": 3.5}
        l_krea = lint_recipe_before_render(r_krea)
        self.assertIn("krea2_turbo_high_cfg", {w["code"] for w in l_krea["warnings"]})
        p_krea = apply_qa_fix(r_krea, l_krea["fix_actions"][0])
        self.assertEqual(p_krea["cfg"], 1.0)

        # Anima high CFG + non-16 dims
        r_anima = {"mode": "concept", "pipeline": "anima", "prompt": "1girl, silver hair", "cfg": 6.5, "width": 1000, "height": 1005}
        l_anima = lint_recipe_before_render(r_anima)
        wcodes = {w["code"] for w in l_anima["warnings"]}
        self.assertIn("anima_high_cfg", wcodes)
        self.assertIn("anima_resolution_unaligned", wcodes)
        p_anima = r_anima
        for fx in l_anima["fix_actions"]:
            p_anima = apply_qa_fix(p_anima, fx)
        self.assertLessEqual(p_anima["cfg"], 5.0)
        self.assertEqual(p_anima["width"] % 16, 0)
        self.assertEqual(p_anima["height"] % 16, 0)

        # Anima Turbo high CFG
        r_at = {"mode": "concept", "pipeline": "anima_turbo", "prompt": "1girl, cel", "cfg": 2.5, "width": 1024, "height": 1024}
        l_at = lint_recipe_before_render(r_at)
        self.assertIn("anima_turbo_high_cfg", {w["code"] for w in l_at["warnings"]})

        # Sheet grounding_px > 0
        r_sh = {"mode": "sheet", "pipeline": "krea2_quadview", "prompt": "turnaround", "grounding_px": 120}
        l_sh = lint_recipe_before_render(r_sh)
        self.assertIn("sheet_grounding_nonzero", {w["code"] for w in l_sh["warnings"]})
        p_sh = apply_qa_fix(r_sh, l_sh["fix_actions"][0])
        self.assertEqual(p_sh["grounding_px"], 0)

    def test_lora_weight_budget_excludes_distill_and_auto_balances(self) -> None:
        # Distill LoRA should NOT push family over 1.55
        r_ok = {
            "mode": "concept",
            "pipeline": "moss",
            "prompt": "castle",
            "loras": [
                {"filename": "moss_8step_dmd.safetensors", "family": "moss", "strength": 1.0},
                {"filename": "moss_oil.safetensors", "family": "moss", "strength": 0.9},
            ],
        }
        l_ok = lint_recipe_before_render(r_ok)
        self.assertEqual(l_ok["warnings"], [])

        # Overbake (> 1.65)
        r_over = {
            "mode": "concept",
            "pipeline": "krea2",
            "prompt": "knight",
            "cfg": 1.0,
            "loras": [
                {"filename": "style_1.safetensors", "family": "krea2", "strength": 0.95},
                {"filename": "style_2.safetensors", "family": "krea2", "strength": 0.85},
            ],
        }
        l_over = lint_recipe_before_render(r_over)
        self.assertIn("lora_weight_overbake", {w["code"] for w in l_over["warnings"]})
        p_over = apply_qa_fix(r_over, l_over["fix_actions"][0])
        total_after = sum(x["strength"] for x in p_over["loras"])
        self.assertLessEqual(total_after, 1.36)
        self.assertEqual(lint_recipe_before_render(p_over)["warnings"], [])

    def test_visual_block_conflicts_negative_traps_and_chinese_routing(self) -> None:
        # Pixel + film-grain / dreamy-bokeh
        r_blk = {
            "mode": "pixel",
            "pipeline": "krea2_pixel",
            "prompt": "pixel knight without hat and no text",
            "cfg": 1.0,
            "visual_blocks": ["film-grain", "dreamy-bokeh"],
        }
        l_blk = lint_recipe_before_render(r_blk)
        wcodes = {w["code"] for w in l_blk["warnings"]}
        self.assertIn("visual_block_conflict", wcodes)
        self.assertIn("distilled_negative_mention_trap", wcodes)
        p_blk = apply_qa_fix(r_blk, l_blk["fix_actions"][0])
        self.assertEqual(p_blk["visual_blocks"], [])

        # Monochrome + rainy-neon
        r_mono = {
            "mode": "concept",
            "pipeline": "krea2",
            "prompt": "city street",
            "cfg": 1.0,
            "visual_blocks": ["monochrome", "rainy-neon"],
        }
        l_mono = lint_recipe_before_render(r_mono)
        self.assertIn("visual_block_conflict", {w["code"] for w in l_mono["warnings"]})

        # Chinese-only routed to Krea 2
        r_zh = {"mode": "concept", "pipeline": "krea2", "prompt": "白发银甲女骑士立于雪崖之上", "cfg": 1.0}
        l_zh = lint_recipe_before_render(r_zh)
        self.assertIn("chinese_prompt_on_en_engine", {w["code"] for w in l_zh["warnings"]})
        p_zh = apply_qa_fix(r_zh, l_zh["fix_actions"][0])
        self.assertEqual(p_zh["pipeline"], "moss+krea2")

    def test_apply_qa_fix_all_12_ops_pure_and_idempotent(self) -> None:
        base = {
            "mode": "concept",
            "pipeline": "krea2",
            "prompt": "hero",
            "cfg": 3.0,
            "width": 1000,
            "height": 1004,
            "grounding_px": 64,
            "seed": 42,
            "denoise": 0.45,
            "max_colors": 64,
            "visual_blocks": ["monochrome", "rainy-neon"],
            "loras": [
                {"filename": "a.safetensors", "family": "krea2", "strength": 1.0},
                {"filename": "b.safetensors", "family": "krea2", "strength": 0.9},
            ],
        }
        ops = [
            {"op": "set_cfg", "params": {"cfg": 1.0}},
            {"op": "align_dims_16", "params": {}},
            {"op": "set_grounding_zero", "params": {}},
            {"op": "auto_balance_loras", "params": {"family": "krea2", "target_total": 1.35}},
            {"op": "remove_conflicting_blocks", "params": {"remove_blocks": ["rainy-neon"]}},
            {"op": "switch_pipeline", "params": {"pipeline": "moss+krea2"}},
            {"op": "vary_seed", "params": {"seed": 101}},
            {"op": "lower_lora_strength", "params": {"target_strength": 0.6}},
            {"op": "enable_dual_pass", "params": {"polish_denoise": 0.25}},
            {"op": "re_quantize_palette", "params": {"max_colors": 32}},
            {"op": "toggle_color_match", "params": {"enabled": True, "strength": 0.7}},
            {"op": "lower_usdu_denoise", "params": {"denoise": 0.25}},
        ]
        orig_snapshot = json.dumps(base, sort_keys=True)
        for action in ops:
            self.assertIn(action["op"], ALLOWED_FIX_OPS)
            once = apply_qa_fix(base, action)
            twice = apply_qa_fix(once, action)
            self.assertEqual(once, twice, f"Op {action['op']} is not idempotent")
            # Input never mutated
            self.assertEqual(json.dumps(base, sort_keys=True), orig_snapshot)

        with self.assertRaises(ValueError):
            apply_qa_fix(base, {"op": "shell_exec", "params": {"cmd": "rm -rf /"}})


class TestQaDomainsAndTwoTierSeverity(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_concept_style_clean_vs_blurry_clipped_watermark_anima(self) -> None:
        clean = _make_clean_concept(self.dir / "clean.png")
        qa_clean = evaluate_artifact(clean, mode="concept", pipeline="krea2")
        self.assertEqual(qa_clean["analyzer_domain"], "concept_style")
        self.assertTrue(qa_clean["passed"], qa_clean)
        self.assertIn(qa_clean["grade"], ("S", "A"))
        self.assertGreaterEqual(qa_clean["total_score"], 90.0)
        self.assertEqual(qa_clean["fatal_issues"], [])
        self.assertIn("value_focus_ratio", qa_clean["metrics"])
        self.assertIn("silhouette_contrast", qa_clean["metrics"])

        # Blurry image -> fatal cap <= 79.9 / Grade C
        blur_path = self.dir / "blurry.png"
        Image.open(clean).filter(ImageFilter.GaussianBlur(radius=14)).save(blur_path)
        qa_blur = evaluate_artifact(blur_path, mode="concept")
        self.assertFalse(qa_blur["passed"])
        self.assertEqual(qa_blur["grade"], "C")
        self.assertLessEqual(qa_blur["total_score"], 79.9)
        self.assertIn("severe_blur", {f["code"] for f in qa_blur["fatal_issues"]})

        # Highlight clipped image -> fatal cap
        clip_path = self.dir / "clipped.png"
        arr = np.full((256, 256, 3), 255, dtype=np.uint8)
        arr[180:, :, :] = 40
        Image.fromarray(arr, mode="RGB").save(clip_path)
        qa_clip = evaluate_artifact(clip_path, mode="concept")
        self.assertFalse(qa_clip["passed"])
        self.assertIn("severe_highlight_clipping", {f["code"] for f in qa_clip["fatal_issues"]})

        # Corner watermark signature anomaly -> fatal cap
        wm_path = self.dir / "watermark.png"
        base = Image.open(clean).convert("RGB")
        # Make bottom-right quiet, then stamp high-contrast fake signature strokes in bottom-right 12%
        d = ImageDraw.Draw(base)
        d.rectangle([400, 400, 512, 512], fill=(55, 65, 85))
        for k in range(458, 508, 4):
            d.line([(k, 468), (k + 2, 502)], fill=(250, 250, 250), width=1)
            d.line([(456, 470 + (k % 28)), (508, 470 + (k % 28))], fill=(20, 20, 20), width=1)
        base.save(wm_path)
        qa_wm = evaluate_artifact(wm_path, mode="concept")
        self.assertFalse(qa_wm["passed"])
        self.assertEqual(qa_wm["grade"], "C")
        self.assertLessEqual(qa_wm["total_score"], 79.9)
        self.assertIn("corner_watermark_anomaly", {f["code"] for f in qa_wm["fatal_issues"]})

        # Anima non-16px dimensions -> fatal
        unaligned = _make_clean_concept(self.dir / "anima_bad.png", size=(500, 500))
        qa_anima = evaluate_artifact(unaligned, mode="concept", pipeline="anima")
        self.assertFalse(qa_anima["passed"])
        self.assertIn("anima_resolution_unaligned", {f["code"] for f in qa_anima["fatal_issues"]})

    def test_pixel_art_good_vs_semi_alpha_mixel_edge_and_orphans(self) -> None:
        # True 8x8 locked pixel grid (512x512)
        good_grid = _make_true_pixel_grid_image(self.dir / "pix_good.png", grid=8, cells=64)
        qa_good = evaluate_artifact(good_grid, mode="pixel", max_colors=16)
        self.assertEqual(qa_good["analyzer_domain"], "pixel_art")
        self.assertTrue(qa_good["passed"], qa_good)
        self.assertGreaterEqual(qa_good["metrics"]["edge_ratio"], 2.0)
        self.assertLessEqual(qa_good["metrics"]["dirty_pct"], 12.0)

        # Non-grid mixel / smooth image -> fatal pixel_fake_grid
        mixel_path = self.dir / "pix_mixel.png"
        Image.open(good_grid).rotate(17, resample=Image.Resampling.BILINEAR).save(mixel_path)
        qa_mixel = evaluate_artifact(mixel_path, mode="pixel", max_colors=32)
        self.assertFalse(qa_mixel["passed"])
        self.assertEqual(qa_mixel["grade"], "C")
        self.assertLessEqual(qa_mixel["total_score"], 79.9)
        self.assertIn("pixel_fake_grid", {f["code"] for f in qa_mixel["fatal_issues"]})

        # Semi-transparent sprite -> fatal pixel_semi_alpha
        semi_path = self.dir / "pix_semi.png"
        sp = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(sp)
        d.rectangle([16, 16, 48, 48], fill=(200, 80, 90, 255))
        d.rectangle([14, 14, 50, 15], fill=(200, 80, 90, 120))
        sp.save(semi_path)
        qa_semi = evaluate_artifact(semi_path, mode="pixel", max_colors=16)
        self.assertFalse(qa_semi["passed"])
        self.assertGreater(qa_semi["metrics"]["semi_transparent_pixels"], 0)
        self.assertIn("pixel_semi_alpha", {f["code"] for f in qa_semi["fatal_issues"]})

        # Touches edge + orphan 1px specks -> warnings
        noisy_path = self.dir / "pix_noisy.png"
        arr = np.zeros((64, 64, 4), dtype=np.uint8)
        arr[0:50, 0:40] = [200, 90, 70, 255]  # clips top & left edges
        arr[10:30, 10:30] = [60, 140, 220, 255]
        for k in range(44, 62, 2):
            arr[k, k] = [240, 220, 80, 255]  # isolated 1px specks
            arr[k, 58] = [240, 220, 80, 255]
        Image.fromarray(arr, mode="RGBA").save(noisy_path)
        qa_noisy = evaluate_artifact(noisy_path, mode="pixel", max_colors=16)
        wcodes = {w["code"] for w in qa_noisy["warnings"]}
        self.assertTrue(qa_noisy["metrics"]["touches_edge"])
        self.assertGreater(qa_noisy["metrics"]["orphan_1px_count"], 5)
        self.assertIn("pixel_touches_edge", wcodes)

    def test_character_sheet_good_vs_missing_panel_dirty_bg_and_palette_drift(self) -> None:
        good_sh = _make_clean_sheet(self.dir / "sheet_good.png")
        qa_good = evaluate_artifact(good_sh, mode="sheet")
        self.assertEqual(qa_good["analyzer_domain"], "character_sheet")
        self.assertTrue(qa_good["passed"], qa_good)
        self.assertEqual(qa_good["metrics"]["panels_present"], 4)
        self.assertGreaterEqual(qa_good["total_score"], 90.0)

        missing_sh = _make_clean_sheet(self.dir / "sheet_missing.png", missing_panel=3)
        qa_miss = evaluate_artifact(missing_sh, mode="sheet")
        self.assertFalse(qa_miss["passed"])
        self.assertEqual(qa_miss["metrics"]["panels_present"], 3)
        self.assertIn("sheet_missing_panel", {f["code"] for f in qa_miss["fatal_issues"]})

        dirty_sh = _make_clean_sheet(self.dir / "sheet_dirty.png", dirty_bg=True)
        qa_dirty = evaluate_artifact(dirty_sh, mode="sheet")
        self.assertFalse(qa_dirty["passed"])
        self.assertIn("sheet_background_leak", {f["code"] for f in qa_dirty["fatal_issues"]})

        drift_sh = _make_clean_sheet(self.dir / "sheet_drift.png", drift_panel_color=True)
        qa_drift = evaluate_artifact(drift_sh, mode="sheet")
        self.assertLess(qa_drift["metrics"]["panel_color_similarity"], 0.85)

    def test_edit_inpaint_good_vs_outside_drift_and_noop(self) -> None:
        src = _make_clean_concept(self.dir / "edit_src.png", size=(256, 256))
        mask = self.dir / "edit_mask.png"
        m = Image.new("L", (256, 256), 0)
        ImageDraw.Draw(m).rectangle([96, 96, 160, 160], fill=255)
        m.save(mask)

        # Good inpaint: unmasked exact, inside softly changed
        src_arr = np.asarray(Image.open(src).convert("RGB"), dtype=np.float32)
        m_blur = np.asarray(m.filter(ImageFilter.GaussianBlur(radius=4)), dtype=np.float32) / 255.0
        good_arr = src_arr.copy()
        good_arr[:, :, 0] = np.clip(src_arr[:, :, 0] + m_blur * 40.0, 0, 255)
        good_arr[:, :, 2] = np.clip(src_arr[:, :, 2] - m_blur * 30.0, 0, 255)
        good_out = self.dir / "edit_good.png"
        Image.fromarray(good_arr.astype(np.uint8), mode="RGB").save(good_out)
        qa_good = evaluate_artifact(good_out, mode="inpaint", reference_path=src, mask_path=mask)
        self.assertEqual(qa_good["analyzer_domain"], "edit_inpaint")
        self.assertTrue(qa_good["passed"], qa_good)
        self.assertLessEqual(qa_good["metrics"]["outside_mae"], 8.0)

        # Bad inpaint: whole image shifted -> outside_mae > 18 -> fatal
        drift_arr = np.clip(src_arr + 45.0, 0, 255).astype(np.uint8)
        drift_out = self.dir / "edit_drift.png"
        Image.fromarray(drift_arr, mode="RGB").save(drift_out)
        qa_drift = evaluate_artifact(drift_out, mode="inpaint", reference_path=src, mask_path=mask)
        self.assertFalse(qa_drift["passed"])
        self.assertGreater(qa_drift["metrics"]["outside_mae"], 18.0)
        self.assertIn("inpaint_outside_drift", {f["code"] for f in qa_drift["fatal_issues"]})

        # No-op inpaint -> warning inpaint_no_effect
        qa_noop = evaluate_artifact(src, mode="inpaint", reference_path=src, mask_path=mask)
        self.assertIn("inpaint_no_effect", {w["code"] for w in qa_noop["warnings"]})

    def test_ui_kit_remediations(self) -> None:
        img = _make_clean_concept(self.dir / "ui_overview.png", size=(256, 256))
        qa_warn = evaluate_artifact(img, mode="ui", ui_report={"issues": [], "warnings": ["tab: fixed"]})
        self.assertEqual(qa_warn["analyzer_domain"], "ui_kit")
        self.assertTrue(qa_warn["passed"])
        self.assertEqual(qa_warn["issues"], ["tab: fixed"])
        self.assertTrue(any(fx["op"] == "redo_ui_part" and fx["params"]["parts"] == ["tab"] for fx in qa_warn["fix_actions"]))

        qa_fail = evaluate_artifact(img, mode="ui", ui_report={"issues": ["panel: the face is hollow"], "warnings": []})
        self.assertFalse(qa_fail["passed"])
        self.assertEqual(qa_fail["grade"], "C")
        self.assertLessEqual(qa_fail["total_score"], 79.9)
        self.assertTrue(any(fx["op"] == "redo_ui_part" and fx["params"]["parts"] == ["panel"] for fx in qa_fail["fix_actions"]))

    def test_upscale_good_vs_blur_and_tile_seam(self) -> None:
        low = _make_clean_concept(self.dir / "low.png", size=(256, 256))
        # Good 4x upscale: crisp high-frequency micro-texture matching source colors
        hi_path = self.dir / "hi_good.png"
        hi_base = np.asarray(Image.open(low).resize((1024, 1024), Image.Resampling.BICUBIC), dtype=np.float32)
        rng = np.random.default_rng(12)
        detail = rng.normal(0.0, 5.5, size=(1024, 1024, 1))
        hi_arr = np.clip(hi_base + detail, 0, 255).astype(np.uint8)
        Image.fromarray(hi_arr, mode="RGB").save(hi_path)
        qa_good = evaluate_artifact(hi_path, mode="upscale", reference_path=low)
        self.assertEqual(qa_good["analyzer_domain"], "upscale")
        self.assertTrue(qa_good["passed"], qa_good)
        self.assertGreater(qa_good["metrics"]["sharpness_gain"], 1.15)

        # Tile seam at x=512 -> fatal upscale_tile_seam
        seam_arr = hi_arr.copy()
        seam_arr[:, 512:, :] = np.clip(seam_arr[:, 512:, :].astype(np.int32) + 42, 0, 255).astype(np.uint8)
        seam_path = self.dir / "hi_seam.png"
        Image.fromarray(seam_arr, mode="RGB").save(seam_path)
        qa_seam = evaluate_artifact(seam_path, mode="upscale", reference_path=low)
        self.assertFalse(qa_seam["passed"])
        self.assertIn("upscale_tile_seam", {f["code"] for f in qa_seam["fatal_issues"]})


class TestReleaseGates(unittest.TestCase):
    def test_static_catalog_audit_runs_and_reports_structure(self) -> None:
        report = check_static_catalog()
        for key in ("passed", "score", "errors", "warnings", "stats"):
            self.assertIn(key, report)
        self.assertEqual(report["stats"]["style_count"], 397)
        self.assertTrue(report["stats"]["registry_present"])

    def test_reverse_benchmark_12_images_passes_90_gate(self) -> None:
        report = check_reverse_benchmark()
        self.assertEqual(report["count"], 12)
        self.assertGreaterEqual(report["average_score"], 90.0, report)
        self.assertTrue(report["passed"], report)

    def test_compute_overall_release_score_formula_and_vetoes(self) -> None:
        ok = compute_overall_release_score(100.0, 94.0, 96.0)
        self.assertTrue(ok["passed"])
        self.assertEqual(ok["overall_score"], round(0.15 * 100.0 + 0.35 * 94.0 + 0.50 * 96.0, 2))
        self.assertEqual(ok["grade"], "S")

        vetoed_t1 = compute_overall_release_score(95.0, 98.0, 98.0)
        self.assertFalse(vetoed_t1["passed"])
        self.assertTrue(any("Tier 1" in r for r in vetoed_t1["veto_reasons"]))

        vetoed_fatal = compute_overall_release_score(
            {"score": 100.0, "passed": True},
            {"score": 95.0, "passed": True},
            {"score": 95.0, "passed": True, "fatal_issues": ["watermark"]},
        )
        self.assertFalse(vetoed_fatal["passed"])


if __name__ == "__main__":
    unittest.main()
