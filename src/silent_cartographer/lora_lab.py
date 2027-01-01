"""Universal LoRA Hub: slassgear.com remote registry, generic URL resolver/installer, safetensors compatibility auditor, and trainer kit exporter."""

from __future__ import annotations

import itertools
import json
import os
import re
import shutil
import struct
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Iterable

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
    if det_fam == "unknown":
        if "txtfusion" in joined_keys or "diffusion_model.blocks" in joined_keys or "transformer.final_layer" in joined_keys:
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
    if any(k in blob for k in ("moss-image", "moss_image", "openmoss", "moss_")):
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

    # 3. Direct HTTPS .safetensors URL (e.g. slassgear.com or custom CDN)
    if not path_parts or not path_parts[-1].lower().endswith(".safetensors"):
        raise ValueError(
            "Unsupported URL format. Provide a HuggingFace repo/file URL, ModelScope repo/file URL, or a direct .safetensors HTTPS link."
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
    urls += [str(u) for u in (spec.get("download_url"), "" if urls else spec.get("original_url")) if u]
    return list(dict.fromkeys(urls))


def _load_civitai_token() -> str:
    env_tok = os.environ.get("CIVITAI_API_KEY", "").strip()
    if env_tok:
        return env_tok
    tok_path = Path.home() / ".config" / "civitai" / "token"
    try:
        if tok_path.exists() and tok_path.is_file():
            return tok_path.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    return ""


CIVITAI_HOSTS = ("civitai.com", "www.civitai.com", "civitai.red", "www.civitai.red")


def _download(urls: list[str], filename: str, model_store: ModelStore, sha256: str = "") -> dict[str, Any]:
    token = _load_civitai_token()
    try:
        return model_store.kit.fetch_model(urls, f"loras/{filename}", sha256=sha256, tokens={host: token for host in CIVITAI_HOSTS} if token else {})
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
) -> dict[str, Any]:
    """Download unless it is there already, audit, and register a LoRA into My Library.

    `given` names the settings in `spec` that the user typed now; the others do not replace the user's earlier ones.
    """
    fname = _sanitize_filename(spec.get("filename") or spec.get("local_filename") or spec.get("file") or "custom_lora.safetensors")
    prod_dir = model_store.primary_dir / "loras"
    prod_dir.mkdir(parents=True, exist_ok=True)
    wanted = str(spec.get("sha256") or "").lower()
    known = wanted or (studio_store.get_lora(fname) or {}).get("sha256")
    # Only a hash tells this LoRA from another one of the same name. Without one, a file of some size is taken for it.
    dest, there = model_store.place_for(
        "loras", fname, lambda path: bool(known) and sha256_file(path) == known or not wanted and path.stat().st_size > 100_000
    )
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
    elif staged_cand is not None:
        try:
            os.link(staged_cand, dest)
            used_source = "hardlinked_cache"
        except OSError:
            shutil.copy2(staged_cand, dest)
            used_source = "copied_cache"
    else:
        urls = _download_urls(spec)
        if not urls:
            raise ValueError("No downloadable URL resolved for this LoRA.")
        fetched = _download(urls, dest.name, model_store, str(spec.get("sha256") or ""))
        used_source, dest, verified = "downloaded", Path(fetched["path"]), fetched["verified"]

    audit = audit_lora_safetensors(dest)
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
    reg = model_store.register_local_weight(
        source_path, subdir="loras", mode=mode, known=lambda name: (studio_store.get_lora(name) or {}).get("sha256", "")
    )
    aud = audit_lora_safetensors(reg["path"])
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
    yaml_path = _free_place(out / f"{name}_{target_family}_lora.yaml", yaml_data)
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
