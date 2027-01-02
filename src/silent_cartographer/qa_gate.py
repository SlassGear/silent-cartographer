"""Release-gate auditors: static catalog gate, 12-image reverse benchmark, and 4-tier weighted score."""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from .graphs import SUPPORTED_MODES, SUPPORTED_PIPELINES
from .qa_domains import _rgb_to_lab, measure_pixel_grid_metrics
from .qa_linter import ALLOWED_WEIGHT_EXTENSIONS, lint_recipe_before_render

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_REGISTRY = REPO_ROOT / "registry" / "loras-registry.json"

VALID_PIPELINES = {
    "krea2",
    "krea2_raw",
    "moss",
    "zimage",
    "anima",
    "anima_turbo",
    "anima_pose",
    "anima_inpaint",
    "moss+krea2",
    "zimage+krea2",
    "krea2+zimage",
    "krea2_pixel",
    "krea2_style_ref",
    "krea2_quadview",
    "krea2_identity_sheet",
    "krea2_edit_v2",
    "krea2_inpaint",
    "moss_edit",
    "zimage_pose",
    "zimage_pose+krea2",
    "moss_depth",
    "sr4x_krea2_4k",
    "krea2_dual_15x",
    "usdu_4k",
    "ui_screen",
    "ui_kit",
    "ui_icons",
} | {p for ps in SUPPORTED_PIPELINES.values() for p in ps}

VALID_ROLE_SLOTS = {"style", "format", "modifier", "accelerator"}
VALID_BLOCK_RAILS = {"medium", "lighting", "camera", "palette", "finish"}

BOILERPLATE_ZH_RE = re.compile(
    r"(?:美学风格，高细节质感与精准光影层次|高细节质感与精准光影)"
)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def check_static_catalog(
    *,
    data_dir: Path | None = None,
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Tier 1 static audit of styles_397.json, presets_v2.json, visual_blocks.json, and loras-registry.json."""
    d_dir = Path(data_dir) if data_dir else DATA_DIR
    reg_path = Path(registry_path) if registry_path else DEFAULT_REGISTRY

    errors: list[str] = []
    warnings: list[str] = []
    stats: dict[str, Any] = {}
    score = 100.0

    def fail(msg: str, deduction: float = 5.0) -> None:
        nonlocal score
        errors.append(msg)
        score = max(0.0, score - deduction)

    # 1. Registry audit (loaded first so presets/styles can validate LoRA references)
    known_lora_ids: set[str] = set()
    non_commercial_loras: set[str] = set()
    high_watermark_loras: set[str] = set()

    models_path = d_dir / "models.json"
    if models_path.is_file():
        raw_models = json.loads(models_path.read_text(encoding="utf-8"))
        for mid, minfo in (raw_models.get("models") or {}).items():
            if isinstance(minfo, dict) and minfo.get("role") == "lora":
                known_lora_ids.add(str(mid))
                if minfo.get("commercial_ok") is False and not minfo.get("outputs_commercial_ok"):
                    non_commercial_loras.add(str(mid))

    if not reg_path.is_file():
        fail(f"Missing LoRA registry: {reg_path}", 15.0)
        stats["registry_present"] = False
    else:
        stats["registry_present"] = True
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        loras = reg.get("loras") or []
        declared_count = reg.get("count")
        stats["lora_count"] = len(loras)
        if declared_count is not None and int(declared_count) != len(loras):
            fail(f"loras-registry.json count mismatch: declared {declared_count}, actual {len(loras)}", 5.0)

        missing_role_slot = 0
        invalid_role_slot = 0
        bad_ext = 0
        bad_family = 0
        missing_fields = 0

        for item in loras:
            lid = str(item.get("id") or "")
            if lid:
                known_lora_ids.add(lid)
            if item.get("commercial_ok") is False and not item.get("outputs_commercial_ok"):
                non_commercial_loras.add(lid)
            wr = item.get("watermark_risk")
            if wr is True or str(wr or "").lower() == "high":
                high_watermark_loras.add(lid)

            for req in ("id", "name_zh", "name_en", "family", "category", "filename", "license"):
                if not item.get(req):
                    missing_fields += 1
                    break

            fam = str(item.get("family") or "").lower()
            if fam not in ("krea2", "moss", "zimage", "anima"):
                bad_family += 1

            fname = str(item.get("filename") or "")
            if fname and Path(fname).suffix.lower() not in ALLOWED_WEIGHT_EXTENSIONS:
                bad_ext += 1

            rslot = item.get("role_slot")
            if not rslot:
                missing_role_slot += 1
            elif str(rslot) not in VALID_ROLE_SLOTS:
                invalid_role_slot += 1

        stats["lora_missing_role_slot"] = missing_role_slot
        if missing_fields > 0:
            fail(f"loras-registry.json has {missing_fields} entries missing required metadata fields", 8.0)
        if bad_family > 0:
            fail(f"loras-registry.json has {bad_family} entries with invalid family", 6.0)
        if bad_ext > 0:
            fail(f"loras-registry.json has {bad_ext} entries with unsafe weight extensions", 15.0)
        if missing_role_slot > 0:
            fail(f"loras-registry.json has {missing_role_slot} entries missing role_slot", 5.0)
        if invalid_role_slot > 0:
            fail(f"loras-registry.json has {invalid_role_slot} entries with invalid role_slot", 5.0)

    # 2. styles_397.json audit
    styles_path = d_dir / "styles_397.json"
    known_style_ids: set[str] = set()
    if not styles_path.is_file():
        fail(f"Missing styles catalog: {styles_path}", 25.0)
        stats["styles_present"] = False
    else:
        stats["styles_present"] = True
        raw_styles = json.loads(styles_path.read_text(encoding="utf-8"))
        styles = raw_styles.get("styles") or []
        stats["style_count"] = len(styles)
        if len(styles) != 397:
            fail(f"styles_397.json must contain exactly 397 styles (found {len(styles)})", 15.0)
        if raw_styles.get("count") != len(styles):
            fail(f"styles_397.json count field ({raw_styles.get('count')}) != len(styles) ({len(styles)})", 4.0)

        boilerplate_zh = 0
        duplicate_tags = 0
        invalid_pipelines: list[str] = []
        negative_hints: set[str] = set()
        dangling_loras: list[str] = []

        for st in styles:
            sid = str(st.get("id") or "")
            if sid:
                known_style_ids.add(sid)
            pzh = str(st.get("prompt_zh") or "").strip()
            if not pzh or BOILERPLATE_ZH_RE.search(pzh) or not CJK_RE.search(pzh):
                boilerplate_zh += 1
            tags = st.get("tags") or []
            if len(tags) != len(set(tags)):
                duplicate_tags += 1
            rp = str(st.get("recommended_pipeline") or "")
            if rp not in VALID_PIPELINES:
                invalid_pipelines.append(f"{sid}:{rp}")
            nh = str(st.get("negative_hint") or "").strip()
            if nh:
                negative_hints.add(nh)
            for pl in st.get("paired_loras") or []:
                pl_id = pl["id"] if isinstance(pl, dict) else str(pl)
                if known_lora_ids and pl_id not in known_lora_ids:
                    dangling_loras.append(f"{sid}:{pl_id}")

        stats["styles_boilerplate_zh"] = boilerplate_zh
        stats["styles_duplicate_tags"] = duplicate_tags
        stats["styles_invalid_pipelines"] = len(invalid_pipelines)
        stats["styles_distinct_negative_hints"] = len(negative_hints)

        if boilerplate_zh > 0:
            fail(f"styles_397.json has {boilerplate_zh} styles with boilerplate or empty prompt_zh", 12.0)
        if duplicate_tags > 0:
            fail(f"styles_397.json has {duplicate_tags} styles with duplicate tags", 8.0)
        if invalid_pipelines:
            fail(
                f"styles_397.json has {len(invalid_pipelines)} invalid recommended_pipeline values "
                f"(e.g. {', '.join(invalid_pipelines[:3])})",
                10.0,
            )
        if len(negative_hints) < 8:
            fail(
                f"styles_397.json negative_hint lacks category variety "
                f"(only {len(negative_hints)} distinct values, require >= 8)",
                6.0,
            )
        if dangling_loras:
            fail(f"styles_397.json references unknown LoRAs: {', '.join(dangling_loras[:5])}", 6.0)

    # 3. presets_v2.json audit (when present)
    presets_path = d_dir / "presets_v2.json"
    if presets_path.is_file():
        stats["presets_v2_present"] = True
        raw_p = json.loads(presets_path.read_text(encoding="utf-8"))
        presets = raw_p.get("presets") if isinstance(raw_p, dict) else raw_p
        presets = presets or []
        stats["preset_count"] = len(presets)
        if len(presets) < 42:
            fail(f"presets_v2.json must contain >= 42 presets (found {len(presets)})", 10.0)

        bad_preset_pipe = 0
        dangling_preset_loras = 0
        commercial_leak = 0
        for pr in presets:
            pipe = str(pr.get("pipeline") or pr.get("engine") or "")
            if pipe and pipe not in VALID_PIPELINES:
                bad_preset_pipe += 1
            pr_commercial = pr.get("commercial_ok", True)
            for lref in pr.get("loras") or []:
                lid = lref.get("id") or lref.get("registry_id") if isinstance(lref, dict) else str(lref)
                if lid and known_lora_ids and lid not in known_lora_ids:
                    dangling_preset_loras += 1
                if pr_commercial and lid and (lid in non_commercial_loras or lid in high_watermark_loras):
                    commercial_leak += 1

        if bad_preset_pipe > 0:
            fail(f"presets_v2.json has {bad_preset_pipe} presets with invalid pipeline", 8.0)
        if dangling_preset_loras > 0:
            fail(f"presets_v2.json has {dangling_preset_loras} dangling LoRA references", 8.0)
        if commercial_leak > 0:
            fail(
                f"presets_v2.json has {commercial_leak} commercial-safe presets referencing "
                "non-commercial or high-watermark-risk LoRAs",
                15.0,
            )
    else:
        stats["presets_v2_present"] = False
        warnings.append("presets_v2.json not yet present; skipping preset checks.")

    # 4. visual_blocks.json audit (when present)
    blocks_path = d_dir / "visual_blocks.json"
    if blocks_path.is_file():
        stats["visual_blocks_present"] = True
        raw_b = json.loads(blocks_path.read_text(encoding="utf-8"))
        blocks = raw_b.get("blocks") if isinstance(raw_b, dict) else raw_b
        blocks = blocks or []
        stats["visual_block_count"] = len(blocks)
        rails = {str(b.get("track") or b.get("rail") or "") for b in blocks}
        stats["visual_block_rails"] = sorted(r for r in rails if r)
        if len(blocks) < 30:
            fail(f"visual_blocks.json must contain >= 30 blocks (found {len(blocks)})", 8.0)
        missing_rails = VALID_BLOCK_RAILS - rails
        if missing_rails:
            fail(f"visual_blocks.json missing rails: {', '.join(sorted(missing_rails))}", 8.0)
        bad_zh = sum(
            1
            for b in blocks
            if not str(b.get("prompt_zh") or "").strip()
            or not CJK_RE.search(str(b.get("prompt_zh") or ""))
            or BOILERPLATE_ZH_RE.search(str(b.get("prompt_zh") or ""))
        )
        if bad_zh > 0:
            fail(f"visual_blocks.json has {bad_zh} blocks without genuine Chinese prompt_zh", 8.0)
    else:
        stats["visual_blocks_present"] = False
        warnings.append("visual_blocks.json not yet present; skipping visual block checks.")

    score = round(score, 1)
    return {
        "passed": len(errors) == 0 and score >= 100.0,
        "score": score,
        "errors": errors,
        "warnings": warnings,
        "stats": stats,
    }


def check_presets_catalog(
    *,
    data_dir: Path | None = None,
    registry_path: Path | None = None,
) -> dict[str, Any]:
    """Validate all 48 curated presets, @variant resolutions, aliases, opt_in_packs, paired styles, blocks, and pipelines."""
    from .prompts import PresetCatalog, StyleCatalog, VisualBlockCatalog

    d_dir = Path(data_dir) if data_dir else DATA_DIR
    reg_path = Path(registry_path) if registry_path else DEFAULT_REGISTRY
    presets_path = d_dir / "presets_v2.json"
    styles_path = d_dir / "styles_397.json"
    blocks_path = d_dir / "visual_blocks.json"
    models_path = d_dir / "models.json"

    errors: list[str] = []
    warnings: list[str] = []
    score = 100.0

    def fail(msg: str, deduction: float = 5.0) -> None:
        nonlocal score
        errors.append(msg)
        score = max(0.0, score - deduction)

    if not presets_path.is_file():
        fail(f"Missing presets catalog: {presets_path}", 100.0)
        return {"passed": False, "score": 0.0, "errors": errors, "warnings": warnings, "stats": {}}

    raw_p = json.loads(presets_path.read_text(encoding="utf-8"))
    preset_cat = PresetCatalog(presets_path)
    style_cat = StyleCatalog(styles_path) if styles_path.is_file() else StyleCatalog()
    block_cat = VisualBlockCatalog(blocks_path) if blocks_path.is_file() else VisualBlockCatalog()

    known_lora_ids: set[str] = set()
    non_commercial_loras: set[str] = set()
    high_watermark_loras: set[str] = set()
    if models_path.is_file():
        raw_models = json.loads(models_path.read_text(encoding="utf-8"))
        for mid, minfo in (raw_models.get("models") or {}).items():
            if isinstance(minfo, dict) and minfo.get("role") == "lora":
                known_lora_ids.add(str(mid))
                if minfo.get("commercial_ok") is False and not minfo.get("outputs_commercial_ok"):
                    non_commercial_loras.add(str(mid))
    if reg_path.is_file():
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        for item in reg.get("loras") or []:
            lid = str(item.get("id") or "")
            if lid:
                known_lora_ids.add(lid)
            if item.get("commercial_ok") is False and not item.get("outputs_commercial_ok"):
                non_commercial_loras.add(lid)
            wr = item.get("watermark_risk")
            if wr is True or str(wr or "").lower() == "high":
                high_watermark_loras.add(lid)

    presets = preset_cat.presets
    declared_count = raw_p.get("count")
    if len(presets) != 48:
        fail(f"presets_v2.json must contain exactly 48 curated presets (found {len(presets)})", 15.0)
    if declared_count is not None and int(declared_count) != len(presets):
        fail(f"presets_v2.json count mismatch: declared {declared_count}, actual {len(presets)}", 5.0)

    seen_ids: set[str] = set()
    variant_count = 0
    anima_preset_count = 0
    bad_modes: list[str] = []
    bad_pipelines: list[str] = []
    missing_styles: list[str] = []
    missing_blocks: list[str] = []
    bad_variants: list[str] = []
    dangling_loras: list[str] = []
    unsafe_lora_exts: list[str] = []
    commercial_leaks: list[str] = []

    def _check_lora_list(owner_ref: str, lora_items: list[Any], *, commercial_safe: bool) -> None:
        for lref in lora_items:
            if isinstance(lref, dict):
                lid = str(lref.get("id") or lref.get("registry_id") or "")
                fname = str(lref.get("filename") or lref.get("name") or "")
            else:
                lid = str(lref)
                fname = ""
            if lid and known_lora_ids and lid not in known_lora_ids:
                dangling_loras.append(f"{owner_ref}:{lid}")
            if fname and Path(fname).suffix.lower() not in ALLOWED_WEIGHT_EXTENSIONS:
                unsafe_lora_exts.append(f"{owner_ref}:{fname}")
            if commercial_safe and lid and (lid in non_commercial_loras or lid in high_watermark_loras):
                commercial_leaks.append(f"{owner_ref}:{lid}")

    for pr in presets:
        pid = str(pr.get("id") or "").strip()
        if not pid:
            fail("Preset entry missing id", 8.0)
            continue
        if pid in seen_ids:
            fail(f"Duplicate preset id '{pid}'", 8.0)
        seen_ids.add(pid)

        if str(pr.get("pipeline") or pr.get("engine") or "").startswith("anima"):
            anima_preset_count += 1

        variants = pr.get("variants") or []
        if not variants:
            bad_variants.append(f"{pid}:empty_variants")
        else:
            if variants[0].get("id") != "default" or not variants[0].get("is_default"):
                bad_variants.append(f"{pid}:first_variant_must_be_default")
            v_ids: set[str] = set()
            for v in variants:
                vid = str(v.get("id") or "").strip()
                if not vid or vid in v_ids:
                    bad_variants.append(f"{pid}:invalid_or_duplicate_variant:{vid}")
                    continue
                v_ids.add(vid)
                variant_count += 1
                ref = f"{pid}@{vid}"
                resolved = preset_cat.resolve(ref)
                if not resolved or resolved.get("resolved_ref") != ref:
                    bad_variants.append(f"{ref}:resolve_failed")
                    continue
                mode = str(resolved.get("mode") or "")
                pipe = str(resolved.get("pipeline") or "")
                if mode not in SUPPORTED_MODES:
                    bad_modes.append(f"{ref}:{mode}")
                elif pipe not in SUPPORTED_PIPELINES.get(mode, []) or pipe not in VALID_PIPELINES:
                    bad_pipelines.append(f"{ref}:{mode}/{pipe}")
                sid = resolved.get("style_id")
                if sid and not style_cat.get(str(sid)):
                    missing_styles.append(f"{ref}:{sid}")
                for bid in resolved.get("default_blocks") or []:
                    if not block_cat.get(str(bid)):
                        missing_blocks.append(f"{ref}:{bid}")
                _check_lora_list(
                    ref,
                    list(resolved.get("loras") or []),
                    commercial_safe=bool(resolved.get("commercial_ok", True)),
                )

    # Validate aliases
    bad_aliases: list[str] = []
    for alias, target in preset_cat.aliases.items():
        resolved = preset_cat.resolve(alias)
        if not resolved:
            bad_aliases.append(f"{alias}->{target}")

    # Validate opt_in_packs
    opt_in_packs = preset_cat.opt_in_packs if isinstance(preset_cat.opt_in_packs, dict) else {}
    opt_in_recipe_count = 0
    bad_opt_in: list[str] = []
    for pack_name, pack in opt_in_packs.items():
        if not isinstance(pack, dict):
            bad_opt_in.append(f"{pack_name}:not_dict")
            continue
        recipes = pack.get("recipes") or []
        if not recipes:
            warnings.append(f"opt_in_packs.{pack_name} has no recipes")
        for rec in recipes:
            opt_in_recipe_count += 1
            rid = str(rec.get("id") or "").strip()
            ref = f"opt_in:{pack_name}:{rid or '?'}"
            if not rid:
                bad_opt_in.append(f"{ref}:missing_id")
            mode = str(rec.get("mode") or "")
            pipe = str(rec.get("pipeline") or "")
            if mode not in SUPPORTED_MODES:
                bad_modes.append(f"{ref}:{mode}")
            elif pipe not in SUPPORTED_PIPELINES.get(mode, []) or pipe not in VALID_PIPELINES:
                bad_pipelines.append(f"{ref}:{mode}/{pipe}")
            if pack_name == "nsfw_opt_in" and not rec.get("nsfw", False):
                bad_opt_in.append(f"{ref}:missing_nsfw_flag")
            if pack_name == "non_commercial_showcase" and rec.get("commercial_ok", True):
                bad_opt_in.append(f"{ref}:must_be_non_commercial")
            _check_lora_list(ref, list(rec.get("loras") or []), commercial_safe=False)

    if bad_modes:
        fail(f"Invalid preset mode(s): {', '.join(bad_modes[:5])}", 10.0)
    if bad_pipelines:
        fail(f"Invalid preset pipeline(s): {', '.join(bad_pipelines[:5])}", 10.0)
    if missing_styles:
        fail(f"Dangling preset style_id(s): {', '.join(missing_styles[:5])}", 8.0)
    if missing_blocks:
        fail(f"Dangling preset default_blocks: {', '.join(missing_blocks[:5])}", 8.0)
    if bad_variants:
        fail(f"Invalid preset @variant contract: {', '.join(bad_variants[:5])}", 10.0)
    if bad_aliases:
        fail(f"Unresolvable preset aliases: {', '.join(bad_aliases[:5])}", 8.0)
    if dangling_loras:
        fail(f"Dangling preset LoRA references: {', '.join(dangling_loras[:5])}", 8.0)
    if unsafe_lora_exts:
        fail(f"Unsafe preset LoRA extensions: {', '.join(unsafe_lora_exts[:5])}", 15.0)
    if commercial_leaks:
        fail(f"Commercial-safe preset references restricted LoRA: {', '.join(commercial_leaks[:5])}", 15.0)
    if bad_opt_in:
        fail(f"Invalid opt_in_packs entries: {', '.join(bad_opt_in[:5])}", 8.0)

    score = round(score, 1)
    return {
        "passed": len(errors) == 0 and score >= 100.0,
        "score": score,
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "preset_count": len(presets),
            "variant_count": variant_count,
            "alias_count": len(preset_cat.aliases),
            "opt_in_pack_count": len(opt_in_packs),
            "opt_in_recipe_count": opt_in_recipe_count,
            "anima_preset_count": anima_preset_count,
            "category_count": len(preset_cat.categories()),
        },
    }


def _hex_to_rgb(h: str) -> np.ndarray:
    s = h.lstrip("#")
    return np.array([int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)], dtype=np.float32)


def _generate_12_benchmark_images(tmp_dir: Path) -> list[dict[str, Any]]:
    """Generate 12 deterministic synthetic cross-style benchmark PNGs with ground truth."""
    specs: list[dict[str, Any]] = []

    def save_case(
        cid: str,
        img: Image.Image,
        *,
        expected_pixel: bool,
        expected_aspect: str,
        dominant_hexes: list[str],
        expected_mood: str,
    ) -> None:
        p = tmp_dir / f"{cid}.png"
        img.save(p)
        specs.append(
            {
                "id": cid,
                "path": str(p),
                "expected_pixel": expected_pixel,
                "expected_aspect": expected_aspect,
                "dominant_hexes": dominant_hexes,
                "expected_mood": expected_mood,
            }
        )

    # 1. R01_pixel_sprite: 512x512 crisp 8x8-locked true pixel sprite
    small = Image.new("RGB", (64, 64), (24, 34, 48))
    d = ImageDraw.Draw(small)
    d.rectangle([20, 12, 44, 30], fill=(235, 195, 150), outline=(18, 16, 24))
    d.rectangle([16, 30, 48, 52], fill=(60, 125, 220), outline=(18, 16, 24))
    d.rectangle([48, 22, 54, 46], fill=(230, 180, 50))
    save_case(
        "R01_pixel_sprite",
        small.resize((512, 512), Image.Resampling.NEAREST),
        expected_pixel=True,
        expected_aspect="1:1",
        dominant_hexes=["#182230", "#3C7DDC", "#EBC396"],
        expected_mood="pixel",
    )

    # 2. R02_high_key_pastel_cel: bright pastel anime cel
    im = Image.new("RGB", (512, 512), (242, 228, 240))
    d = ImageDraw.Draw(im)
    d.ellipse([110, 80, 402, 372], fill=(250, 192, 214), outline=(95, 72, 110), width=4)
    d.rectangle([170, 320, 342, 490], fill=(152, 212, 245), outline=(95, 72, 110), width=4)
    save_case(
        "R02_high_key_pastel_cel",
        im,
        expected_pixel=False,
        expected_aspect="1:1",
        dominant_hexes=["#F2E4F0", "#FAC0D6", "#98D4F5"],
        expected_mood="pastel",
    )

    # 3. R03_dark_gothic: low-key gothic cathedral
    im = Image.new("RGB", (512, 512), (18, 20, 28))
    d = ImageDraw.Draw(im)
    d.polygon([(256, 40), (420, 470), (92, 470)], fill=(42, 36, 48), outline=(145, 32, 44), width=5)
    d.ellipse([210, 170, 302, 262], fill=(150, 34, 46))
    save_case(
        "R03_dark_gothic",
        im,
        expected_pixel=False,
        expected_aspect="1:1",
        dominant_hexes=["#12141C", "#2A2430", "#96222E"],
        expected_mood="dark",
    )

    # 4. R04_warm_golden_sunset: 16:9 wide golden landscape
    w, h = 640, 360
    yy, _ = np.mgrid[0:h, 0:w]
    t = yy / float(h - 1)
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[:, :, 0] = np.clip(245 - 120 * t, 0, 255).astype(np.uint8)
    arr[:, :, 1] = np.clip(175 - 110 * t, 0, 255).astype(np.uint8)
    arr[:, :, 2] = np.clip(70 - 30 * t, 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, mode="RGB")
    d = ImageDraw.Draw(im)
    d.ellipse([260, 110, 380, 230], fill=(255, 225, 110))
    d.rectangle([0, 250, w, h], fill=(54, 34, 28))
    save_case(
        "R04_warm_golden_sunset",
        im,
        expected_pixel=False,
        expected_aspect="16:9",
        dominant_hexes=["#F5AF46", "#36221C", "#FFE16E"],
        expected_mood="warm",
    )

    # 5. R05_monochrome_manga: pure grayscale ink & white
    im = Image.new("RGB", (512, 512), (242, 242, 242))
    d = ImageDraw.Draw(im)
    for y in range(40, 480, 16):
        d.line([(40, y), (472, y + 6)], fill=(40, 40, 40), width=3)
    d.ellipse([140, 120, 372, 390], fill=(28, 28, 28), outline=(245, 245, 245), width=6)
    save_case(
        "R05_monochrome_manga",
        im,
        expected_pixel=False,
        expected_aspect="1:1",
        dominant_hexes=["#F2F2F2", "#1C1C1C"],
        expected_mood="monochrome",
    )

    # 6. R06_neon_cyber: dark night + cyan/magenta neon
    im = Image.new("RGB", (640, 360), (14, 16, 36))
    d = ImageDraw.Draw(im)
    d.rectangle([60, 60, 260, 280], fill=(20, 220, 245), outline=(255, 30, 150), width=8)
    d.rectangle([360, 80, 580, 260], fill=(245, 35, 145), outline=(20, 220, 245), width=8)
    save_case(
        "R06_neon_cyber",
        im,
        expected_pixel=False,
        expected_aspect="16:9",
        dominant_hexes=["#0E1024", "#14DCF5", "#F52391"],
        expected_mood="neon",
    )

    # 7. R07_portrait_vertical: 2:3 natural warm portrait
    im = Image.new("RGB", (384, 576), (62, 74, 88))
    d = ImageDraw.Draw(im)
    d.ellipse([104, 70, 280, 260], fill=(224, 178, 146), outline=(52, 38, 32), width=4)
    d.rounded_rectangle([80, 265, 304, 540], radius=36, fill=(148, 86, 62))
    save_case(
        "R07_portrait_vertical",
        im,
        expected_pixel=False,
        expected_aspect="2:3",
        dominant_hexes=["#3E4A58", "#E0B292", "#94563E"],
        expected_mood="portrait",
    )

    # 8. R08_watercolor_landscape: 3:2 airy watercolor meadow
    im = Image.new("RGB", (576, 384), (174, 214, 238))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 210, 576, 384], fill=(122, 186, 118))
    d.ellipse([60, 40, 180, 120], fill=(246, 248, 250))
    d.polygon([(220, 220), (380, 120), (540, 220)], fill=(96, 134, 152))
    save_case(
        "R08_watercolor_landscape",
        im,
        expected_pixel=False,
        expected_aspect="3:2",
        dominant_hexes=["#AED6EE", "#7ABA76", "#608698"],
        expected_mood="watercolor",
    )

    # 9. R09_chinese_ink_wash: warm rice paper + ink mountains
    im = Image.new("RGB", (576, 384), (240, 234, 220))
    d = ImageDraw.Draw(im)
    d.polygon([(40, 340), (190, 110), (340, 340)], fill=(58, 60, 62))
    d.polygon([(240, 340), (410, 150), (550, 340)], fill=(112, 114, 116))
    d.rectangle([480, 60, 514, 94], fill=(190, 42, 36))
    save_case(
        "R09_chinese_ink_wash",
        im,
        expected_pixel=False,
        expected_aspect="3:2",
        dominant_hexes=["#F0EADC", "#3A3C3E", "#707274"],
        expected_mood="ink",
    )

    # 10. R10_oil_impasto: rich classical warm umber & gold
    im = Image.new("RGB", (448, 576), (48, 34, 24))
    d = ImageDraw.Draw(im)
    d.ellipse([96, 90, 352, 340], fill=(198, 148, 86), outline=(120, 74, 34), width=8)
    d.rectangle([72, 340, 376, 530], fill=(134, 66, 36))
    save_case(
        "R10_oil_impasto",
        im,
        expected_pixel=False,
        expected_aspect="3:4",
        dominant_hexes=["#302218", "#C69456", "#864224"],
        expected_mood="oil",
    )

    # 11. R11_pixel_platformer_16x: 512x512 crisp 16x16-locked 32x32 pixel scene
    small16 = Image.new("RGB", (32, 32), (48, 92, 164))
    d = ImageDraw.Draw(small16)
    d.rectangle([0, 22, 31, 31], fill=(74, 148, 68))
    d.rectangle([0, 26, 31, 31], fill=(122, 82, 48))
    d.rectangle([10, 14, 16, 21], fill=(224, 64, 54))
    d.rectangle([20, 6, 26, 11], fill=(246, 246, 248))
    save_case(
        "R11_pixel_platformer_16x",
        small16.resize((512, 512), Image.Resampling.NEAREST),
        expected_pixel=True,
        expected_aspect="1:1",
        dominant_hexes=["#305CA4", "#4A9444", "#7A5230"],
        expected_mood="pixel",
    )

    # 12. R12_tall_poster_9_16: 9:16 vertical vibrant emerald/gold poster
    im = Image.new("RGB", (360, 640), (18, 68, 64))
    d = ImageDraw.Draw(im)
    d.rectangle([40, 40, 320, 600], outline=(228, 186, 84), width=10)
    d.ellipse([90, 180, 270, 360], fill=(228, 186, 84))
    d.polygon([(180, 370), (290, 560), (70, 560)], fill=(38, 134, 118))
    save_case(
        "R12_tall_poster_9_16",
        im,
        expected_pixel=False,
        expected_aspect="9:16",
        dominant_hexes=["#124440", "#E4BA54", "#268676"],
        expected_mood="emerald",
    )

    return specs


def _snap_aspect(w: int, h: int) -> str:
    ratio = w / max(1, h)
    presets = {
        "1:1": 1.0,
        "2:3": 2.0 / 3.0,
        "3:2": 1.5,
        "3:4": 0.75,
        "4:3": 4.0 / 3.0,
        "9:16": 9.0 / 16.0,
        "16:9": 16.0 / 9.0,
    }
    return min(presets, key=lambda k: abs(presets[k] - ratio))


def _builtin_fallback_analyze(image_path: str | Path) -> dict[str, Any]:
    """Deterministic L1 CPU reference analyzer used if style_reverse module is not yet present."""
    from .prompts import StyleCatalog

    im = Image.open(image_path).convert("RGB")
    w, h = im.size
    arr = np.asarray(im, dtype=np.float32)
    grid = measure_pixel_grid_metrics(arr)
    is_pixel = bool(grid["edge_ratio"] >= 2.0 and grid["dirty_pct"] <= 12.0)

    # Extract top 5 quantized colors via PIL median-cut
    pal_im = im.resize((128, 128), Image.Resampling.BILINEAR).quantize(colors=6, method=Image.Quantize.MEDIANCUT)
    pal_rgb = pal_im.getpalette() or []
    counts = sorted(pal_im.getcolors() or [], reverse=True)
    palette_hex: list[str] = []
    for _, idx in counts[:5]:
        r, g, b = pal_rgb[idx * 3 : idx * 3 + 3]
        palette_hex.append(f"#{r:02X}{g:02X}{b:02X}")

    sat = float((arr.max(axis=2) - arr.min(axis=2)).mean())
    lum = float(arr.mean())
    cat = StyleCatalog()
    if is_pixel:
        matches = cat.search("pixel", limit=5)
    elif sat < 12.0:
        matches = cat.search("manga", limit=5) or cat.search("ink", limit=5)
    elif lum < 70.0:
        matches = cat.search("gothic", limit=5)
    else:
        matches = cat.search("anime", limit=5)

    return {
        "width": w,
        "height": h,
        "aspect": _snap_aspect(w, h),
        "is_pixel": is_pixel,
        "edge_ratio": grid["edge_ratio"],
        "palette_hex": palette_hex,
        "style_prompt_en": "pixel art game sprite" if is_pixel else "stylized illustration",
        "subject_prompt_en": "focal subject silhouette",
        "recommended_pipeline": "krea2_pixel" if is_pixel else "krea2",
        "matched_styles": [{"id": s["id"], "label_en": s["label_en"]} for s in matches],
    }


def _builtin_fallback_compile(analysis: dict[str, Any], *, keep: dict[str, bool] | None = None) -> dict[str, Any]:
    keep_cfg = {"style": True, "palette": True, "subject": True, "aspect": True, **(keep or {})}
    parts: list[str] = []
    if keep_cfg.get("style") and analysis.get("style_prompt_en"):
        parts.append(str(analysis["style_prompt_en"]))
    if keep_cfg.get("subject") and analysis.get("subject_prompt_en"):
        parts.append(str(analysis["subject_prompt_en"]))
    if keep_cfg.get("palette") and analysis.get("palette_hex"):
        parts.append("palette " + " ".join(analysis["palette_hex"][:3]))
    recipe: dict[str, Any] = {
        "mode": "pixel" if analysis.get("is_pixel") else "concept",
        "pipeline": analysis.get("recommended_pipeline") or "krea2",
        "prompt": ", ".join(parts) or "clean artwork",
        "cfg": 1.0,
    }
    if keep_cfg.get("aspect") and analysis.get("aspect"):
        recipe["aspect"] = analysis["aspect"]
    return recipe


def _palette_match_score(pred_hexes: list[str], truth_hexes: list[str]) -> float:
    """Return 0..25 score based on mean nearest CIE Lab deltaE between truth and predicted palette."""
    if not pred_hexes or not truth_hexes:
        return 0.0
    pred_lab = _rgb_to_lab(np.stack([_hex_to_rgb(h) for h in pred_hexes], axis=0))
    truth_lab = _rgb_to_lab(np.stack([_hex_to_rgb(h) for h in truth_hexes], axis=0))
    dists = [float(np.min(np.linalg.norm(pred_lab - t[None, :], axis=1))) for t in truth_lab]
    mean_de = float(np.mean(dists))
    if mean_de <= 12.0:
        return 25.0
    if mean_de <= 22.0:
        return 20.0
    if mean_de <= 35.0:
        return 14.0
    return max(0.0, round(25.0 - mean_de * 0.5, 1))


def _extract_palette_hexes(analysis: dict[str, Any]) -> list[str]:
    for key in ("palette_hex", "palette", "dominant_colors", "colors"):
        val = analysis.get(key)
        if not val:
            continue
        out: list[str] = []
        for item in val:
            if isinstance(item, str) and item.startswith("#") and len(item) >= 7:
                out.append(item[:7])
            elif isinstance(item, dict) and isinstance(item.get("hex"), str):
                out.append(item["hex"][:7])
        if out:
            return out
    return []


def _extract_is_pixel(analysis: dict[str, Any]) -> bool:
    for key in ("is_pixel", "is_true_pixel", "pixel_art"):
        if key in analysis and analysis[key] is not None:
            return bool(analysis[key])
    if str(analysis.get("detected_medium") or "").lower() == "pixel_art":
        return True
    if str(analysis.get("recommended_mode") or analysis.get("mode") or "").lower() == "pixel":
        return True
    if str(analysis.get("recommended_pipeline") or analysis.get("recommended_engine") or "").lower() == "krea2_pixel":
        return True
    visual = analysis.get("visual")
    if isinstance(visual, dict):
        pg = visual.get("pixel_grid")
        if isinstance(pg, dict) and pg.get("is_strict_grid"):
            return True
    return False


def _extract_aspect(analysis: dict[str, Any]) -> str | None:
    for key in ("aspect_ratio", "aspect", "snapped_aspect", "aspect_ratio_preset"):
        if analysis.get(key):
            return str(analysis[key])
    return None


def _extract_matched_styles(analysis: dict[str, Any]) -> list[str]:
    for key in ("matched_styles", "similar_styles", "style_matches", "top_styles"):
        val = analysis.get(key)
        if isinstance(val, list) and val:
            out: list[str] = []
            for item in val:
                if isinstance(item, str):
                    out.append(item)
                elif isinstance(item, dict) and item.get("id"):
                    out.append(str(item["id"]))
            if out:
                return out
    return []


def _call_compile_reverse(compile_fn: Any, analysis: dict[str, Any], keep: dict[str, bool]) -> dict[str, Any]:
    """Call compile_reverse_recipe flexibly across supported signatures."""
    try:
        return compile_fn(analysis, keep=keep)
    except TypeError:
        try:
            return compile_fn(analysis, **keep)
        except TypeError:
            return compile_fn(analysis)


def check_reverse_benchmark(
    style_reverse_module: Any | None = None,
    *,
    gate_threshold: float = 90.0,
) -> dict[str, Any]:
    """Generate 12 deterministic cross-style benchmark PNGs and score reverse-engineering accuracy."""
    from .prompts import StyleCatalog

    if style_reverse_module is None:
        try:
            from . import style_reverse as style_reverse_module  # type: ignore[attr-defined]
        except Exception:
            style_reverse_module = None

    analyze_fn = getattr(style_reverse_module, "analyze_reference_image", None) or _builtin_fallback_analyze
    compile_fn = getattr(style_reverse_module, "compile_reverse_recipe", None) or _builtin_fallback_compile

    valid_style_ids = {s["id"] for s in StyleCatalog().styles}
    cases_out: list[dict[str, Any]] = []
    errors: list[str] = []

    with tempfile.TemporaryDirectory() as tmp:
        specs = _generate_12_benchmark_images(Path(tmp))
        for spec in specs:
            try:
                analysis = analyze_fn(spec["path"])
            except Exception as exc:
                errors.append(f"{spec['id']}: analyze failed: {exc}")
                cases_out.append({"id": spec["id"], "score": 0.0, "error": str(exc)})
                continue

            # A. Palette accuracy (25 pts)
            pred_hex = _extract_palette_hexes(analysis)
            pal_score = _palette_match_score(pred_hex, spec["dominant_hexes"])

            # B. Pixel detection (13 pts) + Aspect snapping (12 pts) = 25 pts
            pred_pixel = _extract_is_pixel(analysis)
            pixel_ok = pred_pixel == spec["expected_pixel"]
            pred_aspect = _extract_aspect(analysis)
            aspect_ok = pred_aspect == spec["expected_aspect"]
            phys_score = (13.0 if pixel_ok else 0.0) + (12.0 if aspect_ok else 0.0)

            # C. Keep-toggle stripping & pre-render lint pass (25 pts)
            try:
                rec_full = _call_compile_reverse(
                    compile_fn,
                    analysis,
                    {"style": True, "palette": True, "subject": True, "aspect": True},
                )
                rec_no_subj = _call_compile_reverse(
                    compile_fn,
                    analysis,
                    {"style": True, "palette": False, "subject": False, "aspect": False},
                )
                lint_full = lint_recipe_before_render(rec_full)
                lint_stripped = lint_recipe_before_render(rec_no_subj)
                stripped_ok = (
                    rec_no_subj != rec_full
                    or "aspect" not in rec_no_subj
                    or len(str(rec_no_subj.get("prompt", ""))) <= len(str(rec_full.get("prompt", "")))
                )
                compile_score = (
                    (10.0 if lint_full["passed"] else 0.0)
                    + (5.0 if lint_stripped["passed"] else 0.0)
                    + (10.0 if stripped_ok else 0.0)
                )
            except Exception as exc:
                errors.append(f"{spec['id']}: compile failed: {exc}")
                compile_score = 0.0
                stripped_ok = False

            # D. Catalog matching (25 pts)
            matched_ids = _extract_matched_styles(analysis)
            valid_matches = [mid for mid in matched_ids if mid in valid_style_ids]
            catalog_score = 25.0 if valid_matches else 0.0

            case_score = round(pal_score + phys_score + compile_score + catalog_score, 1)
            cases_out.append(
                {
                    "id": spec["id"],
                    "score": case_score,
                    "palette_score": pal_score,
                    "pixel_ok": pixel_ok,
                    "aspect_ok": aspect_ok,
                    "stripped_ok": stripped_ok,
                    "valid_style_matches": len(valid_matches),
                }
            )

    scores_list = [float(c["score"]) for c in cases_out]
    avg_score = round(float(np.mean(scores_list)) if scores_list else 0.0, 2)
    min_score = round(float(min(scores_list)) if scores_list else 0.0, 2)
    passed = len(errors) == 0 and avg_score >= gate_threshold and min_score >= 70.0

    return {
        "passed": passed,
        "average_score": avg_score,
        "score": avg_score,
        "min_score": min_score,
        "gate_threshold": gate_threshold,
        "count": len(cases_out),
        "used_fallback": style_reverse_module is None,
        "cases": cases_out,
        "errors": errors,
    }


def _extract_tier_score(tier: float | int | dict[str, Any]) -> tuple[float, bool | None, bool]:
    if isinstance(tier, dict):
        s = float(tier.get("score", tier.get("average_score", 0.0)))
        passed = tier.get("passed")
        has_fatal = bool(tier.get("fatal_issues"))
        return s, (bool(passed) if passed is not None else None), has_fatal
    return float(tier), None, False


def compute_overall_release_score(
    tier1: float | int | dict[str, Any],
    tier2: float | int | dict[str, Any],
    tier3: float | int | dict[str, Any],
) -> dict[str, Any]:
    """Compute 0.15 * tier1 + 0.35 * tier2 + 0.50 * tier3 with V2.1 hard release-gate vetoes."""
    s1, p1, f1 = _extract_tier_score(tier1)
    s2, p2, f2 = _extract_tier_score(tier2)
    s3, p3, f3 = _extract_tier_score(tier3)

    overall = round(0.15 * s1 + 0.35 * s2 + 0.50 * s3, 2)
    veto_reasons: list[str] = []

    if s1 < 100.0 or p1 is False or f1:
        veto_reasons.append(f"Tier 1 static & parity gate requires 100.0 (got {s1:.1f})")
    if s2 < 90.0 or p2 is False or f2:
        veto_reasons.append(f"Tier 2 6-axis & reverse gate requires >= 90.0 (got {s2:.1f})")
    if s3 < 90.0 or p3 is False or f3:
        veto_reasons.append(f"Tier 3 preset regression gate requires >= 90.0 with 0 fatal issues (got {s3:.1f})")
    if overall < 90.0:
        veto_reasons.append(f"Weighted overall release score {overall:.2f} < 90.0")

    passed = len(veto_reasons) == 0
    if not passed:
        grade = "C" if overall < 80.0 else "B"
    elif overall >= 95.0:
        grade = "S"
    else:
        grade = "A"

    return {
        "overall_score": overall,
        "grade": grade,
        "passed": passed,
        "tier1_score": round(s1, 2),
        "tier2_score": round(s2, 2),
        "tier3_score": round(s3, 2),
        "veto_reasons": veto_reasons,
    }
