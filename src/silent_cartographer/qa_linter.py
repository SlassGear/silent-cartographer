"""Pre-render 0-GPU recipe linter and pure, idempotent QA fix-action patcher (V2.1)."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent / "data"
VISUAL_BLOCKS_FILE = DATA_DIR / "visual_blocks.json"

ALLOWED_WEIGHT_EXTENSIONS = {".safetensors", ".gguf", ".onnx"}
UNSAFE_WEIGHT_EXTENSIONS = {".ckpt", ".pkl", ".pickle", ".pt", ".pth", ".bin"}

DISTILL_KEYWORDS = (
    "dmd",
    "turbo",
    "distill",
    "8step",
    "8-step",
    "lightning",
    "lcm",
    "hyper",
)

# Built-in visual block conflict rules (augmented dynamically if visual_blocks.json exists).
PIXEL_CONFLICT_BLOCKS = {
    "film-grain",
    "finish-film-grain",
    "dreamy-bokeh",
    "shallow-dof",
    "finish-shallow-dof",
    "bokeh",
    "anamorphic-flare",
    "motion-blur",
    "photoreal-skin",
}

MONOCHROME_BLOCKS = {
    "monochrome",
    "monochrome-ink",
    "palette-monochrome",
    "noir-bw",
    "black-and-white",
    "ink-monochrome",
    "gothic-monochrome",
}

VIVID_NEON_BLOCKS = {
    "rainy-neon",
    "cyber-neon",
    "palette-neon",
    "neon-cyber",
    "neon-rain",
    "vivid-pop",
    "pastel-pop",
    "hyperpop",
}

NEGATIVE_MENTION_EN_RE = re.compile(
    r"\b(?:no|without|avoid|don't|do\s+not|never|zero|exclude|remove)\s+"
    r"(?:[a-z][a-z0-9_-]{1,20})\b",
    re.IGNORECASE,
)
NEGATIVE_MENTION_ZH_RE = re.compile(
    r"(?:不要|没有|无文字|无水印|去水印|不含|禁止出现|别画|不要画)"
)
CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
ASCII_WORD_RE = re.compile(r"[A-Za-z]{2,}")
ANIMA_UNDERSCORE_TAG_RE = re.compile(r"\b[a-z]{2,15}_[a-z]{2,15}(?:_[a-z]{2,15})?\b")

ALLOWED_FIX_OPS: frozenset[str] = frozenset(
    {
        # 12 canonical V2.1 snake_case recipe patch ops
        "set_cfg",
        "align_dims_16",
        "set_grounding_zero",
        "auto_balance_loras",
        "remove_conflicting_blocks",
        "switch_pipeline",
        "vary_seed",
        "lower_lora_strength",
        "enable_dual_pass",
        "re_quantize_palette",
        "toggle_color_match",
        "lower_usdu_denoise",
        # Domain-specific helpers
        "redo_ui_part",
        "feather_mask",
        "enable_tiled_vae",
        # Dot-notation aliases from QA_METHODOLOGY.md
        "recipe.patch",
        "loras.autoBalance",
        "loras.removeConflict",
        "pipeline.switch",
        "prompt.stripConflict",
        "pixel.regrid",
        "pixel.requantize",
        "ui.redoPart",
        "inpaint.featherMask",
        "upscale.enableTiledVae",
        "upscale.applyMklMatch",
        "seed.reroll",
    }
)


def _is_distill_lora(item: dict[str, Any]) -> bool:
    if item.get("is_distill") or item.get("role_slot") == "accelerator":
        return True
    hay = " ".join(
        str(item.get(k) or "")
        for k in ("id", "name", "filename", "category", "base_variant")
    ).lower()
    return any(tok in hay for tok in DISTILL_KEYWORDS)


def _infer_lora_family(item: dict[str, Any], default_family: str) -> str:
    fam = str(item.get("family") or "").strip().lower()
    if fam in ("krea2", "moss", "zimage", "anima"):
        return fam
    hay = " ".join(str(item.get(k) or "") for k in ("id", "name", "filename")).lower()
    if "anima" in hay:
        return "anima"
    if "moss" in hay:
        return "moss"
    if "zimage" in hay or "zit_" in hay or "z_image" in hay:
        return "zimage"
    if "krea" in hay or "k2-" in hay or "k2_" in hay:
        return "krea2"
    return default_family


def _default_family_from_pipeline(pipeline: str) -> str:
    p = pipeline.lower()
    if "anima" in p:
        return "anima"
    if p.startswith("moss") and "+" not in p:
        return "moss"
    if p.startswith("zimage") and "+" not in p:
        return "zimage"
    return "krea2"


def _load_declared_block_conflicts() -> dict[str, set[str]]:
    conflicts: dict[str, set[str]] = {}
    if not VISUAL_BLOCKS_FILE.is_file():
        return conflicts
    try:
        raw = json.loads(VISUAL_BLOCKS_FILE.read_text(encoding="utf-8"))
        blocks = raw.get("blocks") if isinstance(raw, dict) else raw
        if isinstance(blocks, list):
            for blk in blocks:
                if not isinstance(blk, dict) or not blk.get("id"):
                    continue
                bid = str(blk["id"])
                for other in blk.get("conflicts_with") or []:
                    oid = str(other)
                    conflicts.setdefault(bid, set()).add(oid)
                    conflicts.setdefault(oid, set()).add(bid)
    except Exception:
        pass
    return conflicts


def _make_fix(
    *,
    fix_id: str,
    issue_code: str,
    severity: str,
    label_zh: str,
    label_en: str,
    op: str,
    params: dict[str, Any],
    requires_rerender: bool = True,
    auto_applicable: bool = True,
) -> dict[str, Any]:
    return {
        "id": fix_id,
        "issue_code": issue_code,
        "severity": severity,
        "label_zh": label_zh,
        "label_en": label_en,
        "auto_applicable": auto_applicable,
        "requires_rerender": requires_rerender,
        "op": op,
        "params": params,
    }


def _align_16(val: int) -> int:
    return max(64, int(round(int(val) / 16.0)) * 16)


def lint_recipe_before_render(
    recipe: dict[str, Any],
    *,
    loras: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """0-GPU static pre-render recipe audit with structured warnings, fatal issues, and executable fixes."""
    mode = str(recipe.get("mode") or "concept").lower()
    pipeline = str(recipe.get("pipeline") or ("krea2_pixel" if mode == "pixel" else "krea2")).lower()
    prompt_en = str(recipe.get("prompt") or "")
    prompt_zh = str(recipe.get("prompt_zh") or "")
    active_loras = list(loras if loras is not None else (recipe.get("loras") or []))
    cfg = recipe.get("cfg")
    width = recipe.get("width")
    height = recipe.get("height")
    grounding_px = recipe.get("grounding_px")
    blocks_raw = recipe.get("visual_blocks")
    if blocks_raw is None:
        blocks_raw = recipe.get("blocks")
    visual_blocks = [str(b).strip() for b in (blocks_raw or []) if str(b).strip()]

    warnings: list[dict[str, Any]] = []
    fatal_issues: list[dict[str, Any]] = []
    remediations: list[str] = []
    fix_actions: list[dict[str, Any]] = []
    score = 100.0

    def add_issue(
        *,
        code: str,
        severity: str,
        message: str,
        deduction: float,
        remediation: str | None = None,
        fix_action: dict[str, Any] | None = None,
    ) -> None:
        nonlocal score
        entry: dict[str, Any] = {
            "code": code,
            "severity": severity,
            "message": message,
            "deduction": round(float(deduction), 1),
        }
        if fix_action is not None:
            entry["fix_action"] = fix_action
            fix_actions.append(fix_action)
        if severity == "fatal":
            fatal_issues.append(entry)
        else:
            warnings.append(entry)
        if remediation:
            remediations.append(remediation)
        score = max(0.0, score - float(deduction))

    # 1. Safe weight extension check + collect LoRA identifiers
    lora_names_lower: list[str] = []
    for item in active_loras:
        fname = str(item.get("filename") or item.get("path") or item.get("name") or "").strip()
        low = fname.lower()
        lora_names_lower.append(low)
        suffix = Path(low).suffix
        if suffix in UNSAFE_WEIGHT_EXTENSIONS:
            add_issue(
                code="unsafe_weight_extension",
                severity="fatal",
                message=f"Unsafe non-safetensors weight '{fname}' is blocked by security policy.",
                deduction=50.0,
                remediation="Replace with a .safetensors, .gguf, or .onnx weight.",
            )

    # 2. Mutually exclusive identity_edit_v2 + general_edit_v2 (fatal)
    has_identity_edit = any("identity_edit" in n for n in lora_names_lower)
    has_general_edit = any("general_edit" in n for n in lora_names_lower)
    if has_identity_edit and has_general_edit:
        add_issue(
            code="mutually_exclusive_edit_loras",
            severity="fatal",
            message=(
                "Mutually exclusive LoRAs detected: krea2_identity_edit_v2 and krea2_general_edit_v2 "
                "cannot be loaded simultaneously."
            ),
            deduction=40.0,
            remediation="Remove krea2_general_edit_v2 (or choose a single edit LoRA).",
            fix_action=_make_fix(
                fix_id="fix_remove_conflicting_edit_lora",
                issue_code="mutually_exclusive_edit_loras",
                severity="fatal",
                label_zh="移除互斥的 General Edit LoRA",
                label_en="Remove conflicting General Edit LoRA",
                op="auto_balance_loras",
                params={"remove_conflict": True, "remove_pattern": "general_edit"},
            ),
        )

    # 3. Krea 2 Turbo cfg > 1.5 (warning, fix set_cfg)
    is_krea2_turbo = (
        ("krea2" in pipeline)
        and ("raw" not in pipeline)
        and (not recipe.get("krea2_raw"))
    )
    if is_krea2_turbo and cfg is not None and float(cfg) > 1.5:
        add_issue(
            code="krea2_turbo_high_cfg",
            severity="warning",
            message=f"Krea 2 Turbo expects cfg <= 1.5 (got cfg={cfg}); higher CFG causes plastic overbake.",
            deduction=12.0,
            remediation="Set cfg to 1.0 for Krea 2 Turbo.",
            fix_action=_make_fix(
                fix_id="fix_krea2_turbo_cfg",
                issue_code="krea2_turbo_high_cfg",
                severity="warning",
                label_zh="将 Krea 2 Turbo CFG 设为 1.0",
                label_en="Reset Krea 2 Turbo CFG to 1.0",
                op="set_cfg",
                params={"cfg": 1.0},
            ),
        )

    # 4. Anima cfg > 5.0 or Anima Turbo cfg > 1.5 (warning, fix set_cfg)
    is_anima = "anima" in pipeline
    is_anima_turbo = is_anima and (
        "turbo" in pipeline
        or bool(recipe.get("anima_turbo"))
        or bool(recipe.get("turbo"))
        or any("anima" in n and "turbo" in n for n in lora_names_lower)
    )
    if is_anima and cfg is not None:
        cfg_val = float(cfg)
        if is_anima_turbo and cfg_val > 1.5:
            add_issue(
                code="anima_turbo_high_cfg",
                severity="warning",
                message=f"Anima Turbo expects cfg <= 1.5 (got cfg={cfg}); higher CFG causes line artifacts.",
                deduction=12.0,
                remediation="Set cfg to 1.0 for Anima Turbo.",
                fix_action=_make_fix(
                    fix_id="fix_anima_turbo_cfg",
                    issue_code="anima_turbo_high_cfg",
                    severity="warning",
                    label_zh="将 Anima Turbo CFG 设为 1.0",
                    label_en="Reset Anima Turbo CFG to 1.0",
                    op="set_cfg",
                    params={"cfg": 1.0},
                ),
            )
        elif not is_anima_turbo and cfg_val > 5.0:
            add_issue(
                code="anima_high_cfg",
                severity="warning",
                message=f"Anima expects cfg <= 5.0 (got cfg={cfg}); higher CFG oversaturates cel colors.",
                deduction=12.0,
                remediation="Set cfg to 4.5 for Anima.",
                fix_action=_make_fix(
                    fix_id="fix_anima_cfg",
                    issue_code="anima_high_cfg",
                    severity="warning",
                    label_zh="将 Anima CFG 降至 4.5",
                    label_en="Lower Anima CFG to 4.5",
                    op="set_cfg",
                    params={"cfg": 4.5},
                ),
            )

    # 5. Anima non-multiple-of-16 dimensions (warning, fix align_dims_16)
    if is_anima:
        bad_w = width is not None and int(width) % 16 != 0
        bad_h = height is not None and int(height) % 16 != 0
        if bad_w or bad_h:
            tw = _align_16(int(width)) if width is not None else None
            th = _align_16(int(height)) if height is not None else None
            add_issue(
                code="anima_resolution_unaligned",
                severity="warning",
                message=f"Anima requires dimensions divisible by 16 (got {width}x{height}).",
                deduction=10.0,
                remediation=f"Align dimensions to 16px multiples ({tw}x{th}).",
                fix_action=_make_fix(
                    fix_id="fix_anima_align_16",
                    issue_code="anima_resolution_unaligned",
                    severity="warning",
                    label_zh="将分辨率对齐为 16 的倍数",
                    label_en="Align width and height to multiples of 16",
                    op="align_dims_16",
                    params={k: v for k, v in (("width", tw), ("height", th)) if v is not None},
                ),
            )

    # 6. Sheet grounding_px > 0 (warning, fix set_grounding_zero)
    if (mode == "sheet" or pipeline == "krea2_quadview") and grounding_px is not None and int(grounding_px) > 0:
        add_issue(
            code="sheet_grounding_nonzero",
            severity="warning",
            message=f"Character sheet has grounding_px={grounding_px}; >0 leaks source background onto the white sheet.",
            deduction=10.0,
            remediation="Set grounding_px to 0 for clean white turnaround sheets.",
            fix_action=_make_fix(
                fix_id="fix_sheet_grounding_zero",
                issue_code="sheet_grounding_nonzero",
                severity="warning",
                label_zh="将四视图 grounding_px 归零",
                label_en="Set sheet grounding_px to 0",
                op="set_grounding_zero",
                params={"grounding_px": 0},
            ),
        )

    # 7. Same-family LoRA weight sum > 1.55 / > 1.65 (excluding distill LoRAs; fix auto_balance_loras)
    default_fam = _default_family_from_pipeline(pipeline)
    family_sums: dict[str, float] = {}
    for item in active_loras:
        if item.get("enabled") is False:
            continue
        if _is_distill_lora(item):
            continue
        strength = float(item.get("strength", 0.85))
        if strength <= 0.0:
            continue
        fam = _infer_lora_family(item, default_fam)
        family_sums[fam] = family_sums.get(fam, 0.0) + strength

    for fam, total_w in sorted(family_sums.items()):
        if total_w > 1.65:
            add_issue(
                code="lora_weight_overbake",
                severity="warning",
                message=(
                    f"Same-family ({fam}) LoRA total strength is {total_w:.2f} (> 1.65); "
                    "high risk of latent overbake and artifacts."
                ),
                deduction=16.0,
                remediation=f"Auto-balance {fam} LoRA weights down to total 1.35.",
                fix_action=_make_fix(
                    fix_id=f"fix_balance_loras_{fam}",
                    issue_code="lora_weight_overbake",
                    severity="warning",
                    label_zh=f"自动平衡 {fam} 家族 LoRA 总权重至 1.35",
                    label_en=f"Auto-balance {fam} LoRA weights to 1.35",
                    op="auto_balance_loras",
                    params={"family": fam, "target_total": 1.35},
                ),
            )
        elif total_w > 1.55:
            add_issue(
                code="lora_weight_budget_exceeded",
                severity="warning",
                message=(
                    f"Same-family ({fam}) LoRA total strength is {total_w:.2f} (> 1.55); "
                    "recommended budget is <= 1.55."
                ),
                deduction=10.0,
                remediation=f"Auto-balance {fam} LoRA weights down to total 1.35.",
                fix_action=_make_fix(
                    fix_id=f"fix_balance_loras_{fam}",
                    issue_code="lora_weight_budget_exceeded",
                    severity="warning",
                    label_zh=f"平衡 {fam} 家族 LoRA 总权重至 1.35",
                    label_en=f"Auto-balance {fam} LoRA weights to 1.35",
                    op="auto_balance_loras",
                    params={"family": fam, "target_total": 1.35},
                ),
            )

    # 8. Visual block conflicts (fix remove_conflicting_blocks)
    if visual_blocks:
        conflicting: list[str] = []
        block_set = set(visual_blocks)
        declared_conflicts = _load_declared_block_conflicts()

        # Pixel mode + film-grain / dreamy-bokeh / shallow-dof
        if mode == "pixel" or pipeline == "krea2_pixel":
            for b in visual_blocks:
                if b in PIXEL_CONFLICT_BLOCKS and b not in conflicting:
                    conflicting.append(b)

        # Monochrome + vivid neon
        mono_hits = [b for b in visual_blocks if b in MONOCHROME_BLOCKS]
        neon_hits = [b for b in visual_blocks if b in VIVID_NEON_BLOCKS]
        if mono_hits and neon_hits:
            for b in neon_hits:
                if b not in conflicting:
                    conflicting.append(b)

        # Symmetric conflicts declared in visual_blocks.json
        seen_pairs: set[tuple[str, str]] = set()
        for b in visual_blocks:
            for other in declared_conflicts.get(b, set()):
                if other in block_set:
                    pair = (min(b, other), max(b, other))
                    if pair not in seen_pairs:
                        seen_pairs.add(pair)
                        # Remove the later block in user order
                        later = other if visual_blocks.index(other) > visual_blocks.index(b) else b
                        if later not in conflicting:
                            conflicting.append(later)

        if conflicting:
            add_issue(
                code="visual_block_conflict",
                severity="warning",
                message=f"Conflicting visual blocks detected: {', '.join(conflicting)}.",
                deduction=10.0,
                remediation=f"Remove conflicting visual blocks: {', '.join(conflicting)}.",
                fix_action=_make_fix(
                    fix_id="fix_remove_conflicting_blocks",
                    issue_code="visual_block_conflict",
                    severity="warning",
                    label_zh="移除冲突的视觉积木",
                    label_en="Remove conflicting visual blocks",
                    op="remove_conflicting_blocks",
                    params={"remove_blocks": conflicting},
                ),
            )

    # 9. Negative-mention traps on distilled models (when cfg == 1.0)
    is_distilled_cfg1 = (
        (cfg is not None and abs(float(cfg) - 1.0) <= 0.05)
        or (
            cfg is None
            and (
                is_krea2_turbo
                or is_anima_turbo
                or "turbo" in pipeline
                or (pipeline == "moss" and bool(recipe.get("fast_8step")))
            )
        )
    )
    if is_distilled_cfg1:
        combined_pos = f"{prompt_en} {prompt_zh}".strip()
        neg_hits = NEGATIVE_MENTION_EN_RE.findall(prompt_en) + NEGATIVE_MENTION_ZH_RE.findall(combined_pos)
        if neg_hits:
            sample_hits = ", ".join(dict.fromkeys(h.strip() for h in neg_hits[:3]))
            add_issue(
                code="distilled_negative_mention_trap",
                severity="warning",
                message=(
                    f"Positive prompt uses negative phrasing ({sample_hits}) on a CFG=1.0 distilled model; "
                    "distilled models often render the mentioned object instead of omitting it."
                ),
                deduction=4.0,
                remediation="Rephrase positive prompt to describe what should appear instead of 'no/without ...'.",
            )

    # 10. Chinese-only prompt routed directly to Krea 2 or Anima without English prompt
    is_en_only_engine = pipeline in ("krea2", "krea2_raw", "krea2_pixel", "anima", "anima_turbo")
    en_cjk_count = len(CJK_RE.findall(prompt_en))
    en_ascii_words = len(ASCII_WORD_RE.findall(prompt_en))
    zh_cjk_count = len(CJK_RE.findall(prompt_zh))
    chinese_only = (
        (en_cjk_count >= 2 and en_ascii_words < 2)
        or (not prompt_en.strip() and zh_cjk_count >= 2)
    )
    if is_en_only_engine and chinese_only:
        target_pipe = "moss+krea2" if mode in ("concept", "style") else "moss"
        add_issue(
            code="chinese_prompt_on_en_engine",
            severity="warning",
            message=(
                f"Chinese-only prompt routed directly to English-track pipeline '{pipeline}' "
                "without an English prompt."
            ),
            deduction=8.0,
            remediation=f"Switch pipeline to '{target_pipe}' or supply an English prompt.",
            fix_action=_make_fix(
                fix_id="fix_switch_chinese_pipeline",
                issue_code="chinese_prompt_on_en_engine",
                severity="warning",
                label_zh=f"切换至支持中文语义的 {target_pipe} 管线",
                label_en=f"Switch pipeline to {target_pipe} for Chinese prompts",
                op="switch_pipeline",
                params={"pipeline": target_pipe},
            ),
        )

    # 11. Anima underscore tags hygiene (advisory)
    if is_anima and ANIMA_UNDERSCORE_TAG_RE.search(prompt_en):
        add_issue(
            code="anima_underscore_tags",
            severity="warning",
            message="Anima prompt contains raw underscore Danbooru tags (e.g. 'long_hair'); spaces perform better.",
            deduction=2.0,
            remediation="Replace underscores in tags with spaces.",
        )

    score = round(score, 1)
    if fatal_issues:
        score = min(score, 79.9)
        passed = False
        grade = "C"
    else:
        passed = score >= 80.0
        grade = "S" if score >= 95.0 else ("A" if score >= 90.0 else ("B" if score >= 80.0 else "C"))

    return {
        "passed": passed,
        "score": score,
        "grade": grade,
        "warnings": warnings,
        "fatal_issues": fatal_issues,
        "remediations": remediations,
        "fix_actions": fix_actions,
    }


# Alias matching QA_SPEC.md terminology
lint_recipe = lint_recipe_before_render


def apply_qa_fix(recipe: dict[str, Any], fix_action: dict[str, Any]) -> dict[str, Any]:
    """Pure, idempotent recipe patcher supporting all 12 standard V2.1 ops and dot-style aliases."""
    if not isinstance(fix_action, dict):
        raise ValueError("fix_action must be a dict")
    op = str(fix_action.get("op") or "").strip()
    if op not in ALLOWED_FIX_OPS:
        raise ValueError(f"Disallowed or unknown fix_action op: {op!r}")
    params = dict(fix_action.get("params") or {})
    out = copy.deepcopy(recipe)

    if op == "set_cfg":
        out["cfg"] = float(params.get("cfg", 1.0))

    elif op == "align_dims_16":
        if "width" in params and params["width"] is not None:
            out["width"] = _align_16(int(params["width"]))
        elif out.get("width") is not None:
            out["width"] = _align_16(int(out["width"]))
        if "height" in params and params["height"] is not None:
            out["height"] = _align_16(int(params["height"]))
        elif out.get("height") is not None:
            out["height"] = _align_16(int(out["height"]))

    elif op == "set_grounding_zero":
        out["grounding_px"] = 0

    elif op in ("auto_balance_loras", "loras.autoBalance", "loras.removeConflict"):
        loras_list = list(out.get("loras") or [])
        remove_id = str(params.get("remove_id") or "").strip().lower()
        remove_pattern = str(params.get("remove_pattern") or "").strip().lower()
        remove_conflict = bool(params.get("remove_conflict", op == "loras.removeConflict"))

        if remove_id or remove_pattern or remove_conflict:
            names = [
                str(x.get("filename") or x.get("name") or x.get("id") or "").lower()
                for x in loras_list
            ]
            has_both_edits = any("identity_edit" in n for n in names) and any("general_edit" in n for n in names)
            filtered: list[dict[str, Any]] = []
            for item in loras_list:
                hay = " ".join(str(item.get(k) or "") for k in ("id", "name", "filename")).lower()
                if remove_id and remove_id in hay:
                    continue
                if remove_pattern and remove_pattern in hay:
                    continue
                if remove_conflict and has_both_edits and "general_edit" in hay:
                    continue
                filtered.append(item)
            loras_list = filtered

        # Balance strengths per family when exceeding target_total (idempotent: never scales up)
        if op != "loras.removeConflict" and ("target_total" in params or not (remove_id or remove_pattern or remove_conflict)):
            target_total = float(params.get("target_total", 1.35))
            target_family = str(params.get("family") or "").strip().lower() or None
            default_fam = _default_family_from_pipeline(str(out.get("pipeline") or "krea2"))

            groups: dict[str, list[dict[str, Any]]] = {}
            for item in loras_list:
                if item.get("enabled") is False or _is_distill_lora(item):
                    continue
                fam = _infer_lora_family(item, default_fam)
                if target_family and fam != target_family:
                    continue
                groups.setdefault(fam, []).append(item)

            for fam, items in groups.items():
                cur_total = sum(max(0.0, float(x.get("strength", 0.85))) for x in items)
                if cur_total > target_total + 1e-6:
                    scale = target_total / cur_total
                    for x in items:
                        orig = max(0.0, float(x.get("strength", 0.85)))
                        x["strength"] = round(orig * scale, 3)

        out["loras"] = loras_list

    elif op in ("remove_conflicting_blocks", "prompt.stripConflict"):
        to_remove = {str(b).strip() for b in (params.get("remove_blocks") or []) if str(b).strip()}
        for key in ("visual_blocks", "blocks"):
            if isinstance(out.get(key), list):
                out[key] = [b for b in out[key] if str(b).strip() not in to_remove]
        if params.get("clean_underscores") and isinstance(out.get("prompt"), str):
            out["prompt"] = ANIMA_UNDERSCORE_TAG_RE.sub(lambda m: m.group(0).replace("_", " "), out["prompt"])

    elif op in ("switch_pipeline", "pipeline.switch"):
        if "pipeline" in params and params["pipeline"]:
            out["pipeline"] = str(params["pipeline"])
        if "full_image_polish" in params:
            out["full_image_polish"] = bool(params["full_image_polish"])

    elif op in ("vary_seed", "seed.reroll"):
        if "seed" in params and params["seed"] is not None:
            out["seed"] = int(params["seed"])
        else:
            delta = int(params.get("seed_delta", 1))
            out["seed"] = int(out.get("seed", 42)) + delta

    elif op == "lower_lora_strength":
        loras_list = list(out.get("loras") or [])
        target_id = str(params.get("lora_id") or params.get("filename") or "").strip().lower()
        max_strength = params.get("target_strength", params.get("max_strength", 0.75))
        cap = float(max_strength)
        for item in loras_list:
            if _is_distill_lora(item):
                continue
            hay = " ".join(str(item.get(k) or "") for k in ("id", "name", "filename")).lower()
            if target_id and target_id not in hay:
                continue
            cur = float(item.get("strength", 0.85))
            item["strength"] = round(min(cur, cap), 3)
        out["loras"] = loras_list

    elif op == "enable_dual_pass":
        out["full_image_polish"] = True
        if str(out.get("pipeline") or "krea2").lower() == "krea2":
            out["pipeline"] = str(params.get("pipeline") or "krea2+zimage")
        out["polish_denoise"] = float(params.get("polish_denoise", 0.25))

    elif op in ("re_quantize_palette", "pixel.requantize", "pixel.regrid"):
        out["max_colors"] = int(params.get("max_colors", out.get("max_colors", 32)))
        out["re_quantize"] = True
        if "target_size" in params and params["target_size"] is not None:
            out["pixel_grid"] = int(params["target_size"])
        if "strip_orphans" in params:
            out["strip_orphans"] = bool(params["strip_orphans"])

    elif op in ("toggle_color_match", "upscale.applyMklMatch"):
        out["color_match"] = bool(params.get("enabled", True))
        out["color_match_strength"] = float(params.get("strength", 0.70))

    elif op == "lower_usdu_denoise":
        target_d = float(params.get("denoise", 0.25))
        cur_d = float(out.get("denoise", target_d))
        out["denoise"] = round(min(cur_d, target_d), 3)

    elif op in ("redo_ui_part", "ui.redoPart"):
        if params.get("artifact_id"):
            out["ui_from"] = str(params["artifact_id"])
        parts = [str(p).strip() for p in (params.get("parts") or []) if str(p).strip()]
        if parts:
            out["ui_parts"] = parts

    elif op in ("feather_mask", "inpaint.featherMask"):
        out["mask_feather_px"] = int(params.get("feather_px", 6))
        if "denoise" in params and params["denoise"] is not None:
            cur_d = float(out.get("denoise", float(params["denoise"])))
            out["denoise"] = round(min(cur_d, float(params["denoise"])), 3)

    elif op in ("enable_tiled_vae", "upscale.enableTiledVae"):
        out["tiled_vae"] = True
        out["tile_size"] = int(params.get("tile_size", 512))
        out["tile_overlap"] = int(params.get("overlap", 64))
        if "mkl_strength" in params:
            out["color_match"] = True
            out["color_match_strength"] = float(params["mkl_strength"])

    elif op == "recipe.patch":
        safe_keys = {
            "cfg",
            "width",
            "height",
            "steps",
            "denoise",
            "grounding_px",
            "seed",
            "pipeline",
            "max_colors",
            "pixel_grid",
            "tiled_vae",
            "color_match",
            "color_match_strength",
            "full_image_polish",
        }
        for k, v in params.items():
            if k in safe_keys:
                out[k] = v

    return out
