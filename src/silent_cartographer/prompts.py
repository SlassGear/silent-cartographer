"""397-style bilingual catalog, 48-preset catalog, 5-rail visual blocks, layered prompt compiler, and conflict detector."""

from __future__ import annotations

import copy
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent / "data"
STYLES_FILE = DATA_DIR / "styles_397.json"
PRESETS_FILE = DATA_DIR / "presets_v2.json"
VISUAL_BLOCKS_FILE = DATA_DIR / "visual_blocks.json"

DEFAULT_NEGATIVE_EN = (
    "score_1, score_2, score_3, worst quality, low quality, bad anatomy, bad hands, "
    "extra fingers, deformed body, blurry, low resolution, poorly drawn face, watermark, text artifacts"
)
DEFAULT_NEGATIVE_ZH = (
    "低质量, 模糊, 畸形肢体, 多余手指, 面部崩坏, 水印, 乱码, 画面裁切, 塑料感, 色彩失真"
)
DEFAULT_NEGATIVE_ANIMA = (
    "score_1, score_2, score_3, worst quality, low quality, bad anatomy, bad hands, "
    "extra fingers, missing fingers, deformed, blurry, watermark, artist name, signature, text, jpeg artifacts"
)

CANONICAL_MOODS: tuple[str, ...] = (
    "warm-gold",
    "neon-cyber",
    "mist-ink",
    "clear-pastel",
    "dark-gothic",
    "epic-cinema",
    "cozy-craft",
    "retro-pixel",
)

_ANIMA_SCORE_RE = re.compile(r"^score_\d+(?:_up)?$", re.IGNORECASE)
_ANIMA_UNDERSCORE_TOKEN_RE = re.compile(r"\b[a-zA-Z0-9]+_[a-zA-Z0-9_]+\b")


def _round16(value: int) -> int:
    return max(256, int(round(value / 16) * 16))


def _dedup_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.strip()
        if not key:
            continue
        low = key.lower()
        if low not in seen:
            seen.add(low)
            out.append(key)
    return out


class StyleCatalog:
    def __init__(self, path: Path = STYLES_FILE) -> None:
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.schema_version: int = int(raw.get("schema_version", 1))
        self._moods: list[dict[str, Any]] = list(raw.get("moods") or [])
        self.styles: list[dict[str, Any]] = raw["styles"]
        self._by_id: dict[str, dict[str, Any]] = {s["id"]: s for s in self.styles}

    def count(self) -> int:
        return len(self.styles)

    def moods(self) -> list[dict[str, Any]]:
        if self._moods:
            return list(self._moods)
        return [{"id": m, "label_zh": m, "label_en": m} for m in CANONICAL_MOODS]

    def categories(self) -> list[dict[str, Any]]:
        seen: dict[str, dict[str, Any]] = {}
        for s in self.styles:
            cid = s["category"]
            if cid not in seen:
                seen[cid] = {
                    "id": cid,
                    "label_zh": s["category_zh"],
                    "label_en": s["category_en"],
                    "count": 0,
                }
            seen[cid]["count"] += 1
        return list(seen.values())

    def get(self, style_id: str | None) -> dict[str, Any] | None:
        if not style_id:
            return None
        return self._by_id.get(style_id)

    def featured(self, category: str | None = None) -> list[dict[str, Any]]:
        items = [
            s for s in self.styles
            if s.get("featured_rank") is not None and (not category or s["category"] == category)
        ]
        items.sort(key=lambda s: (s["category"], int(s["featured_rank"]), int(s["index"])))
        return items

    def search(
        self,
        query: str = "",
        category: str | None = None,
        limit: int = 50,
        *,
        mood: str | None = None,
        engine: str | None = None,
        featured_only: bool = False,
    ) -> list[dict[str, Any]]:
        q = query.strip().lower()
        mood_norm = mood.strip().lower() if mood else None
        engine_norm = engine.strip().lower() if engine else None
        out: list[dict[str, Any]] = []
        for s in self.styles:
            if category and s["category"] != category:
                continue
            if featured_only and s.get("featured_rank") is None:
                continue
            if mood_norm and mood_norm not in [m.lower() for m in s.get("mood_tags", [])]:
                continue
            if engine_norm:
                compat = [e.lower() for e in s.get("compatible_engines", [])]
                rec = str(s.get("recommended_pipeline", "")).lower()
                if engine_norm != rec and engine_norm not in compat and not any(engine_norm in e for e in compat):
                    continue
            if q:
                hay = " ".join([
                    s["id"],
                    s["label_zh"],
                    s["label_en"],
                    s["category_zh"],
                    s["category_en"],
                    s["prompt_en"],
                    s["prompt_zh"],
                    s.get("example_subject_en", ""),
                    s.get("example_subject_zh", ""),
                    " ".join(s.get("tags", [])),
                    " ".join(s.get("mood_tags", [])),
                ]).lower()
                if q not in hay:
                    continue
            out.append(s)
            if len(out) >= limit:
                break
        return out


class PresetCatalog:
    def __init__(self, path: Path = PRESETS_FILE) -> None:
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.schema_version: int = int(raw.get("schema_version", 2))
        self.aliases: dict[str, str] = dict(raw.get("aliases") or {})
        self._categories: list[dict[str, Any]] = list(raw.get("categories") or [])
        self._moods: list[dict[str, Any]] = list(raw.get("moods") or [])
        self.presets: list[dict[str, Any]] = list(raw.get("presets") or [])
        self.opt_in_packs: dict[str, Any] = dict(raw.get("opt_in_packs") or {})
        self._by_id: dict[str, dict[str, Any]] = {p["id"]: p for p in self.presets}

    def count(self) -> int:
        return len(self.presets)

    def categories(self) -> list[dict[str, Any]]:
        counts = Counter(p["category"] for p in self.presets)
        out = []
        for cat in self._categories:
            item = dict(cat)
            item["count"] = counts.get(cat["id"], 0)
            out.append(item)
        return out

    def moods(self) -> list[dict[str, Any]]:
        return list(self._moods)

    def list(
        self,
        category: str | None = None,
        mood: str | None = None,
        engine: str | None = None,
        mode: str | None = None,
    ) -> list[dict[str, Any]]:
        mood_norm = mood.strip().lower() if mood else None
        engine_norm = engine.strip().lower() if engine else None
        mode_norm = mode.strip().lower() if mode else None
        out: list[dict[str, Any]] = []
        for p in self.presets:
            if category and p["category"] != category:
                continue
            if mood_norm and mood_norm not in [m.lower() for m in p.get("mood_tags", [])]:
                continue
            if engine_norm:
                eng = str(p.get("engine", "")).lower()
                pipe = str(p.get("pipeline", "")).lower()
                if engine_norm != eng and engine_norm not in pipe:
                    continue
            if mode_norm and str(p.get("mode", "")).lower() != mode_norm:
                continue
            out.append(p)
        return out

    def get(self, preset_id: str | None) -> dict[str, Any] | None:
        if not preset_id:
            return None
        key = preset_id.strip()
        if key in self._by_id:
            return self._by_id[key]
        if key in self.aliases:
            target = self.aliases[key].split("@", 1)[0]
            return self._by_id.get(target)
        return None

    def resolve(self, preset_ref: str | None) -> dict[str, Any] | None:
        """Resolve 'preset_id', 'preset_id@variant', or legacy alias cleanly without field loss."""
        if not preset_ref:
            return None
        raw_ref = preset_ref.strip()
        if not raw_ref:
            return None

        # Follow alias chain (with loop guard)
        seen_aliases: set[str] = set()
        ref = raw_ref
        while ref in self.aliases and ref not in seen_aliases:
            seen_aliases.add(ref)
            ref = self.aliases[ref]

        base_part, sep, var_part = ref.partition("@")
        if base_part in self.aliases and base_part not in seen_aliases:
            alias_target = self.aliases[base_part]
            alias_base, alias_sep, alias_var = alias_target.partition("@")
            base_part = alias_base
            if not sep and alias_sep:
                var_part = alias_var
                sep = "@"

        base = self._by_id.get(base_part)
        if base is None:
            return None

        variants = base.get("variants") or []
        chosen_variant: dict[str, Any] | None = None
        if sep and var_part:
            for v in variants:
                if v.get("id") == var_part:
                    chosen_variant = v
                    break
            if chosen_variant is None:
                return None
        else:
            for v in variants:
                if v.get("is_default"):
                    chosen_variant = v
                    break
            if chosen_variant is None and variants:
                chosen_variant = variants[0]

        merged = copy.deepcopy(base)
        if chosen_variant:
            overrides = chosen_variant.get("overrides") or {}
            for k, val in overrides.items():
                merged[k] = copy.deepcopy(val)
            merged["variant_id"] = chosen_variant["id"]
            merged["variant_label_zh"] = chosen_variant.get("label_zh", chosen_variant["id"])
            merged["variant_label_en"] = chosen_variant.get("label_en", chosen_variant["id"])
            merged["resolved_ref"] = f"{base['id']}@{chosen_variant['id']}"
        else:
            merged["variant_id"] = "default"
            merged["variant_label_zh"] = "默认推荐"
            merged["variant_label_en"] = "Default"
            merged["resolved_ref"] = f"{base['id']}@default"
        return merged

    def search(
        self,
        query: str = "",
        category: str | None = None,
        mood: str | None = None,
        engine: str | None = None,
        mode: str | None = None,
        limit: int = 48,
    ) -> list[dict[str, Any]]:
        q = query.strip().lower()
        candidates = self.list(category=category, mood=mood, engine=engine, mode=mode)
        if not q:
            return candidates[:limit]
        out: list[dict[str, Any]] = []
        for p in candidates:
            hay = " ".join([
                p["id"],
                p.get("label_zh", ""),
                p.get("label_en", ""),
                p.get("summary_zh", ""),
                p.get("summary_en", ""),
                p.get("category", ""),
                p.get("style_category", ""),
                p.get("pipeline", ""),
                p.get("prompt_en", ""),
                p.get("prompt_zh", ""),
                " ".join(p.get("mood_tags", [])),
            ]).lower()
            if q in hay:
                out.append(p)
                if len(out) >= limit:
                    break
        return out


class VisualBlockCatalog:
    def __init__(self, path: Path = VISUAL_BLOCKS_FILE) -> None:
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.schema_version: int = int(raw.get("schema_version", 2))
        self._rails: list[dict[str, Any]] = list(raw.get("rails") or [])
        self._rails_by_id: dict[str, dict[str, Any]] = {r["id"]: r for r in self._rails}
        self.blocks: list[dict[str, Any]] = list(raw.get("blocks") or [])
        self._by_id: dict[str, dict[str, Any]] = {b["id"]: b for b in self.blocks}

    def count(self) -> int:
        return len(self.blocks)

    def rails(self) -> list[dict[str, Any]]:
        counts = Counter(b["rail"] for b in self.blocks)
        out = []
        for rail in self._rails:
            item = dict(rail)
            item["count"] = counts.get(rail["id"], 0)
            out.append(item)
        return out

    def get(self, block_id: str | None) -> dict[str, Any] | None:
        if not block_id:
            return None
        return self._by_id.get(block_id)

    def list(self, rail: str | None = None) -> list[dict[str, Any]]:
        if not rail:
            return list(self.blocks)
        return [b for b in self.blocks if b["rail"] == rail]

    def validate_blocks(
        self,
        block_ids: list[str] | None,
        mode: str = "concept",
        pipeline: str = "moss+krea2",
        loras: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Validate visual block selection and emit structured conflicts + 1-click autofix suggestions."""
        ids = [str(x).strip() for x in (block_ids or []) if str(x).strip()]
        warnings: list[dict[str, Any]] = []
        to_remove: set[str] = set()
        valid_blocks: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        for bid in ids:
            if bid in seen_ids:
                continue
            seen_ids.add(bid)
            blk = self._by_id.get(bid)
            if blk is None:
                to_remove.add(bid)
                warnings.append({
                    "level": "error",
                    "code": "unknown_visual_block",
                    "message": f"Unknown visual block '{bid}'.",
                    "fix_action": {
                        "op": "prompt.stripConflict",
                        "params": {"remove_blocks": [bid]},
                    },
                })
            else:
                valid_blocks.append(blk)

        # Rail max_select enforcement
        by_rail: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for blk in valid_blocks:
            by_rail[blk["rail"]].append(blk)

        for rail_id, selected in by_rail.items():
            rail_meta = self._rails_by_id.get(rail_id)
            max_sel = int(rail_meta["max_select"]) if rail_meta else 2
            if len(selected) > max_sel:
                overflow = [b["id"] for b in selected[max_sel:]]
                to_remove.update(overflow)
                warnings.append({
                    "level": "warning",
                    "code": "visual_block_rail_limit",
                    "message": (
                        f"Rail '{rail_id}' allows at most {max_sel} block(s); "
                        f"got {len(selected)} ({', '.join(b['id'] for b in selected)})."
                    ),
                    "fix_action": {
                        "op": "prompt.stripConflict",
                        "params": {"remove_blocks": overflow},
                    },
                })

        # Pairwise conflict check
        reported_pairs: set[tuple[str, str]] = set()
        valid_id_set = {b["id"] for b in valid_blocks}
        for i, blk in enumerate(valid_blocks):
            conflicts = set(blk.get("conflicts_with") or [])
            for other in valid_blocks[i + 1:]:
                if other["id"] in conflicts or blk["id"] in set(other.get("conflicts_with") or []):
                    pair = tuple(sorted((blk["id"], other["id"])))
                    if pair in reported_pairs:
                        continue
                    reported_pairs.add(pair)
                    # Only add pairwise warning if they aren't merely same-rail max_select=1 already covered
                    if blk["rail"] == other["rail"] and int(self._rails_by_id.get(blk["rail"], {}).get("max_select", 1)) == 1:
                        continue
                    to_remove.add(other["id"])
                    warnings.append({
                        "level": "warning",
                        "code": "visual_block_conflict",
                        "message": f"Visual blocks '{blk['id']}' and '{other['id']}' conflict aesthetically.",
                        "fix_action": {
                            "op": "prompt.stripConflict",
                            "params": {"remove_blocks": [other["id"]]},
                        },
                    })

        # Mode & pipeline compatibility check
        is_pixel_pipe = mode == "pixel" or "pixel" in pipeline.lower()
        has_pixel_lora = any(
            "pixel" in str(item.get("filename") or item.get("name") or item.get("id") or "").lower()
            for item in (loras or [])
        )
        effective_modes = {mode}
        if is_pixel_pipe or has_pixel_lora:
            effective_modes.add("pixel")

        for blk in valid_blocks:
            incompat = set(blk.get("incompatible_modes") or [])
            # Also support mode strings listed inside conflicts_with if any caller passes custom blocks
            for c in blk.get("conflicts_with") or []:
                if c not in self._by_id:
                    incompat.add(c.replace("mode:", ""))
            hit_modes = sorted(effective_modes & incompat)
            if hit_modes:
                to_remove.add(blk["id"])
                warnings.append({
                    "level": "warning",
                    "code": "visual_block_conflict",
                    "message": (
                        f"Visual block '{blk['id']}' ({blk['label_en']}) conflicts with mode/pipeline "
                        f"({', '.join(hit_modes)})."
                    ),
                    "fix_action": {
                        "op": "prompt.stripConflict",
                        "params": {"remove_blocks": [blk["id"]]},
                    },
                })

        autofix_blocks = [bid for bid in ids if bid in valid_id_set and bid not in to_remove]
        has_errors = any(w["level"] == "error" for w in warnings)
        return {
            "valid": len(warnings) == 0,
            "has_errors": has_errors,
            "warnings": warnings,
            "autofix_blocks": autofix_blocks,
        }


def _load_preset_aliases() -> dict[str, str]:
    try:
        raw = json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
        return dict(raw.get("aliases") or {})
    except Exception:
        return {}


PRESET_ID_ALIASES: dict[str, str] = _load_preset_aliases()


def resolve_preset_variant(
    preset_ref: str,
    catalog: PresetCatalog | None = None,
) -> dict[str, Any] | None:
    """Resolve 'preset_id@variant' or alias cleanly using PresetCatalog."""
    cat = catalog or PresetCatalog()
    return cat.resolve(preset_ref)


def _normalize_anima_token(raw_token: str) -> str:
    token = raw_token.strip().lower()
    if not token:
        return ""
    if token.startswith("@"):
        # Preserve artist tag format: @artist_name
        return re.sub(r"\s+", "_", token)
    if _ANIMA_SCORE_RE.match(token):
        # Preserve Danbooru score tags: score_9, score_8_up, etc.
        return token
    # Convert general Danbooru underscores to spaces
    parts = token.split()
    cleaned_parts = []
    for part in parts:
        if part.startswith("@") or _ANIMA_SCORE_RE.match(part):
            cleaned_parts.append(part)
        else:
            cleaned_parts.append(re.sub(r"_+", " ", part).strip())
    return re.sub(r"\s+", " ", " ".join(p for p in cleaned_parts if p)).strip()


def format_anima_prompt(
    prompt: str,
    style: dict[str, Any] | None = None,
    blocks: list[dict[str, Any]] | None = None,
    artists: list[str] | None = None,
    quality_prefix: bool = True,
) -> str:
    """Format prompt for Anima using lowercase space-separated Danbooru syntax (preserving score_X and @artist)."""
    tokens: list[str] = []

    if quality_prefix:
        tokens.extend(["masterpiece", "best quality", "score_9", "score_8_up", "score_7_up"])

    for artist in artists or []:
        a = str(artist).strip()
        if not a:
            continue
        if not a.startswith("@"):
            a = f"@{a}"
        tokens.append(_normalize_anima_token(a))

    def _split_and_add(text: str) -> None:
        if not text:
            return
        for chunk in re.split(r"[,，\n]+", text):
            norm = _normalize_anima_token(chunk)
            if norm:
                tokens.append(norm)

    _split_and_add(prompt)

    if style:
        style_src = style.get("anima_tags") or style.get("prompt_en") or ""
        _split_and_add(str(style_src))

    for blk in blocks or []:
        blk_src = blk.get("anima_tags") or blk.get("prompt_en") or ""
        _split_and_add(str(blk_src))

    return ", ".join(_dedup_preserve(tokens))


def _infer_lora_family(item: dict[str, Any], pipeline: str) -> str:
    explicit = str(item.get("family") or "").strip().lower()
    if explicit in {"krea2", "moss", "zimage", "anima"}:
        return explicit
    fname = str(item.get("filename") or item.get("name") or item.get("id") or "").lower()
    if "anima" in fname:
        return "anima"
    if "moss" in fname:
        return "moss"
    if "zimage" in fname or "zit_" in fname or "_zit_" in fname:
        return "zimage"
    if "krea2" in fname or "k2_" in fname or "k2-" in fname:
        return "krea2"
    pipe_low = pipeline.lower()
    if pipe_low == "anima":
        return "anima"
    if pipe_low == "moss" or pipe_low == "moss_edit" or pipe_low == "moss_depth":
        return "moss"
    if pipe_low.startswith("zimage") and "+" not in pipe_low:
        return "zimage"
    if "krea2" in pipe_low and "+" not in pipe_low:
        return "krea2"
    return "shared"


def _has_raw_anima_underscores(text: str) -> bool:
    for match in _ANIMA_UNDERSCORE_TOKEN_RE.finditer(text or ""):
        start = match.start()
        tok = match.group(0)
        if start > 0 and text[start - 1] == "@":
            continue
        if _ANIMA_SCORE_RE.match(tok):
            continue
        return True
    return False


def compile_prompt_spec(
    *,
    prompt: str,
    prompt_zh: str | None = None,
    negative_prompt: str | None = None,
    style_id: str | None = None,
    loras: list[dict[str, Any]] | None = None,
    mode: str = "concept",
    pipeline: str = "moss+krea2",
    nsfw: bool = False,
    cfg: float | None = None,
    width: int = 1024,
    height: int = 1024,
    grounding_px: int | None = None,
    catalog: StyleCatalog | None = None,
    sheet_notes: str = "",
    preset_id: str | None = None,
    visual_blocks: list[str] | None = None,
    artists: list[str] | None = None,
    anima_tags: list[str] | None = None,
    preset_catalog: PresetCatalog | None = None,
    block_catalog: VisualBlockCatalog | None = None,
) -> dict[str, Any]:
    """Compile bilingual + Anima positive/negative prompts, isolate dual-pass triggers, and flag conflicts."""
    cat = catalog or StyleCatalog()
    loras = list(loras or [])
    warnings: list[dict[str, Any]] = []

    # Optional preset resolution
    preset: dict[str, Any] | None = None
    if preset_id:
        pcat = preset_catalog or PresetCatalog()
        preset = pcat.resolve(preset_id)
        if preset is None:
            warnings.append({
                "level": "error",
                "code": "unknown_preset",
                "message": f"Unknown preset_id '{preset_id}'",
                "fix_action": {"op": "prompt.stripConflict", "params": {"clear_preset": True}},
            })
        else:
            if not style_id and preset.get("style_id"):
                style_id = preset["style_id"]
            if visual_blocks is None and preset.get("default_blocks"):
                visual_blocks = list(preset["default_blocks"])

    style = cat.get(style_id)
    if style_id and style is None:
        warnings.append({
            "level": "error",
            "code": "unknown_style",
            "message": f"Unknown style_id '{style_id}'",
            "fix_action": {"op": "prompt.stripConflict", "params": {"clear_style": True}},
        })

    # Optional visual blocks resolution & validation
    resolved_blocks: list[dict[str, Any]] = []
    if visual_blocks:
        bcat = block_catalog or VisualBlockCatalog()
        validation = bcat.validate_blocks(visual_blocks, mode=mode, pipeline=pipeline, loras=loras)
        warnings.extend(validation["warnings"])
        seen_b: set[str] = set()
        for bid in visual_blocks:
            if bid in seen_b:
                continue
            seen_b.add(bid)
            blk = bcat.get(bid)
            if blk is not None:
                resolved_blocks.append(blk)

    # Collect LoRA triggers with strict dual-pass family isolation
    triggers: list[str] = []
    triggers_by_family: dict[str, list[str]] = {
        "krea2": [],
        "moss": [],
        "zimage": [],
        "anima": [],
        "shared": [],
    }
    lora_names: list[str] = []
    family_strength_sum: dict[str, float] = defaultdict(float)

    for item in loras:
        name = str(item.get("name") or item.get("filename") or item.get("id") or "")
        if name:
            lora_names.append(name.lower())
        fam = _infer_lora_family(item, pipeline)
        strength_val = item.get("strength", item.get("recommended_strength", 1.0))
        try:
            strength_f = float(strength_val)
        except (TypeError, ValueError):
            strength_f = 1.0
        if fam in {"krea2", "moss", "zimage", "anima"} and strength_f > 0:
            family_strength_sum[fam] += strength_f

        trig = str(item.get("trigger_word") or "").strip()
        if trig:
            if trig not in triggers:
                triggers.append(trig)
            if trig not in triggers_by_family[fam]:
                triggers_by_family[fam].append(trig)

    if nsfw and "moss" in pipeline:
        if "moss_xvstyle" not in triggers:
            triggers.append("moss_xvstyle")
        if "moss_xvstyle" not in triggers_by_family["moss"]:
            triggers_by_family["moss"].append("moss_xvstyle")

    # Determine isolated triggers per track
    pipe_low = pipeline.lower()
    en_triggers: list[str] = []
    en_triggers.extend(triggers_by_family["krea2"])
    en_triggers.extend(triggers_by_family["shared"])
    if "zimage" in pipe_low and "krea2" not in pipe_low:
        en_triggers.extend(triggers_by_family["zimage"])
    en_triggers = _dedup_preserve(en_triggers)

    zh_triggers: list[str] = []
    zh_triggers.extend(triggers_by_family["moss"])
    if "zimage" in pipe_low:
        zh_triggers.extend(triggers_by_family["zimage"])
    if "moss" not in pipe_low and "zimage" not in pipe_low:
        zh_triggers.extend(triggers_by_family["krea2"])
    zh_triggers.extend(triggers_by_family["shared"])
    zh_triggers = _dedup_preserve(zh_triggers)

    anima_triggers = _dedup_preserve(triggers_by_family["anima"] + triggers_by_family["shared"])

    # Build English track (for Krea 2 / Style / Pixel / Edit)
    en_parts: list[str] = []
    if en_triggers:
        en_parts.append(", ".join(en_triggers))
    if style:
        en_parts.append(style["prompt_en"])
    for blk in resolved_blocks:
        if blk.get("prompt_en"):
            en_parts.append(blk["prompt_en"])
    if prompt.strip():
        en_parts.append(prompt.strip())
    if mode == "pixel" and "pixel art" not in " ".join(en_parts).lower():
        en_parts.append("crisp pixel art sprite, clean pixel edges, limited palette, solid neutral background")
    if mode == "sheet" and not prompt.strip():
        en_parts.append(
            "Convert the character in the image to a Character Sheet showing a face close-up, "
            "front full body, side full body and back full body views on pure white background."
        )
        if sheet_notes.strip():
            en_parts.append(sheet_notes.strip())
    compiled_en = ", ".join(p for p in en_parts if p)

    # Build Chinese / primary semantic track (for MOSS-Image & Z-Image)
    zh_base = (prompt_zh or prompt).strip()
    zh_parts: list[str] = []
    if zh_triggers:
        zh_parts.append(", ".join(zh_triggers))
    if style:
        zh_parts.append(style["prompt_zh"])
    for blk in resolved_blocks:
        if blk.get("prompt_zh"):
            zh_parts.append(blk["prompt_zh"])
    if zh_base:
        zh_parts.append(zh_base)
    compiled_zh = "，".join(p for p in zh_parts if p)

    # Build Anima Danbooru-normalized track
    anima_seed_parts: list[str] = []
    if anima_triggers:
        anima_seed_parts.extend(anima_triggers)
    if prompt.strip():
        anima_seed_parts.append(prompt.strip())
    if anima_tags:
        anima_seed_parts.extend(str(t).strip() for t in anima_tags if str(t).strip())
    compiled_anima = format_anima_prompt(
        ", ".join(anima_seed_parts),
        style=style,
        blocks=resolved_blocks,
        artists=artists,
        quality_prefix=True,
    )

    # Negative prompts
    neg_en = negative_prompt.strip() if negative_prompt is not None else (
        style["negative_hint"] if style else DEFAULT_NEGATIVE_EN
    )
    neg_zh = negative_prompt.strip() if negative_prompt is not None else DEFAULT_NEGATIVE_ZH
    neg_anima = negative_prompt.strip() if negative_prompt is not None else DEFAULT_NEGATIVE_ANIMA

    # Conflict & guardrails check
    has_id_v2 = any("identity_edit_v2" in n for n in lora_names)
    has_gen_v2 = any("general_edit_v2" in n for n in lora_names)
    if has_id_v2 and has_gen_v2:
        warnings.append({
            "level": "error",
            "code": "mutually_exclusive_edit_loras",
            "message": "Do not load krea2_identity_edit_v2 and krea2_general_edit_v2 together at full strength (shared lineage conflict).",
            "fix_action": {
                "op": "loras.removeConflict",
                "params": {"remove_pattern": "general_edit_v2"},
            },
        })

    # Anima guardrails: CFG & 16px resolution alignment & raw underscore tags
    if "anima" in pipe_low:
        is_anima_turbo = any("anima_turbo" in n or "anima-turbo" in n for n in lora_names)
        if cfg is not None:
            if is_anima_turbo and cfg > 1.5:
                warnings.append({
                    "level": "error",
                    "code": "anima_high_cfg",
                    "message": f"Anima Turbo mode requires CFG <= 1.5 (recommended 1.0, got {cfg}).",
                    "fix_action": {"op": "recipe.patch", "params": {"cfg": 1.0}},
                })
            elif not is_anima_turbo and cfg > 5.0:
                warnings.append({
                    "level": "error",
                    "code": "anima_high_cfg",
                    "message": f"Anima precision mode requires CFG <= 5.0 (recommended 4.5, got {cfg}).",
                    "fix_action": {"op": "recipe.patch", "params": {"cfg": 4.5}},
                })
        if width % 16 != 0 or height % 16 != 0:
            aligned_w, aligned_h = _round16(width), _round16(height)
            warnings.append({
                "level": "error",
                "code": "anima_resolution_unaligned",
                "message": f"Anima dimensions must be multiples of 16px (got {width}x{height}; suggest {aligned_w}x{aligned_h}).",
                "fix_action": {"op": "recipe.patch", "params": {"width": aligned_w, "height": aligned_h}},
            })
        if _has_raw_anima_underscores(prompt):
            warnings.append({
                "level": "warning",
                "code": "anima_underscore_tags",
                "message": "Anima prompt contains underscore Danbooru tags (e.g. 'long_hair'); use space-separated tags (auto-normalized in prompt_anima).",
                "fix_action": {"op": "prompt.stripConflict", "params": {"normalize_anima": True}},
            })

    if "krea2" in pipe_low and cfg is not None and cfg > 1.5 and "raw" not in pipe_low:
        warnings.append({
            "level": "warning",
            "code": "krea2_turbo_high_cfg",
            "message": f"Krea 2 Turbo is CFG-distilled; recommended CFG is 1.0 (got {cfg}).",
            "fix_action": {"op": "recipe.patch", "params": {"cfg": 1.0}},
        })

    # Same-family LoRA weight budget > 1.55
    for fam, total_strength in sorted(family_strength_sum.items()):
        if total_strength > 1.55:
            warnings.append({
                "level": "warning",
                "code": "lora_weight_budget_exceeded",
                "message": (
                    f"Combined {fam} LoRA strength {total_strength:.2f} exceeds safe budget 1.55; "
                    "auto-balance to 1.35 to prevent oversaturation or artifacting."
                ),
                "fix_action": {
                    "op": "loras.autoBalance",
                    "params": {"family": fam, "target_total": 1.35},
                },
            })

    if mode == "sheet" and grounding_px is not None and grounding_px > 0:
        warnings.append({
            "level": "warning",
            "code": "sheet_grounding_nonzero",
            "message": "Character turnaround sheet works best with grounding_px=0 to prevent copying source background.",
            "fix_action": {"op": "recipe.patch", "params": {"grounding_px": 0}},
        })

    if (width * height) / 1_000_000 >= 4.0:
        warnings.append({
            "level": "info",
            "code": "auto_tiled_vae",
            "message": f"Output {width}x{height} >= 4 MP; Tiled VAE (512px / 64px overlap) will be enabled automatically for 12GB VRAM safety.",
        })

    if nsfw and pipe_low == "zimage":
        warnings.append({
            "level": "warning",
            "code": "zimage_nsfw_filter",
            "message": "Z-Image-Base alone filters NSFW heavily; switch to 'krea2' (Heretic) or 'krea2+zimage' (NSFW base + Z-Image face refine).",
            "fix_action": {"op": "pipeline.switch", "params": {"pipeline": "krea2+zimage"}},
        })

    return {
        "prompt_en": compiled_en,
        "prompt_zh": compiled_zh,
        "prompt_anima": compiled_anima,
        "negative_en": neg_en,
        "negative_zh": neg_zh,
        "negative_anima": neg_anima,
        "triggers": triggers,
        "triggers_by_family": triggers_by_family,
        "style": style,
        "preset": preset,
        "blocks": resolved_blocks,
        "warnings": warnings,
        "has_errors": any(w["level"] == "error" for w in warnings),
    }
