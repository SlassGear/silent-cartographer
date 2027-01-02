"""Universal LoRA Hub: slassgear.com remote registry, generic URL resolver/installer, safetensors compatibility auditor, and trainer kit exporter."""

from __future__ import annotations

import itertools
import json
import os
import re
import shutil
import struct
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterable

import yaml

from libkakunouko import KitError

from .models import ModelStore, detect_hardware, inspect_safetensors_header, sha256_file
from .store import StudioStore

DEFAULT_REGISTRY_URL = "https://slassgear.com/silent-cartographer/loras-registry.json"
REPO_ROOT = Path(__file__).resolve().parents[2]
LOCAL_SEED_REGISTRY_PATH = REPO_ROOT / "registry" / "loras-registry.json"

CANDIDATE_CATALOG_PATHS = [
    Path(__file__).resolve().parent / "data" / "candidate_loras.json",
    Path(__file__).resolve().parent / "data" / "candidate_loras_batch2.json",
    Path(__file__).resolve().parent / "data" / "candidate_loras_batch3_hf.json",
]

PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
UNSAFE_WEIGHT_EXTENSIONS = {".ckpt", ".pt", ".pth", ".bin", ".pkl", ".pickle"}

KNOWN_LORA_METADATA: dict[str, dict[str, Any]] = {
    "krea2_style_reference.safetensors": {"family": "krea2", "base_variant": "default", "category": "style", "trigger_word": "", "strength": 1.0, "license": "krea-2-community"},
    "k2-pixel32.safetensors": {"family": "krea2", "base_variant": "default", "category": "pixel", "trigger_word": "pixel art, 32x32", "strength": 0.95, "license": "mit"},
    "k2-pixel64.safetensors": {"family": "krea2", "base_variant": "default", "category": "pixel", "trigger_word": "pixel art, 64x64", "strength": 0.95, "license": "mit"},
    "k2-pixel128.safetensors": {"family": "krea2", "base_variant": "default", "category": "pixel", "trigger_word": "pixel art, 128x128", "strength": 0.95, "license": "mit"},
    "krea2_identity_edit_v2_r64.safetensors": {"family": "krea2", "base_variant": "default", "category": "edit", "trigger_word": "", "strength": 1.0, "license": "non-commercial"},
    "krea2_general_edit_v2_r64.safetensors": {"family": "krea2", "base_variant": "default", "category": "edit", "trigger_word": "", "strength": 1.0, "license": "non-commercial"},
    "krea2_inpaint_edit_v2_17500.safetensors": {"family": "krea2", "base_variant": "default", "category": "inpaint", "trigger_word": "", "strength": 1.0, "license": "krea-2-community"},
    "QuadView_krea2_v1.safetensors": {"family": "krea2", "base_variant": "default", "category": "character", "trigger_word": "Character Sheet", "strength": 1.0, "license": "community"},
    "moss_image_edit_lora_rank_64_bf16.safetensors": {"family": "moss", "base_variant": "default", "category": "edit", "trigger_word": "", "strength": 1.0, "license": "apache-2.0"},
    "moss_image_color_depth_control.safetensors": {"family": "moss", "base_variant": "default", "category": "control", "trigger_word": "", "strength": 1.0, "license": "apache-2.0"},
    "moss_image_sft_8steps_dmd_lora.safetensors": {"family": "moss", "base_variant": "default", "category": "speed", "trigger_word": "", "strength": 1.0, "license": "apache-2.0"},
    "Z-Image-Fun-Lora-Distill-8-Steps-2602-ComfyUI.safetensors": {"family": "zimage", "base_variant": "default", "category": "speed", "trigger_word": "", "strength": 0.85, "license": "apache-2.0"},
    "MOSS-Image-NSFW-Uncensored-LoRA-ComfyUI.safetensors": {"family": "moss", "base_variant": "default", "category": "nsfw", "trigger_word": "moss_xvstyle", "strength": 0.9, "license": "apache-2.0", "nsfw": True},
    "anima-turbo-lora-v0.2.safetensors": {"family": "anima", "base_variant": "default", "category": "speed", "trigger_word": "", "strength": 0.85, "license": "circlestone-nc-v1.2", "is_distill": True},
}


def load_candidate_catalog() -> list[dict[str, Any]]:
    """Load staged candidate LoRAs (for legacy promote CLI compatibility)."""
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for p in CANDIDATE_CATALOG_PATHS:
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        batch_num = int(data.get("batch", 1))
        for c in data.get("candidates", []):
            cid = c.get("id")
            if cid and cid not in seen:
                seen.add(cid)
                items.append({"batch": batch_num, **c})
    return items


def _known_metadata_lookup() -> dict[str, dict[str, Any]]:
    merged = dict(KNOWN_LORA_METADATA)
    # Enrich lookup from local registry seed if present (metadata only; never auto-installs!)
    if LOCAL_SEED_REGISTRY_PATH.exists():
        try:
            reg = json.loads(LOCAL_SEED_REGISTRY_PATH.read_text(encoding="utf-8"))
            for item in reg.get("loras", []):
                fname = item.get("filename")
                if fname and fname not in merged:
                    merged[fname] = {
                        "display_name": item.get("name_zh") or item.get("name_en") or Path(fname).stem,
                        "family": item.get("family", "krea2"),
                        "base_variant": item.get("base_variant", "default"),
                        "category": item.get("category", "style"),
                        "trigger_word": item.get("trigger_word", ""),
                        "strength": float(item.get("recommended_strength", 0.85)),
                        "license": item.get("license", "community"),
                        "nsfw": bool(item.get("nsfw", False)),
                        "source_url": item.get("source_url", ""),
                        "repo": item.get("repo", ""),
                    }
        except Exception:
            pass
    for c in load_candidate_catalog():
        fname = c.get("local_filename")
        if fname and fname not in merged:
            fam_raw = str(c.get("family", "krea2"))
            merged[fname] = {
                "display_name": c.get("name_zh") or c.get("name_en") or Path(fname).stem,
                "family": "zimage" if fam_raw.startswith("zimage") else fam_raw,
                "base_variant": "turbo" if fam_raw == "zimage_turbo" else "default",
                "category": c.get("category", "style"),
                "trigger_word": c.get("trigger_word", ""),
                "strength": float(c.get("recommended_strength", 0.85)),
                "license": c.get("license", "community"),
                "nsfw": bool(c.get("nsfw_capable", False)),
            }
    return merged


def audit_lora_safetensors(path: Path | str) -> dict[str, Any]:
    """Safely inspect a .safetensors LoRA header for security, rank, family, and ComfyUI key compatibility."""
    p = Path(path)
    base_hdr = inspect_safetensors_header(p)  # enforces .safetensors extension & valid header
    with p.open("rb") as f:
        hlen = struct.unpack("<Q", f.read(8))[0]
        hdr = json.loads(f.read(hlen).decode("utf-8"))
    meta = hdr.pop("__metadata__", {}) or {}

    ranks: set[int] = set()
    prefixes: set[str] = set()
    all_keys = [k for k, v in hdr.items() if isinstance(v, dict)]
    for k in all_keys:
        parts = k.split(".")
        prefixes.add(".".join(parts[:2]) if len(parts) >= 2 else parts[0])
        shape = hdr[k].get("shape") or []
        if len(shape) == 2 and any(t in k for t in ("lora_A", "lora_down", "lora_a")):
            ranks.add(min(shape))

    pref_list = sorted(prefixes)
    joined_keys = " ".join(all_keys[:40]).lower()
    has_peft_base = bool(all_keys) and all(k.startswith("base_model.model") for k in all_keys[:20])
    has_known_comfy = any(
        any(p_str.startswith(ok_p) for ok_p in (
            "diffusion_model.", "transformer.", "lora_unet", "context_refiner.", "layers.", "blocks.",
        ))
        for p_str in pref_list
    )

    if has_peft_base:
        compat_status = "warning"
        compat_note = (
            "Detected raw PEFT 'base_model.model.*' key prefix. ComfyUI's LoraLoaderModelOnly may skip these weights "
            "(Delta 0%). Prefer a '*-comfy.safetensors' file in the repo if available."
        )
    elif has_known_comfy or not all_keys:
        compat_status = "ok"
        compat_note = "ComfyUI LoRA key format verified."
    else:
        compat_status = "unknown"
        compat_note = f"Uncommon tensor prefix ({pref_list[:2]}); run Quick A/B Test to confirm effect."

    # Refine family detection from key layout if generic header inspection returned unknown
    det_fam = base_hdr.get("family") or "unknown"
    meta_arch_low = str(meta.get("modelspec.architecture") or meta.get("ss_base_model_version") or "").lower()
    if det_fam == "unknown":
        if "anima" in meta_arch_low or "cosmos" in meta_arch_low or "anima" in p.name.lower() or "llm_adapter" in joined_keys:
            det_fam = "anima"
        elif "txtfusion" in joined_keys or "diffusion_model.blocks" in joined_keys or "transformer.final_layer" in joined_keys:
            det_fam = "krea2"
        elif "context_refiner" in joined_keys or "adaLN_modulation".lower() in joined_keys:
            det_fam = "zimage"
        elif "diffusion_model.layers" in joined_keys or "lora_unet_layers" in joined_keys:
            # Distinguish MOSS (504/756 tensors, 36 layers) vs Z-Image (480 tensors, 30 layers)
            det_fam = "moss" if len(all_keys) >= 500 and "layers.35" in " ".join(all_keys) else "zimage"

    return {
        "valid": True,
        "size_mb": round(p.stat().st_size / 1e6, 2),
        "tensor_count": len(all_keys),
        "ranks": sorted(ranks)[:4],
        "rank_hint": ",".join(str(r) for r in sorted(ranks)[:3]),
        "sample_prefixes": pref_list[:5],
        "detected_family": det_fam,
        "trigger_words": base_hdr.get("trigger_words", []),
        "compat_status": compat_status,
        "compat_note": compat_note,
        "meta_arch": meta.get("modelspec.architecture") or meta.get("ss_base_model_version") or "",
    }


def _infer_family_and_variant(*texts: str) -> tuple[str, str]:
    blob = " ".join(t or "" for t in texts).lower()
    if any(k in blob for k in ("anima-aesthetic", "anima-turbo", "wai-anima", "circlestone-labs/anima", "anima_lora", "anima-lora")):
        return ("anima", "default")
    if re.search(r"\banima\b", blob):
        return ("anima", "default")
    if any(k in blob for k in ("moss-image", "moss_image", "openmoss", "moss_", "moss-")) or re.search(r"\bmoss\b", blob):
        return ("moss", "default")
    if any(k in blob for k in ("z-image-turbo", "z_image_turbo", "zit", "zimageturbo")):
        return ("zimage", "turbo")
    if any(k in blob for k in ("z-image", "z_image", "zimage", "lumina2")):
        return ("zimage", "default")
    if any(k in blob for k in ("krea-2-raw", "krea2raw", "krea2_raw")):
        return ("krea2", "raw")
    if any(k in blob for k in ("krea-2", "krea2", "krea_2", "k2-")):
        return ("krea2", "default")
    return ("krea2", "default")


def _sanitize_filename(name: str, fallback_prefix: str = "custom_lora") -> str:
    base = Path(urllib.parse.unquote(name)).name
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    if not safe:
        safe = f"{fallback_prefix}.safetensors"
    if not safe.lower().endswith(".safetensors"):
        safe += ".safetensors"
    return safe


def parse_lora_url(url: str) -> dict[str, Any]:
    """Parse HuggingFace, HF-Mirror, ModelScope, or direct .safetensors URLs into structured locator fields."""
    raw = url.strip()
    if not raw:
        raise ValueError("URL cannot be empty")
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// or https:// LoRA URLs are supported")

    host = (parsed.netloc or "").lower()
    path_parts = [urllib.parse.unquote(p) for p in parsed.path.strip("/").split("/") if p]

    # Security check for direct non-safetensors file links
    if path_parts:
        last_ext = Path(path_parts[-1]).suffix.lower()
        if last_ext in UNSAFE_WEIGHT_EXTENSIONS:
            raise ValueError(f"Blocked unsafe weight format '{last_ext}'. Only .safetensors LoRAs are allowed (zero pickle risk).")

    # 1. HuggingFace / HF-Mirror
    if any(h in host for h in ("huggingface.co", "hf-mirror.com")):
        if len(path_parts) < 2:
            raise ValueError("Invalid HuggingFace URL — expected https://huggingface.co/<owner>/<repo>")
        repo = f"{path_parts[0]}/{path_parts[1]}"
        file_path = None
        revision = "main"
        if len(path_parts) >= 5 and path_parts[2] in ("blob", "resolve", "raw"):
            revision = path_parts[3]
            file_path = "/".join(path_parts[4:])
        return {
            "platform": "huggingface",
            "repo": repo,
            "revision": revision,
            "file": file_path,
            "source_url": f"https://huggingface.co/{repo}",
            "original_url": raw,
        }

    # 2. ModelScope
    if "modelscope.cn" in host:
        parts = list(path_parts)
        if parts and parts[0] == "models":
            parts = parts[1:]
        if len(parts) < 2:
            raise ValueError("Invalid ModelScope URL — expected https://modelscope.cn/models/<owner>/<repo>")
        repo = f"{parts[0]}/{parts[1]}"
        file_path = None
        revision = "master"
        if len(parts) >= 5 and parts[2] in ("resolve", "file", "files"):
            revision = parts[3]
            file_path = "/".join(parts[4:])
        return {
            "platform": "modelscope",
            "repo": repo,
            "revision": revision,
            "file": file_path,
            "source_url": f"https://modelscope.cn/models/{repo}",
            "original_url": raw,
        }

    # 2b. Civitai (model page or direct API download endpoint)
    if any(host == h or host.endswith("." + h) for h in ("civitai.com", "civitai.red")):
        query = urllib.parse.parse_qs(parsed.query)
        ver_from_query = (query.get("modelVersionId") or query.get("versionId") or [""])[0].strip()
        # Case A: https://civitai.com/api/download/models/<ver_id>
        if len(path_parts) >= 4 and path_parts[0] == "api" and path_parts[1] == "download" and path_parts[2] == "models" and path_parts[3].isdigit():
            ver_id = path_parts[3]
            fname = _sanitize_filename(f"civitai_ver_{ver_id}.safetensors")
            return {
                "platform": "civitai",
                "repo": f"civitai/version-{ver_id}",
                "model_id": "",
                "version_id": ver_id,
                "revision": ver_id,
                "file": fname,
                "filename": fname,
                "download_url": f"https://civitai.com/api/download/models/{ver_id}",
                "needs_token": True,
                "source_url": raw,
                "original_url": raw,
            }
        # Case B: https://civitai.com/models/<model_id>[/<slug>][?modelVersionId=<ver_id>]
        if len(path_parts) >= 2 and path_parts[0] == "models" and path_parts[1].isdigit():
            model_id = path_parts[1]
            slug = path_parts[2] if len(path_parts) >= 3 else ""
            ver_id = ver_from_query if ver_from_query.isdigit() else ""
            stem = f"civ_{model_id}_{ver_id}" if ver_id else (f"civ_{model_id}_{slug}" if slug else f"civ_{model_id}")
            fname = _sanitize_filename(f"{stem}.safetensors")
            canonical_src = (
                f"https://civitai.com/models/{model_id}?modelVersionId={ver_id}"
                if ver_id
                else f"https://civitai.com/models/{model_id}"
            )
            return {
                "platform": "civitai",
                "repo": f"civitai/{model_id}",
                "model_id": model_id,
                "version_id": ver_id,
                "slug": slug,
                "revision": ver_id,
                "file": fname,
                "filename": fname,
                "download_url": f"https://civitai.com/api/download/models/{ver_id}" if ver_id else "",
                "needs_token": True,
                "source_url": canonical_src,
                "original_url": raw,
            }
        raise ValueError(
            "Invalid Civitai URL — expected https://civitai.com/models/<model_id>[?modelVersionId=<ver_id>] "
            "or https://civitai.com/api/download/models/<ver_id>"
        )

    # 3. Direct HTTPS .safetensors URL (e.g. slassgear.com or custom CDN)
    if not path_parts or not path_parts[-1].lower().endswith(".safetensors"):
        raise ValueError(
            "Unsupported URL format. Provide a HuggingFace repo/file URL, ModelScope repo/file URL, Civitai model/download URL, or a direct .safetensors HTTPS link."
        )
    fname = _sanitize_filename(path_parts[-1])
    return {
        "platform": "direct",
        "repo": host,
        "revision": "",
        "file": fname,
        "source_url": raw,
        "original_url": raw,
    }


def _rank_safetensors_files(files: list[str]) -> list[str]:
    """Prefer ComfyUI-converted files (*-comfy.safetensors) and non-intermediate checkpoints."""
    def score(fn: str) -> tuple[int, int, int, str]:
        low = fn.lower()
        is_comfy = 0 if "comfy" in low else 1
        is_ckpt = 1 if ("checkpoint" in low or re.search(r"step[-_]?\d+", low)) else 0
        depth = fn.count("/")
        return (is_comfy, is_ckpt, depth, fn)
    return sorted(files, key=score)


def resolve_lora_url(url: str, *, timeout: float = 12.0) -> dict[str, Any]:
    """Inspect a LoRA URL without downloading weights; auto-detect files, family, base_variant, trigger, and license."""
    loc = parse_lora_url(url)
    platform = loc["platform"]
    repo = loc["repo"]
    explicit_file = loc["file"]

    files: list[str] = []
    trigger_word = ""
    license_name = "community"
    commercial_ok = True
    nsfw = False
    base_model_hint = ""
    stars_hint = ""
    summary = ""
    resolved_via = platform

    if platform == "huggingface":
        api_bases = ["https://hf-mirror.com", "https://huggingface.co"]
        meta_json = None
        for base in api_bases:
            try:
                req = urllib.request.Request(f"{base}/api/models/{repo}", headers={"User-Agent": "Mozilla/5.0 silent-cartographer"})
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    meta_json = json.loads(resp.read().decode("utf-8"))
                resolved_via = base
                break
            except Exception:
                continue
        if meta_json:
            if meta_json.get("gated"):
                raise ValueError(f"HuggingFace repo '{repo}' is gated/private and requires authentication.")
            all_sf = [s["rfilename"] for s in meta_json.get("siblings", []) if str(s.get("rfilename", "")).lower().endswith(".safetensors")]
            files = _rank_safetensors_files(all_sf)
            card = meta_json.get("cardData") or {}
            tags = [str(t).lower() for t in (meta_json.get("tags") or [])]
            raw_trig = card.get("instance_prompt") or card.get("trigger_word") or ""
            trigger_word = ", ".join(raw_trig) if isinstance(raw_trig, list) else str(raw_trig or "")
            license_name = str(card.get("license") or "community")
            bm = card.get("base_model") or ""
            base_model_hint = " ".join(bm) if isinstance(bm, list) else str(bm)
            nsfw = ("not-for-all-audiences" in tags) or ("nsfw" in repo.lower()) or ("nsfw" in tags)
            commercial_ok = "non-commercial" not in license_name.lower() and "nc" not in license_name.lower()
            likes = meta_json.get("likes", 0)
            dls = meta_json.get("downloads", 0)
            stars_hint = f"HF {likes}★ / {dls}↓"
            summary = f"HuggingFace repository {repo}"
        elif explicit_file:
            files = [explicit_file]
        else:
            raise RuntimeError(f"Failed to query HuggingFace metadata for '{repo}' via mirrors.")

    elif platform == "modelscope":
        try:
            req = urllib.request.Request(
                f"https://modelscope.cn/api/v1/models/{repo}/repo/files?Recursive=True",
                headers={"User-Agent": "Mozilla/5.0 silent-cartographer"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            all_sf = [f["Path"] for f in data.get("Data", {}).get("Files", []) if str(f.get("Path", "")).lower().endswith(".safetensors")]
            files = _rank_safetensors_files(all_sf)
            resolved_via = "https://modelscope.cn"
            summary = f"ModelScope repository {repo}"
            stars_hint = "ModelScope"
        except Exception as exc:
            if explicit_file:
                files = [explicit_file]
            else:
                raise RuntimeError(f"Failed to query ModelScope metadata for '{repo}': {exc}") from exc

    elif platform == "civitai":
        model_id = str(loc.get("model_id") or "")
        version_id = str(loc.get("version_id") or "")
        download_url = str(loc.get("download_url") or "")
        slug = str(loc.get("slug") or "")
        token = _load_civitai_token()
        headers = {"User-Agent": "Mozilla/5.0 silent-cartographer"}
        if token:
            headers["Authorization"] = f"Bearer {token}"

        api_data: dict[str, Any] | None = None
        api_url = (
            f"https://civitai.com/api/v1/model-versions/{version_id}"
            if version_id
            else (f"https://civitai.com/api/v1/models/{model_id}" if model_id else "")
        )
        if api_url:
            try:
                req = urllib.request.Request(api_url, headers=headers)
                with urllib.request.urlopen(req, timeout=min(timeout, 6.0)) as resp:
                    api_data = json.loads(resp.read().decode("utf-8"))
                resolved_via = "https://civitai.com/api/v1"
            except Exception:
                api_data = None

        chosen_name = ""
        if isinstance(api_data, dict):
            ver_obj = api_data
            if "modelVersions" in api_data and isinstance(api_data["modelVersions"], list) and api_data["modelVersions"]:
                ver_obj = api_data["modelVersions"][0]
                if not version_id and ver_obj.get("id"):
                    version_id = str(ver_obj["id"])
                chosen_name = str(api_data.get("name") or "")
                nsfw = bool(api_data.get("nsfw", False))
                allow_comm = api_data.get("allowCommercialUse") or []
                if isinstance(allow_comm, str):
                    allow_comm = [allow_comm]
                commercial_ok = "Image" in allow_comm or "Sell" in allow_comm
                license_name = "civitai-commercial" if commercial_ok else "civitai-noncommercial"
            else:
                model_obj = ver_obj.get("model") or {}
                chosen_name = str(model_obj.get("name") or ver_obj.get("name") or "")
                nsfw = bool(model_obj.get("nsfw", False))
                if not model_id and ver_obj.get("modelId"):
                    model_id = str(ver_obj["modelId"])

            trained = ver_obj.get("trainedWords") or []
            if isinstance(trained, list) and trained:
                trigger_word = ", ".join(str(t).strip() for t in trained if str(t).strip())
            base_model_hint = str(ver_obj.get("baseModel") or "")
            ver_files = ver_obj.get("files") or []
            sf_files = [
                f for f in ver_files
                if isinstance(f, dict) and str(f.get("name", "")).lower().endswith(".safetensors")
            ]
            if sf_files:
                files = [_sanitize_filename(str(f["name"])) for f in sf_files]
                if sf_files[0].get("downloadUrl"):
                    download_url = str(sf_files[0]["downloadUrl"])
            if not download_url and version_id:
                download_url = f"https://civitai.com/api/download/models/{version_id}"
            stars_hint = f"Civitai #{model_id}" if model_id else f"Civitai ver #{version_id}"
            summary = f"Civitai LoRA {chosen_name or repo}".strip()
        else:
            # Offline or blocked API fallback — never crash!
            resolved_via = "civitai_offline_parse"
            fallback_fn = str(loc.get("filename") or explicit_file or f"civ_{model_id or 'model'}_{version_id or 'latest'}.safetensors")
            files = [_sanitize_filename(fallback_fn)]
            if not download_url and version_id:
                download_url = f"https://civitai.com/api/download/models/{version_id}"
            stars_hint = f"Civitai #{model_id}" if model_id else f"Civitai ver #{version_id}"
            summary = (
                f"Civitai model {model_id or version_id} (offline metadata fallback; Civitai API token recommended for download)"
            )

        selected_file = files[0] if files else _sanitize_filename(str(loc.get("filename") or "civitai_lora.safetensors"))
        family, base_variant = _infer_family_and_variant(repo, slug, chosen_name, selected_file, base_model_hint, url)
        display_name = chosen_name or (slug.replace("-", " ").title() if slug else Path(selected_file).stem.replace("_", " ").strip())
        local_filename = _sanitize_filename(selected_file)
        return {
            "platform": "civitai",
            "repo": f"civitai/{model_id}" if model_id else repo,
            "model_id": model_id,
            "version_id": version_id,
            "revision": version_id,
            "source_url": loc["source_url"],
            "original_url": loc["original_url"],
            "download_url": download_url,
            "needs_token": True,
            "resolved_via": resolved_via,
            "files": files[:60],
            "selected_file": selected_file,
            "filename": local_filename,
            "display_name": display_name,
            "family": family,
            "base_variant": base_variant,
            "category": "pixel" if "pixel" in (slug + chosen_name + selected_file).lower() else ("sensual" if nsfw else "style"),
            "trigger_word": trigger_word,
            "recommended_strength": 0.9,
            "license": license_name,
            "commercial_ok": commercial_ok,
            "nsfw": nsfw,
            "stars_hint": stars_hint,
            "summary": summary,
        }

    else:
        files = [explicit_file] if explicit_file else []
        summary = f"Direct .safetensors link from {repo}"

    if explicit_file and explicit_file in files:
        selected_file = explicit_file
    elif explicit_file:
        files = [explicit_file] + [f for f in files if f != explicit_file]
        selected_file = explicit_file
    elif files:
        selected_file = files[0]
    else:
        raise ValueError(f"No .safetensors files found at {url}")

    family, base_variant = _infer_family_and_variant(repo, selected_file, base_model_hint, url)
    display_name = Path(selected_file).stem.replace("_", " ").replace("-", " ").strip()
    local_filename = _sanitize_filename(selected_file)

    return {
        "platform": platform,
        "repo": repo,
        "revision": loc["revision"],
        "source_url": loc["source_url"],
        "original_url": loc["original_url"],
        "resolved_via": resolved_via,
        "files": files[:60],
        "selected_file": selected_file,
        "filename": local_filename,
        "display_name": display_name,
        "family": family,
        "base_variant": base_variant,
        "category": "pixel" if "pixel" in (repo + selected_file).lower() else ("sensual" if nsfw else "style"),
        "trigger_word": trigger_word,
        "recommended_strength": 0.9,
        "license": license_name,
        "commercial_ok": commercial_ok,
        "nsfw": nsfw,
        "stars_hint": stars_hint,
        "summary": summary,
    }


def _download_urls(spec: dict[str, Any]) -> list[str]:
    """Where the chosen file is. kakunouko adds the mirror of Hugging Face itself."""
    platform = spec.get("source_platform") or spec.get("platform") or "direct"
    repo, file = spec.get("repo", ""), urllib.parse.quote(spec.get("file") or spec.get("selected_file") or "", safe="/")
    urls: list[str] = []
    if platform == "huggingface" and repo and file:
        urls.append(f"https://huggingface.co/{repo}/resolve/{spec.get('revision') or 'main'}/{file}")
    elif platform == "modelscope" and repo and file:
        urls.append(f"https://modelscope.cn/models/{repo}/resolve/{spec.get('revision') or 'master'}/{file}")
    elif platform == "civitai":
        if spec.get("download_url"):
            urls.append(str(spec["download_url"]))
        elif spec.get("version_id"):
            urls.append(f"https://civitai.com/api/download/models/{spec['version_id']}")
    urls += [str(u) for u in (spec.get("download_url"), "" if urls else spec.get("original_url")) if u]
    return list(dict.fromkeys(urls))


def civitai_token_path() -> Path:
    """Standard location for the user's Civitai API token (~/.config/civitai/token)."""
    return Path.home() / ".config" / "civitai" / "token"


def _mask_token(token: str) -> str:
    clean = (token or "").strip()
    if not clean:
        return ""
    if len(clean) <= 8:
        return "*" * len(clean)
    return f"{clean[:4]}…{clean[-4:]}"


def _load_civitai_token() -> str:
    env_tok = os.environ.get("CIVITAI_API_KEY", "").strip()
    if env_tok:
        return env_tok
    tok_path = civitai_token_path()
    try:
        if tok_path.exists() and tok_path.is_file():
            return tok_path.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    return ""


def get_civitai_token_status() -> dict[str, Any]:
    """Return masked Civitai API token status without EVER exposing the raw token."""
    env_tok = os.environ.get("CIVITAI_API_KEY", "").strip()
    if env_tok:
        return {"configured": True, "source": "env", "masked": _mask_token(env_tok)}
    tok_path = civitai_token_path()
    try:
        if tok_path.exists() and tok_path.is_file():
            file_tok = tok_path.read_text(encoding="utf-8").strip()
            if file_tok:
                return {"configured": True, "source": "file", "masked": _mask_token(file_tok)}
    except OSError:
        pass
    return {"configured": False, "source": "none", "masked": ""}


def set_civitai_token(token: str) -> dict[str, Any]:
    """Save (0o600 on POSIX) or clear the local Civitai API token file and return masked status."""
    cleaned = (token or "").strip()
    tok_path = civitai_token_path()
    if not cleaned:
        try:
            tok_path.unlink(missing_ok=True)
        except OSError:
            pass
        return get_civitai_token_status()
    tok_path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        try:
            os.chmod(tok_path.parent, 0o700)
        except OSError:
            pass
    fd = os.open(str(tok_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        if os.name == "posix":
            os.fchmod(fd, 0o600)
        fh = os.fdopen(fd, "w", encoding="utf-8")
    except BaseException:
        os.close(fd)
        raise
    with fh:
        fh.write(cleaned + "\n")
    return get_civitai_token_status()


CIVITAI_HOSTS = ("civitai.com", "www.civitai.com", "civitai.red", "www.civitai.red")


def _download(
    urls: list[str],
    filename: str,
    model_store: ModelStore,
    sha256: str = "",
    *,
    progress_cb: Callable[[dict[str, Any]], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("Download cancelled")
    token = _load_civitai_token()
    tokens = {host: token for host in CIVITAI_HOSTS} if token else {}
    try:
        if progress_cb is not None or cancel_event is not None:
            return model_store.kit.fetch_model(
                urls,
                f"loras/{filename}",
                progress=progress_cb,
                cancelled=cancel_event.is_set if cancel_event is not None else None,
                sha256=sha256,
                tokens=tokens,
            )
        return model_store.kit.fetch_model(urls, f"loras/{filename}", sha256=sha256, tokens=tokens)
    except KitError as exc:
        if not token and any(urllib.parse.urlparse(u).hostname in CIVITAI_HOSTS for u in urls):
            raise KitError(exc.key, f"{exc}. Civitai asks for an API key for many files: put it into ~/.config/civitai/token or CIVITAI_API_KEY", exc.values) from exc
        raise


def fetch_remote_registry(
    data_dir: Path,
    studio_store: StudioStore,
    *,
    registry_url: str | None = None,
    refresh: bool = False,
    timeout: float = 8.0,
) -> dict[str, Any]:
    """Fetch the remote LoRA store catalog from slassgear.com with local caching and offline preview fallback."""
    url = (registry_url or os.environ.get("SILENT_CARTOGRAPHER_LORA_REGISTRY_URL") or DEFAULT_REGISTRY_URL).strip()
    cache_path = Path(data_dir) / "lora_registry_cache.json"
    cache_ttl_s = 3600.0

    payload: dict[str, Any] | None = None
    source_state = "live"
    error_note = ""

    # Use fresh cache unless explicitly refreshing
    if not refresh and cache_path.exists():
        try:
            age = time.time() - cache_path.stat().st_mtime
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if age < cache_ttl_s and cached.get("registry_url") == url and cached.get("loras"):
                payload = cached
                source_state = "cached"
        except Exception:
            pass

    if payload is None:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 silent-cartographer"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            payload["registry_url"] = url
            payload["fetched_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            source_state = "live"
        except Exception as exc:
            error_note = str(exc)
            if cache_path.exists():
                try:
                    payload = json.loads(cache_path.read_text(encoding="utf-8"))
                    source_state = "cached_offline"
                except Exception:
                    payload = None
            if payload is None and LOCAL_SEED_REGISTRY_PATH.exists():
                payload = json.loads(LOCAL_SEED_REGISTRY_PATH.read_text(encoding="utf-8"))
                source_state = "local_seed_preview"
            if payload is None:
                payload = {"schema_version": 1, "provider": "slassgear.com", "registry_url": url, "categories": [], "loras": []}
                source_state = "unavailable"

    installed_map = {item["filename"]: item for item in studio_store.list_loras()}
    enriched: list[dict[str, Any]] = []
    for item in payload.get("loras", []):
        fname = item.get("filename") or _sanitize_filename(item.get("file", item.get("id", "lora")))
        digest = str(item.get("sha256") or "").lower()
        inst = installed_map.get(fname)
        if digest and (not inst or inst["sha256"] not in ("", digest)):  # Another LoRA of that name; this one may have got a free name.
            inst = next((lora for lora in installed_map.values() if lora["sha256"] == digest), None)
        enriched.append({
            **item,
            "filename": fname,
            "installed": inst is not None,
            "installed_lora_id": inst["id"] if inst else None,
            "favorite": bool(inst["favorite"]) if inst else False,
        })

    return {
        "registry_url": url,
        "provider": payload.get("provider", "slassgear.com"),
        "updated_at": payload.get("updated_at", ""),
        "source_state": source_state,
        "error": error_note,
        "categories": payload.get("categories", []),
        "count": len(enriched),
        "installed_count": sum(1 for x in enriched if x["installed"]),
        "loras": enriched,
    }


def install_lora_from_spec(
    spec: dict[str, Any],
    model_store: ModelStore,
    studio_store: StudioStore,
    *,
    favorite: bool = False,
    given: Iterable[str] = (),
    progress_cb: Callable[[dict[str, Any]], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Download unless it is there already, audit, and register a LoRA into My Library.

    `given` names the settings in `spec` that the user typed now; the others do not replace the user's earlier ones.
    """
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("Download cancelled")
    for key in ("filename", "local_filename", "file", "selected_file"):
        raw_val = str(spec.get(key) or "").strip()
        if not raw_val:
            continue
        raw_ext = Path(urllib.parse.unquote(raw_val)).suffix.lower()
        if raw_ext in UNSAFE_WEIGHT_EXTENSIONS:
            raise ValueError(
                f"Blocked unsafe weight format '{raw_ext}' ({raw_val}). Only .safetensors LoRAs are allowed (zero pickle risk)."
            )
        if raw_ext and raw_ext != ".safetensors":
            raise ValueError(
                f"Unsupported LoRA weight extension '{raw_ext}' ({raw_val}). Only .safetensors files are allowed."
            )
    fname = _sanitize_filename(spec.get("filename") or spec.get("local_filename") or spec.get("file") or "custom_lora.safetensors")
    if Path(fname).suffix.lower() != ".safetensors":
        raise ValueError(f"Refusing non-.safetensors LoRA destination: {fname}")
    prod_dir = model_store.primary_dir / "loras"
    prod_dir.mkdir(parents=True, exist_ok=True)
    wanted = str(spec.get("sha256") or "").lower()
    known = wanted or (studio_store.get_lora(fname) or {}).get("sha256")
    # Only a hash tells this LoRA from another one of the same name. Without one, a file of some size is taken for it.
    dest, there = model_store.place_for(
        "loras", fname, lambda path: bool(known) and sha256_file(path) == known or not wanted and path.stat().st_size > 100_000
    )
    if dest.suffix.lower() != ".safetensors":
        raise ValueError(f"Refusing non-.safetensors LoRA destination: {dest.name}")
    staged_cand = next(
        (
            p
            for p in (
                prod_dir / "candidates" / fname,
                prod_dir / "candidates" / "civitai_pixel" / fname,
            )
            if p.exists() and p.stat().st_size > 100_000 and (not wanted or sha256_file(p) == wanted)
        ),
        None,
    )

    used_source = "existing"
    verified: bool | None = None  # Only a download can be compared with what its source publishes.
    if there:
        used_source = "existing"
        if progress_cb is not None:
            progress_cb({"stage": "existing", "filename": dest.name, "done": True})
    elif staged_cand is not None:
        try:
            os.link(staged_cand, dest)
            used_source = "hardlinked_cache"
        except OSError:
            shutil.copy2(staged_cand, dest)
            used_source = "copied_cache"
        if progress_cb is not None:
            progress_cb({"stage": used_source, "filename": dest.name, "done": True})
    else:
        urls = _download_urls(spec)
        if not urls:
            raise ValueError("No downloadable URL resolved for this LoRA.")
        fetched = _download(
            urls,
            dest.name,
            model_store,
            str(spec.get("sha256") or ""),
            progress_cb=progress_cb,
            cancel_event=cancel_event,
        )
        used_source, dest, verified = "downloaded", Path(fetched["path"]), fetched["verified"]

    try:
        audit = audit_lora_safetensors(dest)
    except Exception:
        if used_source == "downloaded":
            try:
                dest.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    family = spec.get("family") or audit.get("detected_family") or "krea2"
    if str(family).startswith("zimage"):
        family = "zimage"
    base_variant = spec.get("base_variant") or ("turbo" if "turbo" in str(spec.get("family", "")).lower() else "default")
    trig = str(spec.get("trigger_word") or "") or ", ".join(audit.get("trigger_words", []))

    settings = {
        "display_name": spec.get("display_name") or spec.get("name_zh") or spec.get("name_en") or dest.stem,
        "family": family,
        "base_variant": base_variant,
        "category": spec.get("category") or "style",
        "trigger_word": trig,
        "recommended_strength": float(spec.get("recommended_strength") or 0.85),
        "tags": list(spec.get("tags") or [family, base_variant, spec.get("category") or "style"]),
        "nsfw": bool(spec.get("nsfw") or spec.get("nsfw_capable") or False),
    }
    digest = sha256_file(dest)
    rec = studio_store.upsert_lora(
        filename=dest.name,
        path=str(dest),
        **_keep_settings(studio_store.get_lora(dest.name), settings, given),
        # No hash for a file that may be another one: `uninstall_lora` deletes only what is known.
        sha256=digest if not there or digest == known else "",
        license_name=str(spec.get("license") or "community"),
        favorite=favorite or None,  # Not choosing it here does not take it from the favourites.
        source_url=str(spec.get("source_url") or spec.get("original_url") or ""),
        repo=str(spec.get("repo") or ""),
        compat_status=audit["compat_status"],
        compat_note=audit["compat_note"],
        size_mb=audit["size_mb"],
        rank_hint=audit["rank_hint"],
    )
    return {
        "lora": rec,
        "audit": audit,
        "used_source": used_source,
        "verified": verified,
    }


def _keep_settings(existing: dict[str, Any] | None, settings: dict[str, Any], given: Iterable[str]) -> dict[str, Any]:
    """Installing or importing a LoRA again leaves what the user set for it, except for what was `given` now."""
    if not existing:
        return settings
    # A scan of the folders filled these in; they are nobody's choice.
    scanned = existing["license"] == "custom" and not existing["source_url"]
    defaults = {"display_name": Path(existing["filename"]).stem, "family": "unknown", "base_variant": "default", "category": "style",
                "trigger_word": "", "recommended_strength": 0.85, "tags": [existing["family"], "style"], "nsfw": False}
    return {
        name: value if name in given or scanned and existing[name] == defaults[name] else existing[name]
        for name, value in settings.items()
    }


def scan_local_loras(model_store: ModelStore, studio_store: StudioStore) -> list[dict[str, Any]]:
    """Scan the loras folder of every model folder (top-level active directory only; never auto-enables candidates/ staging)."""
    discovered: list[dict[str, Any]] = []
    seen: set[str] = set()
    known_map = _known_metadata_lookup()
    for base in model_store.folders():
        lora_dir = base / "loras"
        if not lora_dir.exists():
            continue
        for fp in sorted(lora_dir.glob("*.safetensors")):
            if fp.name in seen:
                continue
            seen.add(fp.name)
            known = known_map.get(fp.name, {})
            existing = studio_store.get_lora(fp.name)
            try:
                aud = audit_lora_safetensors(fp)
            except Exception:
                aud = {"detected_family": "unknown", "trigger_words": [], "compat_status": "unknown", "compat_note": "", "size_mb": round(fp.stat().st_size / 1e6, 2), "rank_hint": ""}
            family = (existing["family"] if existing else None) or known.get("family") or aud.get("detected_family") or "unknown"
            base_variant = (existing["base_variant"] if existing else None) or known.get("base_variant") or "default"
            trigger = (existing["trigger_word"] if existing and existing["trigger_word"] else "") or known.get("trigger_word") or (", ".join(aud.get("trigger_words", [])))
            rec = studio_store.upsert_lora(
                filename=fp.name,
                path=str(fp),
                display_name=(existing["display_name"] if existing else "") or known.get("display_name") or fp.stem,
                family=family,
                base_variant=base_variant,
                category=(existing["category"] if existing else None) or known.get("category", "style"),
                trigger_word=trigger,
                recommended_strength=float(existing["recommended_strength"] if existing else known.get("strength", 0.85)),
                tags=existing["tags"] if existing else [family, known.get("category", "style")],
                sha256=existing["sha256"] if existing else "",
                license_name=(existing["license"] if existing else None) or known.get("license", "custom"),
                nsfw=bool(existing["nsfw"] if existing else known.get("nsfw", False)),
                source_url=(existing["source_url"] if existing else "") or known.get("source_url", ""),
                repo=(existing["repo"] if existing else "") or known.get("repo", ""),
                compat_status=aud.get("compat_status", "ok"),
                compat_note=aud.get("compat_note", ""),
                size_mb=float(aud.get("size_mb", 0.0)),
                rank_hint=str(aud.get("rank_hint", "")),
            )
            discovered.append(rec)
    return discovered


def import_lora(
    source_path: Path | str,
    model_store: ModelStore,
    studio_store: StudioStore,
    *,
    category: str | None = None,
    trigger_word: str | None = None,
    recommended_strength: float | None = None,
    tags: list[str] | None = None,
    mode: str = "reference",
    nsfw: bool | None = None,
    family: str | None = None,
    base_variant: str | None = None,
) -> dict[str, Any]:
    given = {
        name: value
        for name, value in {
            "category": category, "trigger_word": trigger_word, "recommended_strength": recommended_strength, "tags": tags,
            "nsfw": nsfw, "family": family, "base_variant": base_variant,
        }.items()
        if value is not None
    }
    src = Path(source_path).expanduser().resolve()
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"Weight file not found: {src}")
    ext = src.suffix.lower()
    if ext in UNSAFE_WEIGHT_EXTENSIONS or ext != ".safetensors":
        raise ValueError(
            f"Blocked unsafe or unsupported LoRA extension '{ext or 'none'}' ({src.name}). Only .safetensors LoRAs are allowed."
        )
    aud = audit_lora_safetensors(src)
    reg = model_store.register_local_weight(
        src, subdir="loras", mode=mode, known=lambda name: (studio_store.get_lora(name) or {}).get("sha256", "")
    )
    final_family = family or reg.get("family") or aud.get("detected_family") or "krea2"
    settings = {
        "display_name": Path(reg["filename"]).stem,
        "family": final_family,
        "base_variant": "default",
        "category": "style",
        "trigger_word": ", ".join(reg.get("trigger_words", [])),
        "recommended_strength": 0.85,
        "tags": [final_family, category or "style"],
        "nsfw": False,
        **given,
    }
    return studio_store.upsert_lora(
        filename=reg["filename"],
        path=reg["path"],
        **_keep_settings(studio_store.get_lora(reg["filename"]), settings, given),
        sha256=reg["sha256"],
        license_name="user-imported",
        compat_status=aud["compat_status"],
        compat_note=aud["compat_note"],
        size_mb=aud["size_mb"],
        rank_hint=aud["rank_hint"],
    )


def uninstall_lora(
    lora_id: str,
    studio_store: StudioStore,
    *,
    delete_file: bool = False,
) -> dict[str, Any]:
    lora = studio_store.get_lora(lora_id)
    path = Path(lora["path"]) if delete_file and lora and lora["path"] else None
    # A link is only ours, never the file it leads to.
    deleted_disk = path is not None and (path.is_symlink() or path.is_file())
    if deleted_disk and not path.is_symlink() and not lora["sha256"]:
        raise ValueError(f"This app only found the file and did not install it, so it is not deleted: {path}. Uninstall without deleting, and delete it yourself if you do not need it.")
    if deleted_disk and not path.is_symlink() and sha256_file(path) != lora["sha256"]:
        raise ValueError(f"This file is not the one that was installed, so it is not deleted: {path}. Uninstall without deleting, and delete it yourself if you do not need it.")
    removed = studio_store.delete_lora(lora_id)
    if deleted_disk:
        path.unlink()
    return {"removed": removed, "deleted_file": deleted_disk}


def _free_place(path: Path, content: bytes) -> Path:
    """`path`, or the next free name when something else is there: the user may have edited what was exported before."""
    for number in itertools.count(1):
        place = path if number == 1 else path.with_name(f"{path.stem}-{number}{path.suffix}")
        if not os.path.lexists(place) or place.is_file() and place.read_bytes() == content:
            return place
    raise AssertionError("unreachable")


def export_lora_training_kit(
    *,
    name: str,
    target_family: str,
    trigger_word: str,
    dataset_images: list[Path | str],
    output_dir: Path | str,
    resolution: int = 768,
    steps: int = 1500,
    rank: int = 16,
) -> dict[str, Any]:
    """Export a clean ai-toolkit / krea2edit-trainer dataset + YAML config with RTX 4070S 12GB/RAM guardrails."""
    out = Path(output_dir).expanduser().resolve()
    hw = detect_hardware()

    warnings: list[str] = []
    if target_family == "krea2" and hw["ram_gib"] and hw["ram_gib"] < 56:
        warnings.append(
            f"Detected {hw['ram_gib']} GiB RAM; local Krea 2 12B LoRA training needs ~64 GiB RAM for block-swap offload. "
            "Training locally will heavily swap (8-18h+); consider cloud GPU or training on MOSS-Image 5B / Z-Image 6B."
        )
    if resolution > 768 and hw["vram_mib"] and hw["vram_mib"] <= 13000:
        warnings.append(f"Capping local 12GB VRAM training resolution to 768 (requested {resolution}) to avoid OOM.")
        resolution = 768

    pictures = {}
    for idx, img_p in enumerate(dataset_images, 1):
        src = Path(img_p).expanduser().resolve()
        if src.exists():
            pictures[f"{idx:03d}_{src.name}"] = src
    hashes = {name: sha256_file(src) for name, src in pictures.items()}
    captions: dict[str, Path] = {}  # By picture, from earlier exports: the user may have written them.
    for number in itertools.count(1):
        # Training takes every picture in the folder, so other pictures get a folder of their own.
        ds_dir = out / ("dataset" if number == 1 else f"dataset-{number}")
        if not ds_dir.is_dir():
            break
        found = {path.name: sha256_file(path) for path in ds_dir.iterdir() if path.is_file() and not path.name.startswith(".") and (path.suffix.lower() in PICTURES or path.name in hashes)}
        if found in ({}, hashes):
            break
        captions |= {digest: caption for file, digest in found.items() if (caption := (ds_dir / file).with_suffix(".txt")).is_file()}
    ds_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for file, src in pictures.items():
        dst = ds_dir / file
        if not dst.exists():
            shutil.copy2(src, dst)
        caption = dst.with_suffix(".txt")
        if not caption.exists() and hashes[file] in captions:
            shutil.copy2(captions[hashes[file]], caption)
        elif not caption.exists():
            caption.write_text(f"{trigger_word}, high quality concept art\n", encoding="utf-8")
        copied.append(str(dst))

    base_model_map = {
        "krea2": "krea/Krea-2-Raw",
        "moss": "OpenMOSS-Team/MOSS-Image-Base",
        "zimage": "Tongyi-MAI/Z-Image",
        "anima": "circlestone-labs/Anima",
    }
    cfg = {
        "job": "extension",
        "config": {
            "name": name,
            "process": [
                {
                    "type": "sd_trainer",
                    "training_folder": str(out / "checkpoints"),
                    "device": "cuda:0",
                    "trigger_word": trigger_word,
                    "network": {"type": "lora", "linear": rank, "linear_alpha": rank},
                    "datasets": [
                        {
                            "folder_path": str(ds_dir),
                            "caption_ext": "txt",
                            "resolution": [resolution],
                            "cache_latents_to_disk": True,
                        }
                    ],
                    "train": {
                        "batch_size": 1,
                        "steps": steps,
                        "gradient_accumulation_steps": 1,
                        "lr": 1e-4,
                        "optimizer": "adamw8bit",
                        "dtype": "bf16",
                        "cache_text_embeddings": True,
                        "blocks_to_swap": 20 if target_family == "krea2" else 8,
                    },
                    "model": {
                        "name_or_path": base_model_map.get(target_family, "krea/Krea-2-Raw"),
                        "quantize": True,
                        "qtype": "qfloat8",
                        "low_vram": True,
                    },
                    "sample": {"sample_every": 0},
                }
            ],
        },
    }
    yaml_data = yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True).encode()
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(str(name).replace("\\", "/")).name).replace("..", "_").strip("._") or "lora_project"
    safe_family = re.sub(r"[^A-Za-z0-9_-]+", "_", str(target_family or "krea2")).strip("_") or "krea2"
    yaml_path = _free_place(out / f"{safe_name}_{safe_family}_lora.yaml", yaml_data)
    yaml_path.write_bytes(yaml_data)
    summary = {
        "name": name,
        "target_family": target_family,
        "trigger_word": trigger_word,
        "image_count": len(copied),
        "config_yaml": str(yaml_path),
        "dataset_dir": str(ds_dir),
        "hardware": hw,
        "warnings": warnings,
    }
    manifest = (json.dumps(summary, indent=2, ensure_ascii=False) + "\n").encode()
    _free_place(out / "training_manifest.json", manifest).write_bytes(manifest)
    return summary


def list_candidate_loras(model_store: ModelStore, studio_store: StudioStore) -> list[dict[str, Any]]:
    """Return all curated candidate LoRAs with staging/promotion status."""
    cand_dir = model_store.primary_dir / "loras" / "candidates"
    prod_dir = model_store.primary_dir / "loras"
    active_names = {item["filename"] for item in studio_store.list_loras()}
    out: list[dict[str, Any]] = []
    for c in load_candidate_catalog():
        fname = c["local_filename"]
        staged_path = cand_dir / fname
        prod_path = prod_dir / fname
        out.append({
            **c,
            "staged_downloaded": staged_path.exists() and staged_path.stat().st_size > 100_000,
            "staged_path": str(staged_path),
            "promoted": (prod_path.exists() or fname in active_names),
            "promoted_path": str(prod_path),
        })
    return out


def promote_candidate_loras(
    model_store: ModelStore,
    studio_store: StudioStore,
    candidate_ids: list[str],
    *,
    download_missing: bool = True,
) -> dict[str, Any]:
    """Promote user-approved candidate LoRAs into the model folder and register them in the studio library."""
    by_id = {c["id"]: c for c in load_candidate_catalog()}
    cand_dir = model_store.primary_dir / "loras" / "candidates"
    prod_dir = model_store.primary_dir / "loras"
    prod_dir.mkdir(parents=True, exist_ok=True)

    promoted: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for cid in candidate_ids:
        c = by_id.get(cid)
        if not c:
            errors.append({"id": cid, "error": f"Unknown candidate_id '{cid}'"})
            continue
        if not download_missing and not (prod_dir / c["local_filename"]).exists() and not (
            (cand_dir / c["local_filename"]).exists() and (cand_dir / c["local_filename"]).stat().st_size > 100_000
        ):
            errors.append({"id": cid, "error": f"Staged file not found: {cand_dir / c['local_filename']}"})
            continue
        try:
            res = install_lora_from_spec(
                {
                    **c,
                    "filename": c["local_filename"],
                    "source_url": (
                        f"https://huggingface.co/{c['repo']}"
                        if c.get("source_platform") == "huggingface"
                        else f"https://modelscope.cn/models/{c['repo']}"
                    ),
                },
                model_store,
                studio_store,
            )
            promoted.append({"id": cid, "lora": res["lora"], "audit": res["audit"]})
        except Exception as exc:
            errors.append({"id": cid, "error": str(exc)})

    return {"promoted": promoted, "errors": errors, "promoted_count": len(promoted)}


_DISTILL_MARKERS = ("8steps", "8-steps", "8_steps", "dmd", "turbo-lora", "turbo_lora", "distill")
_BUDGET_SEVERITY_ORDER = {"safe": 0, "rich": 1, "warning": 2, "overbake": 3}


def _is_distill_lora(item: dict[str, Any]) -> bool:
    if bool(item.get("is_distill")):
        return True
    if str(item.get("category") or "").lower() == "speed":
        return True
    blob = " ".join(
        str(item.get(k) or "") for k in ("id", "filename", "file", "display_name", "name_en")
    ).lower()
    return any(tok in blob for tok in _DISTILL_MARKERS)


def _budget_status(total: float) -> str:
    if total <= 1.4:
        return "safe"
    if total <= 1.55:
        return "rich"
    if total <= 1.65:
        return "warning"
    return "overbake"


def compute_lora_budget(loras: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute per-family active LoRA strength budget (excluding distill/speed LoRAs) and 1-click Auto-Balance targets."""
    by_family_indices: dict[str, list[int]] = {}
    excluded_distill: list[str] = []
    balanced: list[dict[str, Any]] = [dict(item) for item in loras]

    for idx, item in enumerate(loras):
        if item.get("enabled") is False:
            continue
        strength = float(item.get("strength", item.get("recommended_strength", 0.85)))
        if strength <= 0.0:
            continue
        label = str(item.get("filename") or item.get("id") or f"lora_{idx}")
        if _is_distill_lora(item):
            excluded_distill.append(label)
            continue
        fam_raw = str(item.get("family") or "krea2").lower()
        fam = "zimage" if fam_raw.startswith("zimage") else fam_raw
        by_family_indices.setdefault(fam, []).append(idx)

    by_family: dict[str, dict[str, Any]] = {}
    overall_status = "safe"
    max_sum = 0.0

    for fam, indices in by_family_indices.items():
        strengths = [
            float(loras[i].get("strength", loras[i].get("recommended_strength", 0.85)))
            for i in indices
        ]
        fam_sum = round(sum(strengths), 3)
        fam_status = _budget_status(fam_sum)
        if fam_sum > max_sum:
            max_sum = fam_sum
        if _BUDGET_SEVERITY_ORDER[fam_status] > _BUDGET_SEVERITY_ORDER[overall_status]:
            overall_status = fam_status

        by_family[fam] = {
            "sum_strength": fam_sum,
            "status": fam_status,
            "count": len(indices),
            "loras": [str(loras[i].get("filename") or loras[i].get("id") or f"lora_{i}") for i in indices],
        }

        if fam_sum > 1.4:
            # 1-click Auto-Balance: primary Look -> 0.75, Modifier / secondary -> 0.45, then cap total <= 1.35 if 3+ stacked
            primary_assigned = False
            proposed: list[float] = []
            for i in indices:
                role = str(loras[i].get("role_slot") or "").lower()
                if role == "modifier":
                    proposed.append(0.45)
                elif not primary_assigned and role in ("", "style", "format"):
                    proposed.append(0.75)
                    primary_assigned = True
                else:
                    proposed.append(0.45)
            # If every item was marked modifier, still promote first to 0.75 if total > 1.4
            if not primary_assigned and proposed:
                proposed[0] = 0.75
            prop_sum = sum(proposed)
            if prop_sum > 1.35:
                scale = 1.35 / prop_sum
                proposed = [max(0.15, round(val * scale, 2)) for val in proposed]
            else:
                proposed = [round(val, 2) for val in proposed]

            for i, new_val in zip(indices, proposed):
                balanced[i]["strength"] = new_val

    return {
        "status": overall_status,
        "max_sum_strength": round(max_sum, 3),
        "needs_balance": overall_status in ("warning", "overbake"),
        "by_family": by_family,
        "excluded_distill": excluded_distill,
        "balanced_loras": balanced,
    }


def recommended_test_prompt(category: str, family: str, trigger_word: str = "") -> str:
    """Return a high-signal domain-tailored prompt for Quick A/B and 4-tile Strength Sweep tests."""
    cat = (category or "distinctive").strip().lower()
    fam = (family or "krea2").strip().lower()
    if fam.startswith("zimage"):
        fam = "zimage"
    trig = (trigger_word or "").strip()

    if fam == "anima":
        if cat == "pixel":
            base = "masterpiece, best quality, 1girl, pixel art fantasy adventurer holding glowing lantern on stone bridge, crisp pixel edges, cel palette"
        else:
            base = "masterpiece, best quality, 1girl, silver hair, windblown traveler cloak, standing on sunlit stone bridge overlooking misty mountains, crisp cel shading, luminous rim light"
    elif cat == "pixel":
        if fam == "moss":
            base = "pixel art, 2D 奇幻 RPG 像素骑士角色，手持发光提灯立于石桥之上，清晰像素边缘与干净色块"
        else:
            base = "pixel art, 16-bit fantasy knight sprite holding a glowing lantern on a cobblestone bridge at twilight, crisp pixel grid silhouette"
    elif cat == "pixiv":
        if fam == "moss":
            base = "高水准二次元插画，银发少女旅人立于夕阳薄雾古桥之上，通透云海逆光、精细线稿与清透肤色"
        else:
            base = "anime key visual illustration of a silver-haired traveler standing on a sunlit shrine bridge at golden hour, expressive eyes, crisp lineart, luminous sky"
    elif cat == "photo":
        if fam == "moss":
            base = "35mm 胶片自然光写实人像摄影，年轻旅人立于晨雾古桥上，真实皮肤微质感、自然眼神光与电影级浅景深"
        else:
            base = "candid 35mm film photograph of a young traveler on a misty stone bridge at dawn, authentic skin micro-texture, natural morning rim light, shallow depth of field"
    elif cat == "sensual":
        if fam == "moss":
            base = "唯美电影感时尚人像写真，柔和暖调逆光与丝绸光泽质感，优雅姿态立于黄昏落地窗前"
        else:
            base = "editorial glamour fashion portrait in warm golden-hour rim light, flowing silk dress, dramatic soft shadows, cinematic 85mm depth of field"
    else:
        if fam == "moss":
            base = "电影级奇幻概念艺术插画，旅人手持提灯立于云雾缭绕的古老石桥上，戏剧光影与丰富艺术笔触"
        else:
            base = "atmospheric concept art of a lone traveler with a glowing lantern on an ancient stone bridge overlooking misty peaks, dramatic cinematic lighting, rich artistic texture"

    if trig and trig.lower() not in base.lower():
        return f"{trig}, {base}"
    return base
