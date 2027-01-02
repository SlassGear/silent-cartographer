"""Unified ComfyUI API Graph Compiler fusing all 11 Krea 2 / MOSS-Image / Z-Image workflows.

Design invariants verified on BV1JuyWz8EPo (P1-P6) & official Comfy-Org templates:
1. Distinct VAEs (flux2-vae vs ae.safetensors vs qwen_image_vae) -> cross-model stages MUST hand off via pixel space.
2. 12GB VRAM (RTX 4070 SUPER) safety -> multi-stage execution issues ComfyUI `/free` VRAM flush between stages.
3. High-res (>= 4 MP) safety -> automatically uses VAEEncodeTiled / VAEDecodeTiled (tile_size=512, overlap=64).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PIL import Image

from .prompts import StyleCatalog, compile_prompt_spec
from .ui_kit import (
    LOOKS,
    PARTS,
    PIXEL_CELL,
    PIXEL_LORA,
    has_chinese,
    icon_prompt,
    icon_prompt_zh,
    parse_items,
    parse_parts,
    part_prompt,
    reference_colours,
    screen_prompt,
)

ASPECT_PRESETS: dict[str, tuple[int, int]] = {
    "1:1": (1024, 1024),
    "2:3": (832, 1248),
    "3:2": (1248, 832),
    "3:4": (896, 1152),
    "4:3": (1152, 896),
    "9:16": (768, 1376),
    "16:9": (1376, 768),
    "sheet": (2000, 1200),
}

SUPPORTED_MODES = ("concept", "style", "sheet", "edit", "pose", "pixel", "ui", "upscale")

SUPPORTED_PIPELINES: dict[str, list[str]] = {
    "concept": ["moss+krea2", "krea2", "moss", "zimage", "zimage+krea2", "krea2+zimage", "anima"],
    "style": ["krea2_style_ref", "moss+krea2"],
    "sheet": ["krea2_identity_sheet", "krea2_quadview"],
    "edit": ["krea2_edit_v2", "moss_edit", "krea2_inpaint", "anima_inpaint"],
    "pose": ["zimage_pose", "zimage_pose+krea2", "moss_depth", "anima_pose"],
    "pixel": ["krea2_pixel"],
    "ui": ["ui_screen", "ui_kit", "ui_icons"],
    "upscale": ["sr4x_krea2_4k", "krea2_dual_15x", "usdu_4k"],
}

MODE_PIPELINES = SUPPORTED_PIPELINES

ANIMA_DEFAULT_NEGATIVE = (
    "worst quality, low quality, score_1, score_2, score_3, artist name, blurry, jpeg artifacts"
)

ANIMA_LLLITE_MODELS: dict[str, str] = {
    "pose": "anima-lllite-pose-1.safetensors",
    "depth": "anima-lllite-depth-1.safetensors",
    "lineart": "anima-lllite-lineart-1.safetensors",
    "inpaint": "anima-lllite-inpainting-v2.safetensors",
}

_PIPELINE_FAMILIES: dict[str, set[str]] = {
    "krea2": {"krea2"},
    "moss": {"moss"},
    "zimage": {"zimage"},
    "anima": {"anima"},
    "moss+krea2": {"moss", "krea2"},
    "zimage+krea2": {"zimage", "krea2"},
    "krea2+zimage": {"krea2", "zimage"},
    "krea2_style_ref": {"krea2"},
    "krea2_identity_sheet": {"krea2"},
    "krea2_quadview": {"krea2"},
    "krea2_edit_v2": {"krea2"},
    "moss_edit": {"moss"},
    "krea2_inpaint": {"krea2"},
    "anima_inpaint": {"anima"},
    "zimage_pose": {"zimage"},
    "zimage_pose+krea2": {"zimage", "krea2"},
    "moss_depth": {"moss"},
    "anima_pose": {"anima"},
    "krea2_pixel": {"krea2"},
    "sr4x_krea2_4k": {"krea2"},
    "krea2_dual_15x": {"krea2"},
    "usdu_4k": {"krea2"},
}


def _anima_dimensions(width: int, height: int) -> tuple[int, int]:
    """Clamp and round dimensions to multiples of 16 within Anima's [512, 1536] sweet spot."""
    w = min(1536, max(512, int(round(width / 16) * 16)))
    h = min(1536, max(512, int(round(height / 16) * 16)))
    return w, h


def _normalize_family_name(family: Any) -> str:
    """Normalize model family aliases (e.g. 'zimage_turbo' -> 'zimage')."""
    fam = str(family or "").strip().lower()
    if fam in ("zimage_turbo", "z-image", "z_image", "z-image-turbo", "z_image_turbo", "zit"):
        return "zimage"
    if fam in ("krea-2", "krea_2", "krea2_raw", "krea-2-raw"):
        return "krea2"
    if fam in ("moss-image", "moss_image"):
        return "moss"
    if fam in ("anima_turbo", "anima-turbo"):
        return "anima"
    return fam


def _is_anima_turbo_lora(item: dict[str, Any]) -> bool:
    """Detect an Anima Turbo acceleration LoRA by family + filename/name/id."""
    fn = str(item.get("filename") or item.get("name") or item.get("id") or "").lower()
    fam = _normalize_family_name(item.get("family"))
    if fam == "anima":
        return "turbo" in fn
    return "anima" in fn and "turbo" in fn


def _resolve_anima_execution(
    loras: list[dict[str, Any]],
    *,
    fast_8step: bool,
    steps: int | None,
    cfg: float | None,
) -> tuple[list[dict[str, Any]], int, float, str]:
    """Resolve Anima LoRAs (deduping Turbo) and sampling params (steps, cfg, sampler)."""
    anima_loras = _filter_loras_for_family(loras, "anima", strict=True)
    untagged_turbo = [
        item for item in loras
        if not _normalize_family_name(item.get("family")) and _is_anima_turbo_lora(item)
    ]
    if untagged_turbo:
        anima_loras = list(anima_loras) + untagged_turbo

    has_turbo_lora = any(_is_anima_turbo_lora(item) for item in anima_loras)
    use_turbo = bool(fast_8step or has_turbo_lora)

    eff_loras: list[dict[str, Any]] = []
    if use_turbo and not has_turbo_lora:
        eff_loras.append({"filename": "anima-turbo-lora-v0.2.safetensors", "strength": 0.85})
    eff_loras.extend(anima_loras)

    if use_turbo:
        eff_steps = int(steps) if (steps is not None and int(steps) > 0) else 10
        eff_cfg = min(float(cfg if cfg is not None else 1.0), 1.5)
        sampler_name = "euler"
    else:
        eff_steps = int(steps) if (steps is not None and int(steps) > 0) else 32
        eff_cfg = min(float(cfg if cfg is not None else 4.5), 5.0)
        sampler_name = "er_sde"

    return eff_loras, eff_steps, eff_cfg, sampler_name


def _filter_loras_for_family(
    loras: list[dict[str, Any]],
    family: str,
    *,
    strict: bool = False,
) -> list[dict[str, Any]]:
    """Filter LoRAs to a stage's model family. Legacy untagged LoRAs pass when strict=False."""
    target = _normalize_family_name(family)
    out: list[dict[str, Any]] = []
    for item in loras:
        fam = _normalize_family_name(item.get("family"))
        if strict:
            if fam == target:
                out.append(item)
        else:
            if not fam or fam == target:
                out.append(item)
    return out


def resolve_auto_pipeline(
    mode: str,
    requested_pipeline: str | None,
    loras: list[dict[str, Any]] | None,
) -> tuple[str, str | None]:
    """Automatically route or bridge pipelines when loaded LoRAs belong to another model family."""
    valid = SUPPORTED_PIPELINES.get(mode)
    if not valid:
        raise ValueError(f"Unsupported mode '{mode}'. Choose from {SUPPORTED_MODES}")
    pipeline = requested_pipeline or valid[0]
    families = {
        _normalize_family_name(item.get("family"))
        for item in (loras or [])
        if _normalize_family_name(item.get("family")) in ("krea2", "moss", "zimage", "anima")
    }
    if not families:
        return pipeline, None
    supported = _PIPELINE_FAMILIES.get(pipeline, set())
    if families.issubset(supported):
        return pipeline, None

    if mode == "concept":
        if "anima" in families:
            extra = families - {"anima"}
            suffix = f" (non-Anima LoRAs skipped: {', '.join(sorted(extra))})" if extra else ""
            return "anima", f"Auto-routed pipeline '{pipeline}' -> 'anima' for loaded Anima LoRA(s){suffix}."
        if families == {"moss", "krea2"}:
            return "moss+krea2", f"Auto-routed pipeline '{pipeline}' -> 'moss+krea2' to bridge MOSS + Krea 2 LoRAs."
        if families == {"zimage", "krea2"}:
            target = "krea2+zimage" if pipeline == "krea2" else "zimage+krea2"
            return target, f"Auto-routed pipeline '{pipeline}' -> '{target}' to bridge Z-Image + Krea 2 LoRAs."
        if families == {"zimage"}:
            return "zimage", f"Auto-routed pipeline '{pipeline}' -> 'zimage' for loaded Z-Image LoRA(s)."
        if families == {"moss"}:
            return "moss", f"Auto-routed pipeline '{pipeline}' -> 'moss' for loaded MOSS LoRA(s)."
        if families == {"krea2"}:
            return "krea2", f"Auto-routed pipeline '{pipeline}' -> 'krea2' for loaded Krea 2 LoRA(s)."
        # Mixed moss + zimage (+ optional krea2): bridge moss+krea2 when krea2 present, else prefer moss
        target = "moss+krea2" if "krea2" in families else "moss"
        return target, f"Auto-routed pipeline '{pipeline}' -> '{target}' for mixed families ({', '.join(sorted(families))})."

    if mode == "pose":
        if "anima" in families:
            return "anima_pose", f"Auto-routed pipeline '{pipeline}' -> 'anima_pose' for loaded Anima LoRA(s)."
        if families == {"zimage", "krea2"} or families == {"krea2"}:
            return "zimage_pose+krea2", f"Auto-routed pipeline '{pipeline}' -> 'zimage_pose+krea2' to bridge Pose + Krea 2 LoRAs."
        if families == {"moss"}:
            return "moss_depth", f"Auto-routed pipeline '{pipeline}' -> 'moss_depth' for loaded MOSS LoRA(s)."
        if families == {"zimage"}:
            return "zimage_pose", f"Auto-routed pipeline '{pipeline}' -> 'zimage_pose' for loaded Z-Image LoRA(s)."

    if mode == "edit":
        if "anima" in families:
            return "anima_inpaint", f"Auto-routed pipeline '{pipeline}' -> 'anima_inpaint' for loaded Anima LoRA(s)."
        if families == {"moss"}:
            return "moss_edit", f"Auto-routed pipeline '{pipeline}' -> 'moss_edit' for loaded MOSS LoRA(s)."
        if families == {"krea2"}:
            return "krea2_edit_v2", f"Auto-routed pipeline '{pipeline}' -> 'krea2_edit_v2' for loaded Krea 2 LoRA(s)."

    if mode == "style":
        if "moss" in families:
            return "moss+krea2", f"Auto-routed pipeline '{pipeline}' -> 'moss+krea2' for loaded MOSS LoRA(s)."
        if families == {"krea2"}:
            return "krea2_style_ref", f"Auto-routed pipeline '{pipeline}' -> 'krea2_style_ref' for loaded Krea 2 LoRA(s)."

    return pipeline, None


def resolve_dimensions(
    aspect: str | None,
    width: int | None,
    height: int | None,
    megapixels: float = 1.0,
    *,
    auto_source_image: str | None = None,
) -> tuple[int, int]:
    if width and height:
        w = max(256, int(round(width / 16) * 16))
        h = max(256, int(round(height / 16) * 16))
        return w, h
    if auto_source_image and Path(auto_source_image).is_file():
        try:
            with Image.open(auto_source_image) as im:
                sw, sh = im.size
            longest = max(sw, sh)
            if longest > 1600:
                scale = 1600.0 / longest
                sw, sh = int(sw * scale), int(sh * scale)
            return max(256, int(round(sw / 16) * 16)), max(256, int(round(sh / 16) * 16))
        except Exception:
            pass
    bw, bh = ASPECT_PRESETS.get(aspect or "1:1", (1024, 1024))
    if abs(megapixels - 1.0) < 0.05:
        return bw, bh
    scale = (megapixels * 1_000_000 / (bw * bh)) ** 0.5
    w = max(256, int(round((bw * scale) / 16) * 16))
    h = max(256, int(round((bh * scale) / 16) * 16))
    return w, h


class GraphBuilder:
    def __init__(self) -> None:
        self.nodes: dict[str, dict[str, Any]] = {}
        self._seq = 1

    def add(self, class_type: str, inputs: dict[str, Any], title: str | None = None) -> str:
        nid = str(self._seq)
        self._seq += 1
        node: dict[str, Any] = {"class_type": class_type, "inputs": inputs}
        if title:
            node["_meta"] = {"title": title}
        self.nodes[nid] = node
        return nid

    def add_loras(self, model_ref: list[Any], loras: list[dict[str, Any]]) -> list[Any]:
        cur = model_ref
        for idx, lora in enumerate(loras):
            fn = lora.get("filename") or lora.get("name")
            if not fn:
                continue
            strength = float(lora.get("strength", 0.8))
            nid = self.add(
                "LoraLoaderModelOnly",
                {"model": cur, "lora_name": fn, "strength_model": strength},
                title=f"LoRA #{idx + 1}",
            )
            cur = [nid, 0]
        return cur

    def vae_encode(self, pixels_ref: list[Any], vae_ref: list[Any], tiled: bool) -> str:
        if tiled:
            return self.add(
                "VAEEncodeTiled",
                {"pixels": pixels_ref, "vae": vae_ref, "tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 8},
                title="Tiled VAE Encode (12GB Safe)",
            )
        return self.add("VAEEncode", {"pixels": pixels_ref, "vae": vae_ref}, title="VAE Encode")

    def vae_decode(self, latent_ref: list[Any], vae_ref: list[Any], tiled: bool) -> str:
        if tiled:
            return self.add(
                "VAEDecodeTiled",
                {"samples": latent_ref, "vae": vae_ref, "tile_size": 512, "overlap": 64, "temporal_size": 64, "temporal_overlap": 8},
                title="Tiled VAE Decode (12GB Safe)",
            )
        return self.add("VAEDecode", {"samples": latent_ref, "vae": vae_ref}, title="VAE Decode")


def _krea2_encoder_name(nsfw: bool, override: str | None = None) -> str:
    if override:
        return override
    return "qwen3-vl-4b-heretic_fp8_e4m3fn.safetensors" if nsfw else "qwen3vl_4b_fp8_scaled.safetensors"


def _measured_mp(input_image: str) -> float | None:
    if not Path(input_image).is_file():
        return None
    with Image.open(input_image) as im:
        return im.width * im.height / 1_000_000


def _factor_for_target(input_image: str, target_mp: float) -> float:
    """How much longer each side must get. An earlier stage draws about 1 MP; a source picture is measured."""
    source_mp = _measured_mp(input_image)
    if source_mp:
        return min(4.0, max(1.0, round(math.sqrt(target_mp / source_mp), 2)))
    return min(4.0, max(2.0, round(math.sqrt(target_mp), 2)))


def _build_moss_t2i_stage(
    prompt_zh: str,
    negative_zh: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    cfg: float,
    loras: list[dict[str, Any]],
    *,
    fast_8step: bool = False,
    nsfw: bool = False,
    depth_image: str | None = None,
    control_strength: float = 0.85,
    checkpoint: str | None = None,
    prefix: str = "silent_cartographer_moss",
) -> dict[str, Any]:
    g = GraphBuilder()
    unet = g.add("UNETLoader", {"unet_name": checkpoint or "moss_image_sft_int8_convrot.safetensors", "weight_dtype": "default"}, "MOSS-Image UNET")
    model_ref: list[Any] = [unet, 0]
    effective_loras = list(loras)
    if fast_8step:
        effective_loras.insert(0, {"filename": "moss_image_sft_8steps_dmd_lora.safetensors", "strength": 1.0})
    if nsfw:
        effective_loras.append({"filename": "MOSS-Image-NSFW-Uncensored-LoRA-ComfyUI.safetensors", "strength": 0.9})
    model_ref = g.add_loras(model_ref, effective_loras)
    slg = g.add(
        "SkipLayerGuidanceDiTSimple",
        {"model": model_ref, "double_layers": "", "single_layers": "22", "start_percent": 0.0, "end_percent": 0.5},
        "MOSS SLG Layer 22",
    )
    clip = g.add("CLIPLoader", {"clip_name": "qwen3.5_9b_w4a8_gptq.safetensors", "type": "moss_image", "device": "default"}, "MOSS Qwen3.5-9B")
    vae = g.add("VAELoader", {"vae_name": "flux2-vae.safetensors"}, "FLUX.2 VAE")
    pos = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": prompt_zh}, "Positive Prompt (MOSS)")
    neg = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": negative_zh}, "Negative Prompt (MOSS)")
    pos_ref: list[Any] = [pos, 0]
    neg_ref: list[Any] = [neg, 0]
    if depth_image:
        d_img = g.add("LoadImage", {"image": depth_image}, "Depth / Pose Reference")
        d_scaled = g.add("ImageScale", {"image": [d_img, 0], "upscale_method": "lanczos", "width": width, "height": height, "crop": "center"}, "Match Depth Size")
        ctrl = g.add(
            "MOSSImageControl",
            {
                "positive": pos_ref,
                "negative": neg_ref,
                "vae": [vae, 0],
                "depth_map": [d_scaled, 0],
                "strength": control_strength,
                "start_percent": 0.0,
                "end_percent": 1.0,
            },
            "MOSS Depth Control",
        )
        pos_ref = [ctrl, 0]
        neg_ref = [ctrl, 1]
    lat = g.add("EmptyFlux2LatentImage", {"width": width, "height": height, "batch_size": 1}, "Empty FLUX2 Latent")
    sampler = g.add(
        "KSampler",
        {
            "model": [slg, 0],
            "positive": pos_ref,
            "negative": neg_ref,
            "latent_image": [lat, 0],
            "seed": seed,
            "steps": 8 if fast_8step else steps,
            "cfg": 1.5 if fast_8step else cfg,
            "sampler_name": "er_sde",
            "scheduler": "simple",
            "denoise": 1.0,
        },
        "MOSS KSampler",
    )
    dec = g.vae_decode([sampler, 0], [vae, 0], tiled=(width * height >= 4_000_000))
    g.add("SaveImage", {"images": [dec, 0], "filename_prefix": prefix}, "Save MOSS Output")
    return {"name": "moss_t2i", "family": "moss", "vae": "flux2-vae.safetensors", "graph": g.nodes}


def _build_krea2_t2i_stage(
    prompt_en: str,
    negative_en: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    cfg: float,
    loras: list[dict[str, Any]],
    *,
    nsfw: bool = False,
    use_conditioning_rebalance: bool = False,
    checkpoint: str | None = None,
    prefix: str = "silent_cartographer_krea2",
) -> dict[str, Any]:
    g = GraphBuilder()
    unet = g.add("UNETLoader", {"unet_name": checkpoint or "krea2_turbo_int8_convrot.safetensors", "weight_dtype": "default"}, "Krea 2 UNET")
    model_ref: list[Any] = g.add_loras([unet, 0], loras)
    clip = g.add("CLIPLoader", {"clip_name": _krea2_encoder_name(nsfw), "type": "krea2", "device": "default"}, "Krea 2 Qwen3-VL-4B")
    vae = g.add("VAELoader", {"vae_name": "qwen_image_vae.safetensors"}, "Qwen Image VAE")
    pos = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": prompt_en}, "Positive Prompt (Krea 2)")
    pos_ref: list[Any] = [pos, 0]
    if use_conditioning_rebalance:
        rebal = g.add(
            "ConditioningKrea2Rebalance",
            {
                "conditioning": pos_ref,
                "preset": "balanced",
                "per_layer_weights": "1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0",
                "multiplier": 1.0,
                "renormalize": True,
            },
            "Krea 2 Conditioning Control",
        )
        pos_ref = [rebal, 0]
    if negative_en and cfg > 1.0:
        neg = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": negative_en}, "Negative Prompt")
        neg_ref: list[Any] = [neg, 0]
    else:
        neg = g.add("ConditioningZeroOut", {"conditioning": pos_ref}, "ConditioningZeroOut")
        neg_ref = [neg, 0]
    lat = g.add("EmptyLatentImage", {"width": width, "height": height, "batch_size": 1}, "Empty Latent")
    sampler = g.add(
        "KSampler",
        {
            "model": model_ref,
            "positive": pos_ref,
            "negative": neg_ref,
            "latent_image": [lat, 0],
            "seed": seed,
            "steps": steps,
            "cfg": cfg,
            "sampler_name": "euler",
            "scheduler": "simple",
            "denoise": 1.0,
        },
        "Krea 2 KSampler",
    )
    dec = g.vae_decode([sampler, 0], [vae, 0], tiled=(width * height >= 4_000_000))
    g.add("SaveImage", {"images": [dec, 0], "filename_prefix": prefix}, "Save Krea 2 Output")
    return {"name": "krea2_t2i", "family": "krea2", "vae": "qwen_image_vae.safetensors", "graph": g.nodes}


def _build_krea2_refine_stage(
    input_image: str,
    prompt_en: str,
    negative_en: str,
    seed: int,
    loras: list[dict[str, Any]],
    *,
    scale_by: float = 2.0,
    steps: int = 9,
    start_at_step: int = 6,
    sampler_name: str = "euler",
    scheduler: str = "beta",
    use_sr_4x: bool = False,
    target_mp: float = 12.0,
    nsfw: bool = False,
    checkpoint: str | None = None,
    prefix: str = "silent_cartographer_krea2_refine",
) -> dict[str, Any]:
    """P1 & P5/P6 Pixel-Space Handoff -> Optional 4x SR or 2x Latent Upscale -> Krea 2 Low-Step Refine."""
    g = GraphBuilder()
    unet = g.add("UNETLoader", {"unet_name": checkpoint or "krea2_turbo_int8_convrot.safetensors", "weight_dtype": "default"}, "Krea 2 UNET")
    model_ref = g.add_loras([unet, 0], loras)
    clip = g.add("CLIPLoader", {"clip_name": _krea2_encoder_name(nsfw), "type": "krea2", "device": "default"}, "Krea 2 Qwen3-VL-4B")
    vae = g.add("VAELoader", {"vae_name": "qwen_image_vae.safetensors"}, "Qwen Image VAE")
    pos = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": prompt_en}, "Positive Prompt (Krea 2)")
    neg = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": negative_en}, "Negative Prompt")
    img = g.add("LoadImage", {"image": input_image}, "Stage 1 Pixel Input")
    img_ref: list[Any] = [img, 0]

    tiled = use_sr_4x or (scale_by >= 1.8)
    # A source above 4 MP goes in tiles too: the other path would shrink it to the target.
    if use_sr_4x and max(target_mp, _measured_mp(input_image) or 0) > 4.0:
        # 12GB-safe true 4K/6K path: RealESRGAN 4x + tiled Krea 2 USDU refine prevents quadratic DiT attention OOM
        up_loader = g.add("UpscaleModelLoader", {"model_name": "RealESRGAN_x4plus.pth"}, "4x SR Model")
        scale_factor = _factor_for_target(input_image, target_mp)
        usdu = g.add(
            "UltimateSDUpscale",
            {
                "image": img_ref,
                "model": model_ref,
                "positive": [pos, 0],
                "negative": [neg, 0],
                "vae": [vae, 0],
                "upscale_model": [up_loader, 0],
                "upscale_by": scale_factor,
                "seed": seed,
                "steps": max(3, steps - start_at_step),
                "cfg": 1.0,
                "sampler_name": "euler",
                "scheduler": "simple",
                "denoise": 0.16,
                "mode_type": "Linear",
                "tile_width": 1024,
                "tile_height": 1024,
                "mask_blur": 24,
                "tile_padding": 64,
                "seam_fix_mode": "None",
                "seam_fix_denoise": 1.0,
                "seam_fix_width": 64,
                "seam_fix_mask_blur": 8,
                "seam_fix_padding": 16,
                "force_uniform_tiles": True,
                "tiled_decode": True,
                "batch_size": 1,
            },
            f"Krea 2 Tiled 4K Refine ({target_mp} MP)",
        )
        g.add("SaveImage", {"images": [usdu, 0], "filename_prefix": prefix}, "Save Krea 2 4K Tiled")
        return {
            "name": "krea2_refine",
            "family": "krea2",
            "vae": "qwen_image_vae.safetensors",
            "color_match_ref": input_image,
            "color_match_strength": 0.65,
            "tiled_vae": True,
            "graph": g.nodes,
        }

    if use_sr_4x:
        up_loader = g.add("UpscaleModelLoader", {"model_name": "RealESRGAN_x4plus.pth"}, "4x SR Model")
        up_img = g.add("ImageUpscaleWithModel", {"upscale_model": [up_loader, 0], "image": img_ref}, "4x Pixel Upscale")
        scaled_img = g.add(
            "ImageScaleToTotalPixels",
            {"image": [up_img, 0], "upscale_method": "nearest-exact", "megapixels": target_mp, "resolution_steps": 8},
            f"Scale to {target_mp} MP",
        )
        lat_id = g.vae_encode([scaled_img, 0], [vae, 0], tiled=True)
        lat_ref: list[Any] = [lat_id, 0]
    else:
        lat_id = g.vae_encode(img_ref, [vae, 0], tiled=tiled)
        up_lat = g.add("LatentUpscaleBy", {"samples": [lat_id, 0], "upscale_method": "bilinear", "scale_by": scale_by}, f"Latent Upscale {scale_by}x")
        lat_ref = [up_lat, 0]

    sampler = g.add(
        "KSamplerAdvanced",
        {
            "model": model_ref,
            "add_noise": "enable",
            "noise_seed": seed,
            "steps": steps,
            "cfg": 1.0,
            "sampler_name": sampler_name,
            "scheduler": scheduler,
            "positive": [pos, 0],
            "negative": [neg, 0],
            "latent_image": lat_ref,
            "start_at_step": start_at_step,
            "end_at_step": steps if use_sr_4x else 99,
            "return_with_leftover_noise": "disable",
        },
        f"Krea 2 Pass 2 Refine ({steps - start_at_step} steps)",
    )
    dec = g.vae_decode([sampler, 0], [vae, 0], tiled=tiled)
    g.add("SaveImage", {"images": [dec, 0], "filename_prefix": prefix}, "Save Krea 2 Refined")
    return {
        "name": "krea2_refine",
        "family": "krea2",
        "vae": "qwen_image_vae.safetensors",
        "color_match_ref": input_image,
        "color_match_strength": 0.65,
        "tiled_vae": tiled,
        "graph": g.nodes,
    }


def _build_zimage_t2i_stage(
    prompt_zh: str,
    negative_zh: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    cfg: float,
    loras: list[dict[str, Any]],
    *,
    input_image: str | None = None,
    denoise: float = 1.0,
    fast_8step: bool = False,
    pose_image: str | None = None,
    control_strength: float = 0.85,
    checkpoint: str | None = None,
    prefix: str = "silent_cartographer_zimage",
) -> dict[str, Any]:
    g = GraphBuilder()
    unet = g.add("UNETLoader", {"unet_name": checkpoint or "z_image_int8_convrot.safetensors", "weight_dtype": "default"}, "Z-Image-Base UNET")
    eff_loras = list(loras)
    if fast_8step:
        eff_loras.insert(0, {"filename": "Z-Image-Fun-Lora-Distill-8-Steps-2602-ComfyUI.safetensors", "strength": 0.85})
    model_ref = g.add_loras([unet, 0], eff_loras)
    aura = g.add("ModelSamplingAuraFlow", {"model": model_ref, "shift": 3.0}, "AuraFlow Shift 3.0")
    model_ref = [aura, 0]
    clip = g.add("CLIPLoader", {"clip_name": "qwen_3_4b.safetensors", "type": "lumina2", "device": "default"}, "Qwen3-4B (lumina2)")
    vae = g.add("VAELoader", {"vae_name": "ae.safetensors"}, "Z-Image AE VAE")
    pos = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": prompt_zh}, "Positive Prompt (Z-Image)")
    neg = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": negative_zh}, "Negative Prompt (Z-Image)")

    if pose_image:
        patch_loader = g.add(
            "ModelPatchLoader",
            {"name": "Z-Image-Turbo-Fun-Controlnet-Union-2.1-2601-8steps.safetensors"},
            "Z-Image Fun ControlNet Union 2.1",
        )
        pimg = g.add("LoadImage", {"image": pose_image}, "Pose / Control Reference")
        applied = g.add(
            "QwenImageDiffsynthControlnet",
            {"model": model_ref, "model_patch": [patch_loader, 0], "vae": [vae, 0], "image": [pimg, 0], "strength": control_strength},
            "Apply Pose ControlNet",
        )
        model_ref = [applied, 0]

    if input_image:
        src = g.add("LoadImage", {"image": input_image}, "Base Image for Face/Detail Refine")
        lat_id = g.vae_encode([src, 0], [vae, 0], tiled=(width * height >= 4_000_000))
        lat_ref: list[Any] = [lat_id, 0]
    else:
        lat_id = g.add("EmptySD3LatentImage", {"width": width, "height": height, "batch_size": 1}, "Empty SD3 Latent")
        lat_ref = [lat_id, 0]

    is_turbo_ckpt = bool(checkpoint and "turbo" in checkpoint.lower())
    sampler = g.add(
        "KSampler",
        {
            "model": model_ref,
            "positive": [pos, 0],
            "negative": [neg, 0],
            "latent_image": lat_ref,
            "seed": seed,
            "steps": 8 if fast_8step else steps,
            "cfg": 1.0 if (fast_8step or is_turbo_ckpt) else cfg,
            "sampler_name": "euler" if (fast_8step or is_turbo_ckpt) else "res_multistep",
            "scheduler": "simple",
            "denoise": denoise,
        },
        "Z-Image KSampler",
    )
    dec = g.vae_decode([sampler, 0], [vae, 0], tiled=(width * height >= 4_000_000))
    g.add("SaveImage", {"images": [dec, 0], "filename_prefix": prefix}, "Save Z-Image Output")
    return {"name": "zimage_stage", "family": "zimage", "vae": "ae.safetensors", "graph": g.nodes}


def _build_anima_t2i_stage(
    prompt: str,
    negative: str | None,
    width: int,
    height: int,
    seed: int,
    steps: int | None,
    cfg: float | None,
    loras: list[dict[str, Any]],
    *,
    fast_8step: bool = False,
    checkpoint: str | None = None,
    prefix: str = "silent_cartographer_anima",
) -> dict[str, Any]:
    """Native ComfyUI Anima 2D Anime stage (Cosmos-Predict2 2B + Qwen3-0.6B-Base + qwen_image_vae)."""
    w, h = _anima_dimensions(width, height)
    g = GraphBuilder()
    unet = g.add(
        "UNETLoader",
        {"unet_name": checkpoint or "anima-aesthetic-v1.1.safetensors", "weight_dtype": "default"},
        "Anima Aesthetic v1.1 UNET",
    )
    eff_loras, eff_steps, eff_cfg, sampler_name = _resolve_anima_execution(
        loras, fast_8step=fast_8step, steps=steps, cfg=cfg
    )
    model_ref = g.add_loras([unet, 0], eff_loras)
    # CRITICAL: Anima requires CLIPLoader type="stable_diffusion" for qwen_3_06b_base.safetensors.
    clip = g.add(
        "CLIPLoader",
        {"clip_name": "qwen_3_06b_base.safetensors", "type": "stable_diffusion", "device": "default"},
        "Anima Qwen3-0.6B-Base",
    )
    vae = g.add("VAELoader", {"vae_name": "qwen_image_vae.safetensors"}, "Qwen Image VAE (Shared)")
    pos = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": prompt}, "Positive Prompt (Anima)")
    neg_text = negative.strip() if (negative and negative.strip()) else ANIMA_DEFAULT_NEGATIVE
    neg = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": neg_text}, "Negative Prompt (Anima)")
    lat = g.add("EmptyLatentImage", {"width": w, "height": h, "batch_size": 1}, "Empty Latent (Anima)")
    sampler = g.add(
        "KSampler",
        {
            "model": model_ref,
            "positive": [pos, 0],
            "negative": [neg, 0],
            "latent_image": [lat, 0],
            "seed": seed,
            "steps": eff_steps,
            "cfg": eff_cfg,
            "sampler_name": sampler_name,
            "scheduler": "simple",
            "denoise": 1.0,
        },
        "Anima KSampler",
    )
    dec = g.vae_decode([sampler, 0], [vae, 0], tiled=(w * h >= 4_000_000))
    g.add("SaveImage", {"images": [dec, 0], "filename_prefix": prefix}, "Save Anima Output")
    return {"name": "anima_t2i", "family": "anima", "vae": "qwen_image_vae.safetensors", "graph": g.nodes}


def _build_anima_control_stage(
    control_image: str,
    prompt: str,
    negative: str | None,
    width: int,
    height: int,
    seed: int,
    steps: int | None,
    cfg: float | None,
    loras: list[dict[str, Any]],
    *,
    control_type: str = "pose",
    control_strength: float = 0.85,
    start_percent: float = 0.0,
    end_percent: float = 1.0,
    fast_8step: bool = False,
    checkpoint: str | None = None,
    prefix: str = "silent_cartographer_anima_control",
) -> dict[str, Any]:
    """Native ComfyUI Anima LLLite Control stage (ModelPatchLoader + AnimaLLLiteApply)."""
    w, h = _anima_dimensions(width, height)
    patch_name = ANIMA_LLLITE_MODELS.get(control_type, ANIMA_LLLITE_MODELS["pose"])
    g = GraphBuilder()
    unet = g.add(
        "UNETLoader",
        {"unet_name": checkpoint or "anima-aesthetic-v1.1.safetensors", "weight_dtype": "default"},
        "Anima Aesthetic v1.1 UNET",
    )
    eff_loras, eff_steps, eff_cfg, sampler_name = _resolve_anima_execution(
        loras, fast_8step=fast_8step, steps=steps, cfg=cfg
    )
    model_ref = g.add_loras([unet, 0], eff_loras)
    patch_loader = g.add("ModelPatchLoader", {"name": patch_name}, f"Anima LLLite ({control_type})")
    ctrl_img = g.add("LoadImage", {"image": control_image}, "Anima Control Image")
    applied = g.add(
        "AnimaLLLiteApply",
        {
            "model": model_ref,
            "model_patch": [patch_loader, 0],
            "image": [ctrl_img, 0],
            "strength": float(control_strength),
            "start_percent": float(start_percent),
            "end_percent": float(end_percent),
        },
        f"Apply Anima LLLite ({control_type})",
    )
    clip = g.add(
        "CLIPLoader",
        {"clip_name": "qwen_3_06b_base.safetensors", "type": "stable_diffusion", "device": "default"},
        "Anima Qwen3-0.6B-Base",
    )
    vae = g.add("VAELoader", {"vae_name": "qwen_image_vae.safetensors"}, "Qwen Image VAE (Shared)")
    pos = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": prompt}, "Positive Prompt (Anima)")
    neg_text = negative.strip() if (negative and negative.strip()) else ANIMA_DEFAULT_NEGATIVE
    neg = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": neg_text}, "Negative Prompt (Anima)")
    lat = g.add("EmptyLatentImage", {"width": w, "height": h, "batch_size": 1}, "Empty Latent (Anima)")
    sampler = g.add(
        "KSampler",
        {
            "model": [applied, 0],
            "positive": [pos, 0],
            "negative": [neg, 0],
            "latent_image": [lat, 0],
            "seed": seed,
            "steps": eff_steps,
            "cfg": eff_cfg,
            "sampler_name": sampler_name,
            "scheduler": "simple",
            "denoise": 1.0,
        },
        "Anima Control KSampler",
    )
    dec = g.vae_decode([sampler, 0], [vae, 0], tiled=(w * h >= 4_000_000))
    g.add("SaveImage", {"images": [dec, 0], "filename_prefix": prefix}, "Save Anima Control Output")
    return {"name": f"anima_{control_type}", "family": "anima", "vae": "qwen_image_vae.safetensors", "graph": g.nodes}


def _build_anima_inpaint_stage(
    source_image: str,
    prompt: str,
    negative: str | None,
    width: int,
    height: int,
    seed: int,
    steps: int | None,
    cfg: float | None,
    loras: list[dict[str, Any]],
    *,
    mask_image: str | None = None,
    denoise: float | None = None,
    use_lllite_inpaint: bool = False,
    control_strength: float = 1.0,
    fast_8step: bool = False,
    checkpoint: str | None = None,
    prefix: str = "silent_cartographer_anima_inpaint",
) -> dict[str, Any]:
    """Native ComfyUI Anima Inpaint / Img2Img stage via VAEEncode + SetLatentNoiseMask + KSampler."""
    w, h = _anima_dimensions(width, height)
    g = GraphBuilder()
    unet = g.add(
        "UNETLoader",
        {"unet_name": checkpoint or "anima-aesthetic-v1.1.safetensors", "weight_dtype": "default"},
        "Anima Aesthetic v1.1 UNET",
    )
    eff_loras, eff_steps, eff_cfg, sampler_name = _resolve_anima_execution(
        loras, fast_8step=fast_8step, steps=steps, cfg=cfg
    )
    model_ref = g.add_loras([unet, 0], eff_loras)
    clip = g.add(
        "CLIPLoader",
        {"clip_name": "qwen_3_06b_base.safetensors", "type": "stable_diffusion", "device": "default"},
        "Anima Qwen3-0.6B-Base",
    )
    vae = g.add("VAELoader", {"vae_name": "qwen_image_vae.safetensors"}, "Qwen Image VAE (Shared)")
    pos = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": prompt}, "Positive Prompt (Anima)")
    neg_text = negative.strip() if (negative and negative.strip()) else ANIMA_DEFAULT_NEGATIVE
    neg = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": neg_text}, "Negative Prompt (Anima)")

    src = g.add("LoadImage", {"image": source_image}, "Anima Inpaint Source")
    src_scaled = g.add(
        "ImageScale",
        {"image": [src, 0], "upscale_method": "lanczos", "width": w, "height": h, "crop": "center"},
        "Match Anima Canvas Size",
    )
    base_lat = g.vae_encode([src_scaled, 0], [vae, 0], tiled=(w * h >= 4_000_000))
    lat_ref: list[Any] = [base_lat, 0]

    if mask_image:
        mask_node = g.add("LoadImage", {"image": mask_image}, "Anima Inpaint Mask")
        mask_scaled = g.add(
            "ImageScale",
            {"image": [mask_node, 0], "upscale_method": "nearest-exact", "width": w, "height": h, "crop": "center"},
            "Resize Anima Mask",
        )
        mask_tensor = g.add("ImageToMask", {"image": [mask_scaled, 0], "channel": "red"}, "Mask From White")
        masked_lat = g.add(
            "SetLatentNoiseMask",
            {"samples": [base_lat, 0], "mask": [mask_tensor, 0]},
            "Apply Anima Noise Mask",
        )
        lat_ref = [masked_lat, 0]
        if use_lllite_inpaint:
            patch_loader = g.add("ModelPatchLoader", {"name": ANIMA_LLLITE_MODELS["inpaint"]}, "Anima LLLite Inpaint")
            applied = g.add(
                "AnimaLLLiteApply",
                {
                    "model": model_ref,
                    "model_patch": [patch_loader, 0],
                    "image": [src_scaled, 0],
                    "mask": [mask_tensor, 0],
                    "strength": float(control_strength),
                    "start_percent": 0.0,
                    "end_percent": 1.0,
                },
                "Apply Anima LLLite Inpaint",
            )
            model_ref = [applied, 0]

    eff_denoise = float(denoise) if denoise is not None else (0.85 if mask_image else 0.65)
    sampler = g.add(
        "KSampler",
        {
            "model": model_ref,
            "positive": [pos, 0],
            "negative": [neg, 0],
            "latent_image": lat_ref,
            "seed": seed,
            "steps": eff_steps,
            "cfg": eff_cfg,
            "sampler_name": sampler_name,
            "scheduler": "simple",
            "denoise": eff_denoise,
        },
        "Anima Inpaint KSampler",
    )
    dec = g.vae_decode([sampler, 0], [vae, 0], tiled=(w * h >= 4_000_000))
    g.add("SaveImage", {"images": [dec, 0], "filename_prefix": prefix}, "Save Anima Inpaint Output")
    return {"name": "anima_inpaint", "family": "anima", "vae": "qwen_image_vae.safetensors", "graph": g.nodes}


def _build_krea2_style_ref_stage(
    style_image: str,
    prompt_en: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    loras: list[dict[str, Any]],
    *,
    nsfw: bool = False,
    checkpoint: str | None = None,
    prefix: str = "silent_cartographer_style_ref",
) -> dict[str, Any]:
    """Official Comfy-Org Krea 2 Style Reference graph."""
    g = GraphBuilder()
    unet = g.add("UNETLoader", {"unet_name": checkpoint or "krea2_turbo_int8_convrot.safetensors", "weight_dtype": "default"}, "Krea 2 UNET")
    eff_loras = [{"filename": "krea2_style_reference.safetensors", "strength": 1.0}] + list(loras)
    model_ref = g.add_loras([unet, 0], eff_loras)
    msf = g.add("ModelSamplingFlux", {"model": model_ref, "max_shift": 1.15, "base_shift": 0.5, "width": width, "height": height}, "ModelSamplingFlux")
    clip = g.add("CLIPLoader", {"clip_name": _krea2_encoder_name(nsfw), "type": "krea2", "device": "default"}, "Krea 2 Qwen3-VL-4B")
    vae = g.add("VAELoader", {"vae_name": "qwen_image_vae.safetensors"}, "Qwen Image VAE")
    ref_img = g.add("LoadImage", {"image": style_image}, "Style Reference Image")
    pos = g.add(
        "TextEncodeQwenImageEditPlus",
        {"clip": [clip, 0], "vae": [vae, 0], "image1": [ref_img, 0], "prompt": prompt_en},
        "Style Reference Encode",
    )
    multi_ref = g.add("FluxKontextMultiReferenceLatentMethod", {"conditioning": [pos, 0], "reference_latents_method": "index_timestep_zero"}, "Reference Latent Method")
    neg = g.add("ConditioningZeroOut", {"conditioning": [multi_ref, 0]}, "ConditioningZeroOut")
    guider = g.add("CFGGuider", {"model": [msf, 0], "positive": [multi_ref, 0], "negative": [neg, 0], "cfg": 1.0}, "CFGGuider 1.0")
    noise = g.add("RandomNoise", {"noise_seed": seed}, "RandomNoise")
    ksel = g.add("KSamplerSelect", {"sampler_name": "euler"}, "Euler Sampler")
    sched = g.add("BasicScheduler", {"model": [msf, 0], "scheduler": "simple", "steps": steps, "denoise": 1.0}, "Simple Scheduler")
    lat = g.add("EmptyLatentImage", {"width": width, "height": height, "batch_size": 1}, "Empty Latent")
    adv = g.add("SamplerCustomAdvanced", {"noise": [noise, 0], "guider": [guider, 0], "sampler": [ksel, 0], "sigmas": [sched, 0], "latent_image": [lat, 0]}, "SamplerCustomAdvanced")
    dec = g.vae_decode([adv, 0], [vae, 0], tiled=(width * height >= 4_000_000))
    g.add("SaveImage", {"images": [dec, 0], "filename_prefix": prefix}, "Save Style Transfer")
    return {"name": "krea2_style_ref", "family": "krea2", "vae": "qwen_image_vae.safetensors", "graph": g.nodes}


def _build_krea2_edit_stage(
    source_image: str,
    prompt_en: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    loras: list[dict[str, Any]],
    *,
    source_image_b: str | None = None,
    mask_image: str | None = None,
    ref_boost: float = 4.0,
    ref_boost_a: float = 1.0,
    ref_position: str = "aligned (trained)",
    ref_position_a: str = "aligned (trained)",
    grounding_px: int = 1024,
    edit_lora: str = "krea2_identity_edit_v2_r64.safetensors",
    nsfw: bool = False,
    checkpoint: str | None = None,
    prefix: str = "silent_cartographer_krea2_edit",
) -> dict[str, Any]:
    """P3 (QuadView Turnaround) & P4 (Single/Dual/Mask Edit) via comfyui-krea2edit."""
    g = GraphBuilder()
    unet = g.add("UNETLoader", {"unet_name": checkpoint or "krea2_turbo_int8_convrot.safetensors", "weight_dtype": "default"}, "Krea 2 UNET")
    eff_loras = [{"filename": edit_lora, "strength": 1.0}] + list(loras)
    model_ref = g.add_loras([unet, 0], eff_loras)
    clip = g.add("CLIPLoader", {"clip_name": _krea2_encoder_name(nsfw), "type": "krea2", "device": "default"}, "Krea 2 Qwen3-VL-4B")
    vae = g.add("VAELoader", {"vae_name": "qwen_image_vae.safetensors"}, "Qwen Image VAE")

    img1 = g.add("LoadImage", {"image": source_image}, "Source Image A")
    scaled1 = g.add("ImageScaleToTotalPixels", {"image": [img1, 0], "upscale_method": "lanczos", "megapixels": 1.9, "resolution_steps": 16}, "Cap <= 2MP (P3/P4 Rule)")
    lat1 = g.vae_encode([scaled1, 0], [vae, 0], tiled=False)
    target_lat = g.add("EmptySD3LatentImage", {"width": width, "height": height, "batch_size": 1}, f"Target Latent {width}x{height}")

    patch_inputs: dict[str, Any] = {
        "model": model_ref,
        "source_latent": [lat1, 0],
        "vae": [vae, 0],
        "source_image": [scaled1, 0],
        "target_latent": [target_lat, 0],
        "ref_boost": ref_boost,
        "ref_boost_a": ref_boost_a,
        "fit_mode": "fit",
        "ref_position": ref_position,
        "ref_position_a": ref_position_a,
    }
    encode_inputs: dict[str, Any] = {
        "clip": [clip, 0],
        "image": [scaled1, 0],
        "prompt": prompt_en,
        "grounding_px": grounding_px,
        "system_prompt": "",
    }
    neg_inputs: dict[str, Any] = {
        "clip": [clip, 0],
        "image": [scaled1, 0],
        "prompt": "",
        "grounding_px": 768,
        "system_prompt": "",
    }

    if source_image_b:
        img2 = g.add("LoadImage", {"image": source_image_b}, "Source Image B")
        scaled2 = g.add("ImageScaleToTotalPixels", {"image": [img2, 0], "upscale_method": "lanczos", "megapixels": 1.9, "resolution_steps": 16}, "Cap B <= 2MP")
        lat2 = g.vae_encode([scaled2, 0], [vae, 0], tiled=False)
        patch_inputs["source_latent_b"] = [lat2, 0]
        patch_inputs["source_image_b"] = [scaled2, 0]
        encode_inputs["image_b"] = [scaled2, 0]
        neg_inputs["image_b"] = [scaled2, 0]

    sampler_lat_ref: list[Any] = [target_lat, 0]
    if mask_image:
        mask_img_node = g.add("LoadImage", {"image": mask_image}, "Inpaint Mask")
        mask_scaled = g.add("ImageScale", {"image": [mask_img_node, 0], "upscale_method": "nearest-exact", "width": width, "height": height, "crop": "center"}, "Resize Mask")
        mask_tensor = g.add("ImageToMask", {"image": [mask_scaled, 0], "channel": "red"}, "Mask From White")
        keep_mask = g.add("InvertMask", {"mask": [mask_tensor, 0]}, "Keep Unmasked Region")
        patch_inputs["ref_boost_mask"] = [keep_mask, 0]
        src_matched = g.add("ImageScale", {"image": [img1, 0], "upscale_method": "lanczos", "width": width, "height": height, "crop": "center"}, "Match Source Size")
        src_lat_matched = g.vae_encode([src_matched, 0], [vae, 0], tiled=False)
        masked_lat = g.add("SetLatentNoiseMask", {"samples": [src_lat_matched, 0], "mask": [mask_tensor, 0]}, "Apply Inpaint Noise Mask")
        sampler_lat_ref = [masked_lat, 0]

    patched = g.add("Krea2EditModelPatch", patch_inputs, "Krea2 Edit (source patch)")
    pos = g.add("Krea2EditGroundedEncode", encode_inputs, "Krea2 Edit (grounded encode)")
    neg = g.add("Krea2EditGroundedEncode", neg_inputs, "Krea2 Edit Negative (empty)")

    sampler = g.add(
        "KSampler",
        {
            "model": [patched, 0],
            "positive": [pos, 0],
            "negative": [neg, 0],
            "latent_image": sampler_lat_ref,
            "seed": seed,
            "steps": steps,
            "cfg": 1.0,
            "sampler_name": "euler",
            "scheduler": "simple",
            "denoise": 1.0,
        },
        "Krea 2 Edit KSampler",
    )
    dec = g.vae_decode([sampler, 0], [vae, 0], tiled=(width * height >= 4_000_000))
    g.add("SaveImage", {"images": [dec, 0], "filename_prefix": prefix}, "Save Krea 2 Edit Output")
    return {"name": "krea2_edit", "family": "krea2", "vae": "qwen_image_vae.safetensors", "graph": g.nodes}


def _build_moss_edit_stage(
    source_image: str,
    prompt_zh: str,
    negative_zh: str,
    width: int,
    height: int,
    seed: int,
    steps: int,
    *,
    source_image_b: str | None = None,
    mask_image: str | None = None,
    fast_8step: bool = False,
    loras: list[dict[str, Any]] | None = None,
    prefix: str = "silent_cartographer_moss_edit",
) -> dict[str, Any]:
    """Official Apache-2.0 Comfy-Org MOSS-Image-Edit graph (commercial-safe alternative)."""
    g = GraphBuilder()
    unet = g.add("UNETLoader", {"unet_name": "moss_image_sft_int8_convrot.safetensors", "weight_dtype": "default"}, "MOSS-SFT UNET")
    eff_loras = [{"filename": "moss_image_edit_lora_rank_64_bf16.safetensors", "strength": 1.0}]
    if fast_8step:
        eff_loras.append({"filename": "moss_image_sft_8steps_dmd_lora.safetensors", "strength": 0.9})
    eff_loras.extend(loras or [])
    model_ref = g.add_loras([unet, 0], eff_loras)
    slg = g.add("SkipLayerGuidanceDiTSimple", {"model": model_ref, "double_layers": "", "single_layers": "22", "start_percent": 0.0, "end_percent": 1.0}, "MOSS SLG L22")
    clip = g.add("CLIPLoader", {"clip_name": "qwen3.5_9b_w4a8_gptq.safetensors", "type": "moss_image", "device": "default"}, "MOSS Qwen3.5-9B")
    vae = g.add("VAELoader", {"vae_name": "flux2-vae.safetensors"}, "FLUX.2 VAE")
    img = g.add("LoadImage", {"image": source_image}, "Source Image")
    scaled = g.add("ImageScaleToTotalPixels", {"image": [img, 0], "upscale_method": "lanczos", "megapixels": 1.0, "resolution_steps": 16}, "Normalize Input")
    pos_inputs: dict[str, Any] = {
        "clip": [clip, 0],
        "vae": [vae, 0],
        "prompt": prompt_zh,
        "edit_format": "Moss-Image-Edit",
        "images.image_0": [scaled, 0],
        "image_strength": 1.0,
    }
    neg_inputs: dict[str, Any] = {
        "clip": [clip, 0],
        "vae": [vae, 0],
        "prompt": negative_zh,
        "edit_format": "Moss-Image-Edit",
        "images.image_0": [scaled, 0],
        "image_strength": 1.0,
    }
    if source_image_b:
        img_b = g.add("LoadImage", {"image": source_image_b}, "Source Image B")
        scaled_b = g.add("ImageScaleToTotalPixels", {"image": [img_b, 0], "upscale_method": "lanczos", "megapixels": 1.0, "resolution_steps": 16}, "Normalize Input B")
        pos_inputs["images.image_1"] = [scaled_b, 0]
        neg_inputs["images.image_1"] = [scaled_b, 0]
    pos = g.add("TextEncodeMOSSImageEdit", pos_inputs, "MOSS Edit Positive")
    neg = g.add("TextEncodeMOSSImageEdit", neg_inputs, "MOSS Edit Negative")
    if mask_image:
        src_matched = g.add("ImageScale", {"image": [img, 0], "upscale_method": "lanczos", "width": width, "height": height, "crop": "center"}, "Match Source Size")
        base_lat = g.vae_encode([src_matched, 0], [vae, 0], tiled=False)
        mask_img_node = g.add("LoadImage", {"image": mask_image}, "Inpaint Mask")
        mask_scaled = g.add("ImageScale", {"image": [mask_img_node, 0], "upscale_method": "nearest-exact", "width": width, "height": height, "crop": "center"}, "Resize Mask")
        mask_tensor = g.add("ImageToMask", {"image": [mask_scaled, 0], "channel": "red"}, "Mask From White")
        lat_id = g.add("SetLatentNoiseMask", {"samples": [base_lat, 0], "mask": [mask_tensor, 0]}, "Apply Latent Noise Mask")
        lat_ref: list[Any] = [lat_id, 0]
    else:
        lat_id = g.add("EmptyFlux2LatentImage", {"width": width, "height": height, "batch_size": 1}, "Empty FLUX2 Latent")
        lat_ref = [lat_id, 0]
    sampler = g.add(
        "KSampler",
        {"model": [slg, 0], "positive": [pos, 0], "negative": [neg, 0], "latent_image": lat_ref, "seed": seed, "steps": 8 if fast_8step else steps, "cfg": 1.5 if fast_8step else 4.0, "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0},
        "MOSS Edit KSampler",
    )
    dec = g.vae_decode([sampler, 0], [vae, 0], tiled=(width * height >= 4_000_000))
    g.add("SaveImage", {"images": [dec, 0], "filename_prefix": prefix}, "Save MOSS Edit Output")
    return {"name": "moss_edit", "family": "moss", "vae": "flux2-vae.safetensors", "graph": g.nodes}


def _build_usdu_stage(
    source_image: str,
    prompt_en: str,
    negative_en: str,
    seed: int,
    scale_by: float,
    loras: list[dict[str, Any]],
    *,
    nsfw: bool = False,
    prefix: str = "silent_cartographer_usdu_4k",
) -> dict[str, Any]:
    """P6 Ultimate SD Upscale (low-VRAM tiled 4K/6K)."""
    g = GraphBuilder()
    unet = g.add("UNETLoader", {"unet_name": "krea2_turbo_int8_convrot.safetensors", "weight_dtype": "default"}, "Krea 2 UNET")
    model_ref = g.add_loras([unet, 0], loras)
    clip = g.add("CLIPLoader", {"clip_name": _krea2_encoder_name(nsfw), "type": "krea2", "device": "default"}, "Krea 2 Qwen3-VL-4B")
    vae = g.add("VAELoader", {"vae_name": "qwen_image_vae.safetensors"}, "Qwen Image VAE")
    pos = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": prompt_en}, "Positive")
    neg = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": negative_en}, "Negative")
    up_model = g.add("UpscaleModelLoader", {"model_name": "RealESRGAN_x4plus.pth"}, "Upscale Model")
    img = g.add("LoadImage", {"image": source_image}, "Input Image")
    usdu = g.add(
        "UltimateSDUpscale",
        {
            "image": [img, 0],
            "model": model_ref,
            "positive": [pos, 0],
            "negative": [neg, 0],
            "vae": [vae, 0],
            "upscale_model": [up_model, 0],
            "upscale_by": scale_by,
            "seed": seed,
            "steps": 3,
            "cfg": 1.0,
            "sampler_name": "euler",
            "scheduler": "simple",
            "denoise": 0.12,
            "mode_type": "Linear",
            "tile_width": 768,
            "tile_height": 768,
            "mask_blur": 16,
            "tile_padding": 64,
            "seam_fix_mode": "None",
            "seam_fix_denoise": 1.0,
            "seam_fix_width": 64,
            "seam_fix_mask_blur": 8,
            "seam_fix_padding": 16,
            "force_uniform_tiles": True,
            "tiled_decode": True,
            "batch_size": 1,
        },
        "Ultimate SD Upscale (P6 Recipe)",
    )
    g.add("SaveImage", {"images": [usdu, 0], "filename_prefix": prefix}, "Save USDU 4K")
    return {
        "name": "usdu_4k",
        "family": "krea2",
        "vae": "qwen_image_vae.safetensors",
        "color_match_ref": source_image,
        "color_match_strength": 0.70,
        "tiled_vae": True,
        "graph": g.nodes,
    }


def _build_krea2_dual_pass_stage(
    prompt_en: str,
    width: int,
    height: int,
    seed: int,
    loras: list[dict[str, Any]],
    *,
    source_image: str | None = None,
    scale_by: float = 1.5,
    nsfw: bool = False,
    prefix: str = "silent_cartographer_dual_pass",
) -> dict[str, Any]:
    """P2 Krea 2 Dual-Pass High-Res (7-step + bislerp 1.5x + 10-step start=4)."""
    g = GraphBuilder()
    unet = g.add("UNETLoader", {"unet_name": "krea2_turbo_int8_convrot.safetensors", "weight_dtype": "default"}, "Krea 2 UNET")
    model_ref = g.add_loras([unet, 0], loras)
    clip = g.add("CLIPLoader", {"clip_name": _krea2_encoder_name(nsfw), "type": "krea2", "device": "default"}, "Krea 2 Qwen3-VL-4B")
    vae = g.add("VAELoader", {"vae_name": "qwen_image_vae.safetensors"}, "Qwen Image VAE")
    pos = g.add("CLIPTextEncode", {"clip": [clip, 0], "text": prompt_en}, "Positive")
    neg = g.add("ConditioningZeroOut", {"conditioning": [pos, 0]}, "ConditioningZeroOut")
    if source_image:
        img = g.add("LoadImage", {"image": source_image}, "Source Image")
        pass1_lat = g.vae_encode([img, 0], [vae, 0], tiled=True)
        pass1_ref: list[Any] = [pass1_lat, 0]
    else:
        lat = g.add("EmptyLatentImage", {"width": width, "height": height, "batch_size": 1}, "Pass 1 Latent")
        p1 = g.add(
            "KSamplerAdvanced",
            {
                "model": model_ref,
                "add_noise": "enable",
                "noise_seed": seed,
                "steps": 7,
                "cfg": 1.0,
                "sampler_name": "euler",
                "scheduler": "simple",
                "positive": [pos, 0],
                "negative": [neg, 0],
                "latent_image": [lat, 0],
                "start_at_step": 0,
                "end_at_step": 7,
                "return_with_leftover_noise": "enable",
            },
            "Pass 1 Sampler (0..7)",
        )
        pass1_ref = [p1, 0]

    up_lat = g.add("LatentUpscaleBy", {"samples": pass1_ref, "upscale_method": "bislerp", "scale_by": scale_by}, f"Latent bislerp {scale_by}x")
    p2 = g.add(
        "KSamplerAdvanced",
        {
            "model": model_ref,
            "add_noise": "enable",
            "noise_seed": seed + 1,
            "steps": 10,
            "cfg": 1.0,
            "sampler_name": "euler",
            "scheduler": "simple",
            "positive": [pos, 0],
            "negative": [neg, 0],
            "latent_image": [up_lat, 0],
            "start_at_step": 4,
            "end_at_step": 999,
            "return_with_leftover_noise": "disable",
        },
        "Pass 2 Sampler (4..10)",
    )
    dec = g.vae_decode([p2, 0], [vae, 0], tiled=True)
    g.add("SaveImage", {"images": [dec, 0], "filename_prefix": prefix}, "Save Dual-Pass Output")
    return {
        "name": "krea2_dual_15x",
        "family": "krea2",
        "vae": "qwen_image_vae.safetensors",
        "color_match_ref": source_image,
        "color_match_strength": 0.50,
        "tiled_vae": True,
        "graph": g.nodes,
    }


PIXEL_LORAS = {32: "k2-pixel32.safetensors", 64: "k2-pixel64.safetensors", 128: "k2-pixel128.safetensors"}


def _build_ui_stages(recipe: dict[str, Any], pipeline: str, spec: dict[str, Any], seed: int, nsfw: bool, loras: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Game UI: one whole screen, one drawing per part, or one per icon. Each stage stands alone."""
    look = recipe.get("ui_look") or "painted"
    if look not in LOOKS:
        raise ValueError(f"Unknown UI look '{look}'. Choose from {LOOKS}")
    if pipeline == "ui_icons":
        grid = int(recipe.get("pixel_grid", 64))
        if grid not in PIXEL_LORAS:
            raise ValueError(f"Icons can be {', '.join(map(str, PIXEL_LORAS))} pixels, not {grid}")
        items, style = parse_items(recipe.get("ui_items")), spec["prompt_en"]
        if not items:
            # A description without a list is itself the one thing to draw.
            items, style = parse_items(style), ""
        if not items:
            raise ValueError("List at least one icon to draw")
        if has_chinese("".join(items)):
            # Krea 2 draws the wrong thing for Chinese names. MOSS reads them, at 8 picture pixels per drawn one.
            if grid < 64:
                raise ValueError("Icons named in Chinese can be 64 or 128 pixels; for 32 pixels, name them in English")
            own = [{"filename": recipe.get("ui_pixel_lora") or PIXEL_LORA, "strength": 1.0}] + _filter_loras_for_family(loras, "moss", strict=True)
            style = spec["prompt_zh"] if style else ""
            drawn = [_build_moss_t2i_stage(icon_prompt_zh(item, style), spec["negative_zh"], grid * PIXEL_CELL, grid * PIXEL_CELL, seed + i, 8, 1.5, own, fast_8step=True, nsfw=nsfw, prefix="silent_cartographer_ui_icon") for i, item in enumerate(items)]
        else:
            own = [{"filename": PIXEL_LORAS[grid], "strength": float(recipe.get("pixel_lora_strength", 0.95))}] + _filter_loras_for_family(loras, "krea2")
            drawn = [_build_krea2_t2i_stage(icon_prompt(item, style), "", 1024, 1024, seed + i, 8, 1.0, own, nsfw=nsfw, prefix="silent_cartographer_ui_icon") for i, item in enumerate(items)]
        stages = [{**stage, "name": f"icon_{i:02d}", "item": item} for i, (stage, item) in enumerate(zip(drawn, items), 1)]
        return stages, {"make": "icons", "look": "pixel", "grid": grid, "max_colors": int(recipe.get("max_colors", 32))}

    own = _filter_loras_for_family(loras, "moss", strict=True)
    if look == "pixel":
        own.insert(0, {"filename": recipe.get("ui_pixel_lora") or PIXEL_LORA, "strength": 1.0})
    reference = recipe.get("source_image")

    def draw(prompt: str, width: int, height: int, stage_seed: int, prefix: str) -> dict[str, Any]:
        if reference:
            return _build_moss_edit_stage(reference, prompt, spec["negative_zh"], width, height, stage_seed, 8, fast_8step=True, loras=own, prefix=prefix)
        return _build_moss_t2i_stage(prompt, spec["negative_zh"], width, height, stage_seed, 8, 1.5, own, fast_8step=True, nsfw=nsfw, prefix=prefix)

    description = spec["prompt_zh"]
    if pipeline == "ui_screen":
        # Following a reference, the model loses the layout above about 2 MP.
        megapixels = float(recipe.get("ui_megapixels") or (2.0 if reference else 3.9))
        width, height = resolve_dimensions(recipe.get("aspect") or "3:2", recipe.get("width"), recipe.get("height"), megapixels)
        stage = draw(screen_prompt(description, look, from_reference=bool(reference)), width, height, seed, "silent_cartographer_ui_screen")
        return [{**stage, "name": "ui_screen"}], {"make": "screen", "look": look, "width": width, "height": height}
    stages = []
    order = list(PARTS)
    colours = reference_colours(reference) if reference and Path(reference).is_file() else None
    for part_id in parse_parts(recipe.get("ui_parts")):
        width, height = ASPECT_PRESETS[PARTS[part_id].aspect]
        # The seed belongs to the part, so redoing one part does not depend on which others are drawn.
        stage = draw(part_prompt(part_id, description, look, from_reference=bool(reference), colours=colours), width, height, seed + order.index(part_id), "silent_cartographer_ui_part")
        stages.append({**stage, "name": f"part_{part_id}", "part": part_id})
    return stages, {"make": "kit", "look": look}


def compile_recipe(recipe: dict[str, Any], catalog: StyleCatalog | None = None) -> dict[str, Any]:
    """Compile a high-level Studio recipe into an executable multi-stage ComfyUI pipeline."""
    mode = recipe.get("mode", "concept")
    if mode not in SUPPORTED_MODES:
        raise ValueError(f"Unsupported mode '{mode}'. Choose from {SUPPORTED_MODES}")

    default_pipe = SUPPORTED_PIPELINES[mode][0]
    pipeline = recipe.get("pipeline") or default_pipe
    if pipeline not in SUPPORTED_PIPELINES[mode]:
        raise ValueError(f"Unsupported pipeline '{pipeline}' for mode '{mode}'. Valid: {SUPPORTED_PIPELINES[mode]}")

    seed = int(recipe.get("seed", 42))
    nsfw = bool(recipe.get("nsfw", False))
    # Five of the person's own; the LoRAs a pipeline needs itself come on top and never push one out.
    loras = list(recipe.get("loras") or [])[:5]
    routing_note: str | None = None
    if bool(recipe.get("auto_route") or recipe.get("auto_route_loras")):
        pipeline, routing_note = resolve_auto_pipeline(mode, pipeline, loras)

    aspect = recipe.get("aspect") or ("sheet" if mode == "sheet" else "1:1")
    megapixels = float(recipe.get("megapixels", 1.0))
    auto_src = recipe.get("source_image") if (mode == "edit" and not recipe.get("source_image_b") and not recipe.get("width") and not recipe.get("height")) else None
    width, height = resolve_dimensions(aspect, recipe.get("width"), recipe.get("height"), megapixels, auto_source_image=auto_src)
    if pipeline in ("anima", "anima_pose", "anima_inpaint"):
        width, height = _anima_dimensions(width, height)
    grounding_px = recipe.get("grounding_px")
    if grounding_px is None:
        grounding_px = 0 if mode == "sheet" else 1024

    compiled_prompt = compile_prompt_spec(
        prompt=str(recipe.get("prompt") or recipe.get("prompt_en") or ""),
        prompt_zh=recipe.get("prompt_zh"),
        negative_prompt=recipe.get("negative_prompt"),
        style_id=recipe.get("style_id"),
        loras=loras,
        mode=mode,
        pipeline=pipeline,
        nsfw=nsfw,
        cfg=recipe.get("cfg"),
        width=width,
        height=height,
        grounding_px=grounding_px,
        catalog=catalog,
        sheet_notes=str(recipe.get("sheet_notes") or ""),
        preset_id=recipe.get("preset_id"),
        visual_blocks=recipe.get("visual_blocks"),
        artists=recipe.get("artists"),
        anima_tags=recipe.get("anima_tags"),
    )

    p_en = compiled_prompt["prompt_en"]
    p_zh = compiled_prompt["prompt_zh"]
    p_anima = (compiled_prompt.get("prompt_anima") or "").strip() or p_en
    neg_en = compiled_prompt["negative_en"]
    neg_zh = compiled_prompt["negative_zh"]
    fallback_neg_anima = (
        str(recipe["negative_prompt"]).strip()
        if recipe.get("negative_prompt") is not None and str(recipe["negative_prompt"]).strip()
        else ANIMA_DEFAULT_NEGATIVE
    )
    neg_anima = (compiled_prompt.get("negative_anima") or "").strip() or fallback_neg_anima
    src_a = recipe.get("source_image") or "input_a.png"
    src_b = recipe.get("source_image_b")
    mask_img = recipe.get("mask_image")
    stages: list[dict[str, Any]] = []
    postprocess: dict[str, Any] = {"color_match": None, "pixel": None, "sheet_slice": False, "ui": None}

    if mode == "concept":
        if pipeline == "krea2":
            stages.append(_build_krea2_t2i_stage(
                p_en, neg_en, width, height, seed,
                steps=int(recipe.get("steps", 8)), cfg=float(recipe.get("cfg", 1.0)),
                loras=_filter_loras_for_family(loras, "krea2"), nsfw=nsfw,
                use_conditioning_rebalance=bool(recipe.get("conditioning_rebalance", False)),
                checkpoint=recipe.get("checkpoint"),
            ))
        elif pipeline == "moss":
            stages.append(_build_moss_t2i_stage(
                p_zh, neg_zh, width, height, seed,
                steps=int(recipe.get("steps", 35)), cfg=float(recipe.get("cfg", 3.0)),
                loras=_filter_loras_for_family(loras, "moss"),
                fast_8step=bool(recipe.get("fast_8step", False)), nsfw=nsfw,
                checkpoint=recipe.get("checkpoint"),
            ))
        elif pipeline == "zimage":
            z_loras = _filter_loras_for_family(loras, "zimage")
            wants_turbo = any(str(l.get("base_variant", "")).lower() == "turbo" for l in z_loras)
            ckpt = recipe.get("checkpoint") or ("z_image_turbo_int8_convrot.safetensors" if wants_turbo else None)
            is_turbo = bool(ckpt and "turbo" in ckpt.lower())
            stages.append(_build_zimage_t2i_stage(
                p_zh, neg_zh, width, height, seed,
                steps=int(recipe.get("steps", 8 if is_turbo else 25)),
                cfg=float(recipe.get("cfg", 1.0 if is_turbo else 4.0)),
                loras=z_loras,
                fast_8step=False if is_turbo else bool(recipe.get("fast_8step", False)),
                checkpoint=ckpt,
            ))
        elif pipeline == "anima":
            stages.append(_build_anima_t2i_stage(
                p_anima, neg_anima, width, height, seed,
                steps=recipe.get("steps"), cfg=recipe.get("cfg"),
                loras=loras,
                fast_8step=bool(recipe.get("fast_8step", False)),
                checkpoint=recipe.get("checkpoint"),
            ))
        elif pipeline == "moss+krea2":
            stages.append(_build_moss_t2i_stage(
                p_zh, neg_zh, width, height, seed,
                steps=int(recipe.get("moss_steps", 35)), cfg=float(recipe.get("moss_cfg", 3.0)),
                loras=_filter_loras_for_family(loras, "moss", strict=True),
                fast_8step=bool(recipe.get("fast_8step", False)), nsfw=nsfw,
            ))
            stages.append(_build_krea2_refine_stage(
                "__STAGE_0_OUTPUT__", p_en, neg_en, seed + 1,
                loras=_filter_loras_for_family(loras, "krea2"),
                scale_by=float(recipe.get("scale_by", 2.0)),
                steps=9, start_at_step=int(recipe.get("refine_start_step", 6)),
                sampler_name="euler", scheduler="beta", nsfw=nsfw,
            ))
            postprocess["color_match"] = {"method": "mkl", "strength": 0.55}
        elif pipeline == "zimage+krea2":
            stages.append(_build_zimage_t2i_stage(
                p_zh, neg_zh, width, height, seed,
                steps=int(recipe.get("zimage_steps", 25)), cfg=float(recipe.get("zimage_cfg", 4.0)),
                loras=_filter_loras_for_family(loras, "zimage", strict=True),
                fast_8step=bool(recipe.get("fast_8step", False)),
            ))
            stages.append(_build_krea2_refine_stage(
                "__STAGE_0_OUTPUT__", p_en, neg_en, seed + 1,
                loras=_filter_loras_for_family(loras, "krea2"),
                use_sr_4x=True, target_mp=float(recipe.get("target_mp", 12.0)),
                steps=9, start_at_step=6, sampler_name="euler_ancestral", scheduler="simple", nsfw=nsfw,
            ))
            postprocess["color_match"] = {"method": "mkl", "strength": 0.65}
        elif pipeline == "krea2+zimage":
            full_polish = bool(recipe.get("full_image_polish", False))
            stages.append(_build_krea2_t2i_stage(
                p_en, neg_en, width, height, seed,
                steps=int(recipe.get("steps", 8)), cfg=1.0,
                loras=_filter_loras_for_family(loras, "krea2"),
                nsfw=nsfw, use_conditioning_rebalance=True,
            ))
            z_denoise = float(recipe.get("polish_denoise", 0.25)) if full_polish else float(recipe.get("face_denoise", 0.32))
            z_steps = int(recipe.get("polish_steps", 14)) if full_polish else int(recipe.get("face_steps", 18))
            stages.append(_build_zimage_t2i_stage(
                p_zh, neg_zh, width, height, seed + 1,
                steps=z_steps, cfg=float(recipe.get("face_cfg", 3.0)),
                loras=_filter_loras_for_family(loras, "zimage", strict=True),
                input_image="__STAGE_0_OUTPUT__", denoise=z_denoise,
                fast_8step=bool(recipe.get("fast_8step", False)) if full_polish else False,
            ))
            stages[-1]["face_roi_only"] = False if full_polish else bool(recipe.get("face_roi_only", True))
            stages[-1]["full_image_polish"] = full_polish
            postprocess["color_match"] = {"method": "mkl", "strength": 0.45 if full_polish else 0.5}

    elif mode == "style":
        if pipeline == "krea2_style_ref":
            stages.append(_build_krea2_style_ref_stage(
                src_a, p_en, width, height, seed,
                steps=int(recipe.get("steps", 8)),
                loras=_filter_loras_for_family(loras, "krea2"),
                nsfw=nsfw,
            ))
        else:
            stages.append(_build_moss_t2i_stage(
                p_zh, neg_zh, width, height, seed, steps=25, cfg=3.0,
                loras=_filter_loras_for_family(loras, "moss", strict=True),
                nsfw=nsfw,
            ))
            stages.append(_build_krea2_refine_stage(
                "__STAGE_0_OUTPUT__", p_en, neg_en, seed + 1,
                loras=_filter_loras_for_family(loras, "krea2"),
                scale_by=float(recipe.get("scale_by", 1.5)), steps=9, start_at_step=5, nsfw=nsfw,
            ))
            postprocess["color_match"] = {"method": "mkl", "strength": 0.4}

    elif mode == "sheet":
        edit_lora = "QuadView_krea2_v1.safetensors" if pipeline == "krea2_quadview" else "krea2_identity_edit_v2_r64.safetensors"
        stages.append(_build_krea2_edit_stage(
            src_a, p_en, width=width, height=height, seed=seed,
            steps=int(recipe.get("steps", 10)),
            loras=_filter_loras_for_family(loras, "krea2"),
            ref_boost=float(recipe.get("ref_boost", 1.2)),
            ref_position="beside (right of target)",
            grounding_px=int(grounding_px),
            edit_lora=edit_lora, nsfw=nsfw, prefix="silent_cartographer_sheet",
        ))
        postprocess["sheet_slice"] = bool(recipe.get("auto_slice", True))

    elif mode == "edit":
        if pipeline == "moss_edit":
            stages.append(_build_moss_edit_stage(
                src_a, p_zh, neg_zh, width, height, seed,
                steps=int(recipe.get("steps", 30)),
                source_image_b=src_b,
                mask_image=mask_img,
                fast_8step=bool(recipe.get("fast_8step", False)),
                loras=_filter_loras_for_family(loras, "moss"),
            ))
        elif pipeline == "anima_inpaint":
            stages.append(_build_anima_inpaint_stage(
                src_a, p_anima, neg_anima, width, height, seed,
                steps=recipe.get("steps"), cfg=recipe.get("cfg"),
                loras=loras,
                mask_image=mask_img,
                denoise=recipe.get("denoise"),
                use_lllite_inpaint=bool(recipe.get("use_lllite_inpaint", False)),
                control_strength=float(recipe.get("control_strength", 1.0)),
                fast_8step=bool(recipe.get("fast_8step", False)),
                checkpoint=recipe.get("checkpoint"),
            ))
        elif pipeline == "krea2_inpaint":
            stages.append(_build_krea2_edit_stage(
                src_a, p_en, width, height, seed, steps=int(recipe.get("steps", 10)),
                loras=_filter_loras_for_family(loras, "krea2"),
                mask_image=mask_img, ref_boost=float(recipe.get("ref_boost", 1.2)),
                grounding_px=int(grounding_px), edit_lora="krea2_inpaint_edit_v2_17500.safetensors", nsfw=nsfw,
            ))
        else:
            edit_lora = "krea2_general_edit_v2_r64.safetensors" if recipe.get("edit_kind") == "general" else "krea2_identity_edit_v2_r64.safetensors"
            stages.append(_build_krea2_edit_stage(
                src_a, p_en, width, height, seed, steps=int(recipe.get("steps", 10)),
                loras=_filter_loras_for_family(loras, "krea2"),
                source_image_b=src_b, mask_image=mask_img,
                ref_boost=float(recipe.get("ref_boost", 4.0)),
                ref_boost_a=float(recipe.get("ref_boost_a", 1.0)),
                ref_position="beside (right of target)" if src_b else "aligned (trained)",
                ref_position_a="aligned (trained)",
                grounding_px=int(grounding_px), edit_lora=edit_lora, nsfw=nsfw,
            ))

    elif mode == "pose":
        if pipeline == "moss_depth":
            stages.append(_build_moss_t2i_stage(
                p_zh, neg_zh, width, height, seed, steps=int(recipe.get("steps", 25)), cfg=float(recipe.get("cfg", 3.0)),
                loras=[{"filename": "moss_image_color_depth_control.safetensors", "strength": 1.0}] + _filter_loras_for_family(loras, "moss"),
                fast_8step=bool(recipe.get("fast_8step", False)),
                depth_image=src_a,
                control_strength=float(recipe.get("control_strength", 0.85)),
                nsfw=nsfw, prefix="silent_cartographer_moss_pose",
            ))
        elif pipeline == "anima_pose":
            stages.append(_build_anima_control_stage(
                src_a, p_anima, neg_anima, width, height, seed,
                steps=recipe.get("steps"), cfg=recipe.get("cfg"),
                loras=loras,
                control_type=str(recipe.get("control_type") or "pose"),
                control_strength=float(recipe.get("control_strength", 0.85)),
                start_percent=float(recipe.get("start_percent", 0.0)),
                end_percent=float(recipe.get("end_percent", 1.0)),
                fast_8step=bool(recipe.get("fast_8step", False)),
                checkpoint=recipe.get("checkpoint"),
                prefix="silent_cartographer_anima_pose",
            ))
        else:
            stages.append(_build_zimage_t2i_stage(
                p_zh, neg_zh, width, height, seed,
                steps=int(recipe.get("steps", 8)),
                cfg=float(recipe.get("cfg", 1.0)),
                loras=_filter_loras_for_family(loras, "zimage", strict=(pipeline == "zimage_pose+krea2")),
                fast_8step=False,
                pose_image=src_a,
                control_strength=float(recipe.get("control_strength", 0.75)),
                checkpoint=recipe.get("checkpoint") or "z_image_turbo_int8_convrot.safetensors",
                prefix="silent_cartographer_pose",
            ))
            if pipeline == "zimage_pose+krea2":
                stages.append(_build_krea2_refine_stage(
                    "__STAGE_0_OUTPUT__", p_en, neg_en, seed + 1,
                    loras=_filter_loras_for_family(loras, "krea2"),
                    scale_by=1.5, steps=9, start_at_step=6, nsfw=nsfw,
                ))
                postprocess["color_match"] = {"method": "mkl", "strength": 0.6}

    elif mode == "pixel":
        grid = int(recipe.get("pixel_grid", 64))
        pixel_lora = PIXEL_LORAS.get(grid, PIXEL_LORAS[64])
        eff_loras = [{"filename": pixel_lora, "strength": float(recipe.get("pixel_lora_strength", 0.95))}] + _filter_loras_for_family(loras, "krea2")
        stages.append(_build_krea2_t2i_stage(
            p_en, neg_en, width=1024, height=1024, seed=seed, steps=int(recipe.get("steps", 8)), cfg=1.0,
            loras=eff_loras, nsfw=nsfw, prefix=f"silent_cartographer_pixel{grid}",
        ))
        postprocess["pixel"] = {
            "target_size": grid,
            "max_colors": int(recipe.get("max_colors", 32)),
            "remove_bg": bool(recipe.get("remove_bg", True)),
            "preview_scale": int(recipe.get("preview_scale", 4)),
            "palette": recipe.get("palette"),
        }

    elif mode == "ui":
        stages, postprocess["ui"] = _build_ui_stages(recipe, pipeline, compiled_prompt, seed, nsfw, loras)
        first = next(n["inputs"] for n in stages[0]["graph"].values() if n["class_type"].startswith("Empty"))
        width, height = first["width"], first["height"]

    elif mode == "upscale":
        krea_loras = _filter_loras_for_family(loras, "krea2")
        if pipeline == "krea2_dual_15x":
            stages.append(_build_krea2_dual_pass_stage(
                p_en, width, height, seed, krea_loras,
                source_image=recipe.get("source_image"),
                scale_by=float(recipe.get("scale_by", 1.5)), nsfw=nsfw,
            ))
            postprocess["color_match"] = {"method": "mkl", "strength": 0.5}
        elif pipeline == "usdu_4k":
            stages.append(_build_usdu_stage(
                src_a, p_en, neg_en, seed, scale_by=float(recipe.get("scale_by", 2.0)), loras=krea_loras, nsfw=nsfw,
            ))
            postprocess["color_match"] = {"method": "mkl", "strength": 0.7}
        else:
            stages.append(_build_krea2_refine_stage(
                src_a, p_en, neg_en, seed, krea_loras,
                use_sr_4x=True, target_mp=float(recipe.get("target_mp", 12.0)),
                steps=9, start_at_step=6, sampler_name="euler_ancestral", scheduler="simple", nsfw=nsfw,
                prefix="silent_cartographer_4k_refine",
            ))
            postprocess["color_match"] = {"method": "mkl", "strength": 0.65}

    # Parts and icons of one run use the same models, so nothing is unloaded between them.
    vram_flush_barriers = 0 if mode == "ui" else max(0, len(stages) - 1)
    return {
        "schema_version": 1,
        "mode": mode,
        "pipeline": pipeline,
        "routing_note": routing_note,
        "width": width,
        "height": height,
        "seed": seed,
        "nsfw": nsfw,
        "compiled_prompt": compiled_prompt,
        "stages": stages,
        "vram_flush_barriers": vram_flush_barriers,
        "cross_vae_handoff": len({s["vae"] for s in stages}) > 1,
        "postprocess": postprocess,
    }


def compile_strength_sweep(
    recipe: dict[str, Any],
    lora_id: str,
    strengths: list[float] | None = None,
    catalog: StyleCatalog | None = None,
) -> list[dict[str, Any]]:
    """Compile a fixed-seed LoRA strength sweep (defaults to [0.0, 0.5, 0.8, 1.1])."""
    levels = list(strengths) if strengths else [0.0, 0.5, 0.8, 1.1]
    seed = int(recipe.get("seed", 42))
    base_loras = [dict(item) for item in (recipe.get("loras") or [])]

    def _matches(item: dict[str, Any]) -> bool:
        return lora_id in (
            str(item.get("id") or ""),
            str(item.get("filename") or ""),
            str(item.get("name") or ""),
        )

    results: list[dict[str, Any]] = []
    for raw_strength in levels:
        strength = float(raw_strength)
        next_loras: list[dict[str, Any]] = []
        matched = False
        for item in base_loras:
            if _matches(item):
                matched = True
                if strength > 0.0:
                    updated = dict(item)
                    updated["strength"] = strength
                    next_loras.append(updated)
            else:
                next_loras.append(dict(item))
        if not matched and strength > 0.0:
            next_loras.append({"id": lora_id, "filename": lora_id, "strength": strength})

        variant = dict(recipe)
        variant["seed"] = seed
        variant["loras"] = next_loras
        compiled = compile_recipe(variant, catalog=catalog)
        compiled["sweep_meta"] = {"lora_id": lora_id, "strength": strength, "seed": seed}
        compiled["recipe"] = variant
        results.append(compiled)
    return results


def compile_vary_recipes(
    recipe: dict[str, Any],
    count: int = 2,
    strategy: str = "safe_creative",
) -> list[dict[str, Any]]:
    """Generate deterministic recipe variations respecting per-engine CFG/step guardrails."""
    n = max(1, min(8, int(count)))
    base_seed = int(recipe.get("seed", 42))
    mode = recipe.get("mode", "concept")
    pipeline = recipe.get("pipeline") or SUPPORTED_PIPELINES.get(mode, ["moss+krea2"])[0]
    strat = (strategy or "safe_creative").strip().lower()

    out: list[dict[str, Any]] = []
    for idx in range(n):
        variant = dict(recipe)
        seed_stride = 1009 if strat == "bold_explore" else 101
        variant["seed"] = base_seed + seed_stride * (idx + 1)

        if strat != "seed_only":
            step_delta = (2 if idx % 2 == 0 else -2) if strat == "bold_explore" else (1 if idx % 2 == 0 else 0)
            if "steps" in variant and variant["steps"] is not None:
                variant["steps"] = max(4, int(variant["steps"]) + step_delta)

            if pipeline == "krea2+zimage":
                if variant.get("full_image_polish"):
                    base_d = float(variant.get("polish_denoise", 0.25))
                    delta = 0.03 * (1 if idx % 2 == 0 else -1)
                    variant["polish_denoise"] = round(min(0.45, max(0.12, base_d + delta)), 2)
                else:
                    base_d = float(variant.get("face_denoise", 0.32))
                    delta = 0.03 * (1 if idx % 2 == 0 else -1)
                    variant["face_denoise"] = round(min(0.50, max(0.18, base_d + delta)), 2)
            elif pipeline in ("anima", "anima_pose", "anima_inpaint") and not variant.get("fast_8step"):
                base_cfg = float(variant.get("cfg", 4.5))
                delta = 0.3 * (1 if idx % 2 == 0 else -1)
                variant["cfg"] = round(min(5.0, max(3.0, base_cfg + delta)), 2)
            elif pipeline in ("moss", "zimage") and not variant.get("fast_8step"):
                base_cfg = float(variant.get("cfg", 3.0 if pipeline == "moss" else 4.0))
                delta = 0.3 * (1 if idx % 2 == 0 else -1)
                variant["cfg"] = round(min(6.0, max(1.5, base_cfg + delta)), 2)

        variant["vary_meta"] = {"index": idx, "strategy": strat, "base_seed": base_seed}
        out.append(variant)
    return out
