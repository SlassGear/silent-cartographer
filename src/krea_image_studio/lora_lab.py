"""LoRA asset library scanner, safe importer, and ai-toolkit / krea2edit-trainer YAML recipe exporter."""

from __future__ import annotations

import json
import os
import shutil
import urllib.request
from pathlib import Path
from typing import Any

import yaml

from .models import ModelStore, detect_hardware, inspect_safetensors_header, sha256_file
from .store import StudioStore

CANDIDATE_CATALOG_PATHS = [
    Path(__file__).resolve().parent / "data" / "candidate_loras.json",
    Path(__file__).resolve().parent / "data" / "candidate_loras_batch2.json",
    Path(__file__).resolve().parent / "data" / "candidate_loras_batch3_hf.json",
]


def load_candidate_catalog() -> list[dict[str, Any]]:
    """Load all curated candidate LoRA catalogs (Batch 1 + Batch 2) staged for user review."""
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


def _known_metadata_with_candidates() -> dict[str, dict[str, Any]]:
    merged = dict(KNOWN_LORA_METADATA)
    for c in load_candidate_catalog():
        fam = "zimage" if str(c.get("family", "")).startswith("zimage") else str(c.get("family", "krea2"))
        merged[c["local_filename"]] = {
            "family": fam,
            "category": c.get("category", "style"),
            "trigger_word": c.get("trigger_word", ""),
            "strength": float(c.get("recommended_strength", 0.85)),
            "license": c.get("license", "community"),
            "nsfw": bool(c.get("nsfw_capable", False)),
        }
    return merged

KNOWN_LORA_METADATA: dict[str, dict[str, Any]] = {
    "krea2_style_reference.safetensors": {"family": "krea2", "category": "style", "trigger_word": "", "strength": 1.0, "license": "krea-2-community"},
    "k2-pixel32.safetensors": {"family": "krea2", "category": "pixel", "trigger_word": "pixel art, 32x32", "strength": 0.95, "license": "mit"},
    "k2-pixel64.safetensors": {"family": "krea2", "category": "pixel", "trigger_word": "pixel art, 64x64", "strength": 0.95, "license": "mit"},
    "k2-pixel128.safetensors": {"family": "krea2", "category": "pixel", "trigger_word": "pixel art, 128x128", "strength": 0.95, "license": "mit"},
    "krea2_identity_edit_v2_r64.safetensors": {"family": "krea2", "category": "edit", "trigger_word": "", "strength": 1.0, "license": "non-commercial"},
    "krea2_general_edit_v2_r64.safetensors": {"family": "krea2", "category": "edit", "trigger_word": "", "strength": 1.0, "license": "non-commercial"},
    "krea2_inpaint_edit_v2_17500.safetensors": {"family": "krea2", "category": "inpaint", "trigger_word": "", "strength": 1.0, "license": "krea-2-community"},
    "QuadView_krea2_v1.safetensors": {"family": "krea2", "category": "character", "trigger_word": "Character Sheet", "strength": 1.0, "license": "community"},
    "moss_image_edit_lora_rank_64_bf16.safetensors": {"family": "moss", "category": "edit", "trigger_word": "", "strength": 1.0, "license": "apache-2.0"},
    "moss_image_color_depth_control.safetensors": {"family": "moss", "category": "control", "trigger_word": "", "strength": 1.0, "license": "apache-2.0"},
    "moss_image_sft_8steps_dmd_lora.safetensors": {"family": "moss", "category": "speed", "trigger_word": "", "strength": 1.0, "license": "apache-2.0"},
    "Z-Image-Fun-Lora-Distill-8-Steps-2602-ComfyUI.safetensors": {"family": "zimage", "category": "speed", "trigger_word": "", "strength": 0.85, "license": "apache-2.0"},
    "MOSS-Image-NSFW-Uncensored-LoRA-ComfyUI.safetensors": {"family": "moss", "category": "nsfw", "trigger_word": "moss_xvstyle", "strength": 0.9, "license": "apache-2.0", "nsfw": True},
}


def scan_local_loras(model_store: ModelStore, studio_store: StudioStore) -> list[dict[str, Any]]:
    """Scan ~/Models/shared/loras (and secondary dirs) for .safetensors LoRAs without copying."""
    discovered: list[dict[str, Any]] = []
    seen: set[str] = set()
    known_map = _known_metadata_with_candidates()
    for base in model_store.search_dirs():
        lora_dir = base / "loras"
        if not lora_dir.exists():
            continue
        for fp in sorted(lora_dir.glob("*.safetensors")):
            if fp.name in seen:
                continue
            seen.add(fp.name)
            known = known_map.get(fp.name, {})
            try:
                hdr = inspect_safetensors_header(fp)
            except Exception:
                hdr = {"family": "unknown", "trigger_words": []}
            family = known.get("family") or hdr.get("family") or "unknown"
            trigger = known.get("trigger_word") or (", ".join(hdr.get("trigger_words", [])))
            rec = studio_store.upsert_lora(
                filename=fp.name,
                path=str(fp),
                family=family,
                category=known.get("category", "style"),
                trigger_word=trigger,
                recommended_strength=float(known.get("strength", 0.85)),
                tags=[family, known.get("category", "style")],
                sha256="",
                license_name=known.get("license", "custom"),
                nsfw=bool(known.get("nsfw", False)),
            )
            discovered.append(rec)
    return discovered


def import_lora(
    source_path: Path | str,
    model_store: ModelStore,
    studio_store: StudioStore,
    *,
    category: str = "style",
    trigger_word: str = "",
    recommended_strength: float = 0.85,
    tags: list[str] | None = None,
    mode: str = "reference",
    nsfw: bool = False,
) -> dict[str, Any]:
    reg = model_store.register_local_weight(source_path, subdir="loras", mode=mode)
    final_trigger = trigger_word or ", ".join(reg.get("trigger_words", []))
    return studio_store.upsert_lora(
        filename=reg["filename"],
        path=reg["path"],
        family=reg["family"],
        category=category,
        trigger_word=final_trigger,
        recommended_strength=recommended_strength,
        tags=tags or [reg["family"], category],
        sha256=reg["sha256"],
        license_name="user-imported",
        nsfw=nsfw,
    )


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
    ds_dir = out / "dataset"
    ds_dir.mkdir(parents=True, exist_ok=True)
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

    copied = []
    for idx, img_p in enumerate(dataset_images, 1):
        src = Path(img_p).expanduser().resolve()
        if not src.exists():
            continue
        dst = ds_dir / f"{idx:03d}_{src.name}"
        shutil.copy2(src, dst)
        caption = dst.with_suffix(".txt")
        if not caption.exists():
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
    yaml_path = out / f"{name}_{target_family}_lora.yaml"
    yaml_path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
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
    (out / "training_manifest.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
    """Promote user-approved candidate LoRAs into ~/Models/shared/loras/ and register them in the studio library."""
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
        fname = c["local_filename"]
        staged_path = cand_dir / fname
        prod_path = prod_dir / fname
        try:
            if not prod_path.exists():
                if staged_path.exists() and staged_path.stat().st_size > 100_000:
                    try:
                        os.link(staged_path, prod_path)
                    except OSError:
                        shutil.copy2(staged_path, prod_path)
                elif download_missing:
                    cand_urls = [c["download_url"]]
                    if c.get("source_platform") == "huggingface" and model_store.allow_hf_fallback:
                        hf_direct = f"https://huggingface.co/{c['repo']}/resolve/main/{c['file']}"
                        if hf_direct not in cand_urls:
                            cand_urls.append(hf_direct)
                    tmp = prod_path.with_suffix(".safetensors.part")
                    last_err: Exception | None = None
                    for dl_url in cand_urls:
                        try:
                            req = urllib.request.Request(dl_url, headers={"User-Agent": "Mozilla/5.0 krea-image-studio/0.1.0"})
                            with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as f:
                                while True:
                                    chunk = resp.read(1024 * 1024)
                                    if not chunk:
                                        break
                                    f.write(chunk)
                            tmp.replace(prod_path)
                            last_err = None
                            break
                        except Exception as dl_exc:
                            last_err = dl_exc
                            if tmp.exists():
                                tmp.unlink(missing_ok=True)
                    if last_err is not None:
                        raise last_err
                else:
                    raise FileNotFoundError(f"Staged file not found: {staged_path}")

            inspect_safetensors_header(prod_path)
            fam = "zimage" if str(c.get("family", "")).startswith("zimage") else str(c.get("family", "krea2"))
            rec = studio_store.upsert_lora(
                filename=fname,
                path=str(prod_path),
                family=fam,
                category=c.get("category", "style"),
                trigger_word=c.get("trigger_word", ""),
                recommended_strength=float(c.get("recommended_strength", 0.85)),
                tags=[fam, c.get("category", "style"), "promoted-candidate"],
                sha256=sha256_file(prod_path),
                license_name=c.get("license", "community"),
                nsfw=bool(c.get("nsfw_capable", False)),
            )
            promoted.append({"id": cid, "lora": rec})
        except Exception as exc:
            errors.append({"id": cid, "error": str(exc)})

    return {"promoted": promoted, "errors": errors, "promoted_count": len(promoted)}
