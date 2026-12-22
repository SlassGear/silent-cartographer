"""397-style bilingual catalog, layered prompt compiler, and conflict detector."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent / "data"
STYLES_FILE = DATA_DIR / "styles_397.json"

DEFAULT_NEGATIVE_EN = (
    "score_1, score_2, score_3, worst quality, low quality, bad anatomy, bad hands, "
    "extra fingers, deformed body, blurry, low resolution, poorly drawn face, watermark, text artifacts"
)
DEFAULT_NEGATIVE_ZH = (
    "低质量, 模糊, 畸形肢体, 多余手指, 面部崩坏, 水印, 乱码, 画面裁切, 塑料感, 色彩失真"
)


class StyleCatalog:
    def __init__(self, path: Path = STYLES_FILE) -> None:
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.styles: list[dict[str, Any]] = raw["styles"]
        self._by_id: dict[str, dict[str, Any]] = {s["id"]: s for s in self.styles}

    def count(self) -> int:
        return len(self.styles)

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

    def search(self, query: str = "", category: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        q = query.strip().lower()
        out = []
        for s in self.styles:
            if category and s["category"] != category:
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
                    " ".join(s.get("tags", [])),
                ]).lower()
                if q not in hay:
                    continue
            out.append(s)
            if len(out) >= limit:
                break
        return out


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
) -> dict[str, Any]:
    """Compile bilingual positive/negative prompts, inject trigger words, and flag conflicts."""
    cat = catalog or StyleCatalog()
    style = cat.get(style_id)
    loras = loras or []
    warnings: list[dict[str, str]] = []

    if style_id and style is None:
        warnings.append({"level": "error", "code": "unknown_style", "message": f"Unknown style_id '{style_id}'"})

    # Collect LoRA trigger words
    triggers: list[str] = []
    lora_names: list[str] = []
    for item in loras:
        name = str(item.get("name") or item.get("filename") or "")
        if name:
            lora_names.append(name.lower())
        trig = str(item.get("trigger_word") or "").strip()
        if trig and trig not in triggers:
            triggers.append(trig)

    if nsfw and "moss" in pipeline and "moss_xvstyle" not in triggers:
        triggers.append("moss_xvstyle")

    # Build English track (for Krea 2 / Style / Pixel / Edit)
    en_parts = []
    if triggers:
        en_parts.append(", ".join(triggers))
    if style:
        en_parts.append(style["prompt_en"])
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
    zh_parts = []
    if triggers:
        zh_parts.append(", ".join(triggers))
    if style:
        zh_parts.append(style["prompt_zh"])
    if zh_base:
        zh_parts.append(zh_base)
    compiled_zh = "，".join(p for p in zh_parts if p)

    # Negative prompt
    neg_en = negative_prompt.strip() if negative_prompt is not None else (
        style["negative_hint"] if style else DEFAULT_NEGATIVE_EN
    )
    neg_zh = negative_prompt.strip() if negative_prompt is not None else DEFAULT_NEGATIVE_ZH

    # Conflict & guardrails check
    has_id_v2 = any("identity_edit_v2" in n for n in lora_names)
    has_gen_v2 = any("general_edit_v2" in n for n in lora_names)
    if has_id_v2 and has_gen_v2:
        warnings.append({
            "level": "error",
            "code": "mutually_exclusive_edit_loras",
            "message": "Do not load krea2_identity_edit_v2 and krea2_general_edit_v2 together at full strength (shared lineage conflict).",
        })

    if "krea2" in pipeline and cfg is not None and cfg > 1.5 and "raw" not in pipeline:
        warnings.append({
            "level": "warning",
            "code": "krea2_turbo_high_cfg",
            "message": f"Krea 2 Turbo is CFG-distilled; recommended CFG is 1.0 (got {cfg}).",
        })

    if mode == "sheet" and grounding_px is not None and grounding_px > 0:
        warnings.append({
            "level": "warning",
            "code": "sheet_grounding_nonzero",
            "message": "Character turnaround sheet works best with grounding_px=0 to prevent copying source background.",
        })

    if (width * height) / 1_000_000 >= 4.0:
        warnings.append({
            "level": "info",
            "code": "auto_tiled_vae",
            "message": f"Output {width}x{height} >= 4 MP; Tiled VAE (512px / 64px overlap) will be enabled automatically for 12GB VRAM safety.",
        })

    if nsfw and pipeline == "zimage":
        warnings.append({
            "level": "warning",
            "code": "zimage_nsfw_filter",
            "message": "Z-Image-Base alone filters NSFW heavily; switch to 'krea2' (Heretic) or 'krea2+zimage' (NSFW base + Z-Image face refine).",
        })

    return {
        "prompt_en": compiled_en,
        "prompt_zh": compiled_zh,
        "negative_en": neg_en,
        "negative_zh": neg_zh,
        "triggers": triggers,
        "style": style,
        "warnings": warnings,
        "has_errors": any(w["level"] == "error" for w in warnings),
    }
