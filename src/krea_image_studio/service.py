"""Unified StudioService facade shared by Desktop JSON-RPC Worker, HTTP Server, and CLI."""

from __future__ import annotations

import base64
import json
import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

from PIL import Image

from .comfy_runtime import ComfyUIClient, prepare_runtime, write_extra_model_paths
from .fixture import render_fixture_image
from .graphs import SUPPORTED_MODES, SUPPORTED_PIPELINES, compile_recipe
from .lora_lab import (
    export_lora_training_kit,
    import_lora,
    list_candidate_loras,
    promote_candidate_loras,
    scan_local_loras,
)
from .models import ModelStore, sha256_file
from .postprocess import compile_pixel_art, mkl_color_match, slice_character_sheet
from .prompts import StyleCatalog
from .qa import evaluate_artifact
from .store import StudioStore

SAMPLES: dict[str, dict[str, Any]] = {
    "concept-dual": {
        "name": "Ashen Swordswoman (MOSS + Krea 2)",
        "mode": "concept",
        "recipe": {
            "mode": "concept",
            "pipeline": "moss+krea2",
            "prompt": "silver-haired swordswoman holding a longsword with both hands on a snowy cliff, dramatic golden rim light",
            "prompt_zh": "白髮女劍士雙手持長劍立於雪崖之上，金色逆光，史詩構圖",
            "style_id": "067-mj-concept-mj-epic-concept-keyframe",
            "aspect": "16:9",
            "seed": 202601,
        },
    },
    "sheet-edit": {
        "name": "Cyber Valkyrie Turnaround & Edit",
        "mode": "sheet",
        "recipe": {
            "mode": "sheet",
            "pipeline": "krea2_identity_sheet",
            "prompt": "Convert the character in the image to a Character Sheet showing a face close-up, front full body, side full body and back full body views.",
            "aspect": "sheet",
            "seed": 202602,
            "grounding_px": 0,
            "auto_slice": True,
        },
    },
    "pixel-sprite": {
        "name": "Abyssal Crown 64x64 Pixel Sprite",
        "mode": "pixel",
        "recipe": {
            "mode": "pixel",
            "pipeline": "krea2_pixel",
            "prompt": "2.5-head chibi dark-fantasy demon queen sprite, crisp outline, half-lidded eyes",
            "style_id": "166-pixel-hd2d-abyssal-64x64-chibi-sprite",
            "pixel_grid": 64,
            "max_colors": 32,
            "remove_bg": True,
            "preview_scale": 4,
            "seed": 202603,
        },
    },
}


class StudioService:
    def __init__(
        self,
        data_dir: Path | str | None = None,
        models_dir: Path | str | None = None,
        comfy_url: str | None = None,
        backend: str | None = None,
    ) -> None:
        self.data_dir = Path(data_dir or os.environ.get("KREA_STUDIO_DATA_DIR") or (Path.home() / ".local" / "share" / "krea-image-studio")).expanduser().resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.projects_root = self.data_dir / "projects"
        self.projects_root.mkdir(parents=True, exist_ok=True)
        self.runtime_dir = self.data_dir / "runtime"
        self.store = StudioStore(self.data_dir / "studio.sqlite")
        self.models = ModelStore(primary_dir=models_dir)
        self.styles = StyleCatalog()
        self.comfy_url = comfy_url or os.environ.get("KREA_STUDIO_COMFY_URL") or "http://127.0.0.1:8188"
        self.backend = (backend or os.environ.get("KREA_STUDIO_TEST_BACKEND") or "auto").lower()
        self.comfy_mode = "studio"  # "studio" | "native"
        self.client = ComfyUIClient(self.comfy_url)

    def _effective_backend(self) -> str:
        if self.backend == "fixture":
            return "fixture"
        if self.backend == "comfyui":
            return "comfyui"
        return "comfyui" if self.client.is_alive() else "fixture"

    def doctor(self) -> dict[str, Any]:
        models_info = self.models.inspect()
        comfy_alive = self.client.is_alive()
        loras = scan_local_loras(self.models, self.store)
        extra_paths = write_extra_model_paths(self.runtime_dir, self.models)
        return {
            "version": "0.1.0",
            "data_dir": str(self.data_dir),
            "backend_configured": self.backend,
            "backend_effective": self._effective_backend(),
            "comfy_url": self.comfy_url,
            "comfy_alive": comfy_alive,
            "comfy_mode": self.comfy_mode,
            "extra_model_paths": str(extra_paths),
            "style_count": self.styles.count(),
            "lora_count": len(loras),
            "hardware": models_info["hardware"],
            "models": models_info,
        }

    def get_state(self, project_id: str | None = None) -> dict[str, Any]:
        projects = self.store.list_projects()
        active = self.store.get_project(project_id) if project_id else (projects[0] if projects else None)
        artifacts = self.store.list_artifacts(active["id"]) if active else []
        loras = self.store.list_loras()
        if not loras:
            loras = scan_local_loras(self.models, self.store)
        return {
            "backend_effective": self._effective_backend(),
            "comfy_alive": self.client.is_alive(),
            "comfy_url": self.comfy_url,
            "comfy_mode": self.comfy_mode,
            "modes": list(SUPPORTED_MODES),
            "pipelines": SUPPORTED_PIPELINES,
            "style_categories": self.styles.categories(),
            "style_count": self.styles.count(),
            "samples": [{"id": k, "name": v["name"], "mode": v["mode"]} for k, v in SAMPLES.items()],
            "projects": projects,
            "active_project": active,
            "artifacts": artifacts,
            "loras": loras,
            "models": self.models.inspect(),
        }

    def create_project(self, name: str, mode: str = "concept", config: dict[str, Any] | None = None) -> dict[str, Any]:
        pid = f"proj-{uuid.uuid4().hex[:8]}"
        wdir = self.projects_root / pid
        return self.store.create_project(name=name, workspace_dir=wdir, active_mode=mode, config=config or {}, project_id=pid)

    def create_sample_project(self, sample_id: str) -> dict[str, Any]:
        if sample_id not in SAMPLES:
            raise KeyError(f"Unknown sample '{sample_id}'. Valid: {list(SAMPLES.keys())}")
        spec = SAMPLES[sample_id]
        proj = self.create_project(name=spec["name"], mode=spec["mode"], config={"sample_id": sample_id, "last_recipe": spec["recipe"]})
        # Run one deterministic fixture render so the user immediately sees a rich workspace
        art = self.run_recipe(proj["id"], spec["recipe"], force_fixture=(self._effective_backend() == "fixture"))
        return {"project": self.store.get_project(proj["id"]), "artifact": art}

    def import_image_to_project(self, project_id: str, source_path: Path | str, role: str = "source") -> dict[str, Any]:
        proj = self.store.get_project(project_id)
        if not proj:
            raise KeyError(f"Project not found: {project_id}")
        src = Path(source_path).expanduser().resolve()
        if not src.exists():
            raise FileNotFoundError(f"Image not found: {src}")
        inputs_dir = Path(proj["workspace_dir"]) / "inputs"
        inputs_dir.mkdir(parents=True, exist_ok=True)
        dst = inputs_dir / f"{role}_{uuid.uuid4().hex[:6]}_{src.name}"
        shutil.copy2(src, dst)
        with Image.open(dst) as im:
            w, h = im.size
        art = self.store.record_artifact(
            project_id=project_id,
            mode="import",
            pipeline=role,
            image_path=dst,
            width=w,
            height=h,
            sha256=sha256_file(dst),
            recipe={"mode": "import", "role": role, "original_path": str(src)},
            compiled={},
            qa={"total_score": 100.0, "passed": True, "issues": []},
        )
        self.store.update_project(project_id, active_source_artifact_id=art["id"])
        return art

    def save_mask_data_url(self, project_id: str, data_url: str) -> str:
        proj = self.store.get_project(project_id)
        if not proj:
            raise KeyError(f"Project not found: {project_id}")
        if "," in data_url:
            _, b64 = data_url.split(",", 1)
        else:
            b64 = data_url
        raw = base64.b64decode(b64)
        masks_dir = Path(proj["workspace_dir"]) / "masks"
        masks_dir.mkdir(parents=True, exist_ok=True)
        out = masks_dir / f"mask_{uuid.uuid4().hex[:8]}.png"
        out.write_bytes(raw)
        return str(out)

    def chain_artifact(self, project_id: str, artifact_id: str, target_mode: str) -> dict[str, Any]:
        art = self.store.get_artifact(artifact_id)
        if not art or art["project_id"] != project_id:
            raise KeyError(f"Artifact {artifact_id} not found in project {project_id}")
        if target_mode not in SUPPORTED_MODES:
            raise ValueError(f"Invalid target mode: {target_mode}")
        return self.store.update_project(project_id, active_mode=target_mode, active_source_artifact_id=artifact_id)

    def run_recipe(
        self,
        project_id: str,
        recipe: dict[str, Any],
        *,
        parent_artifact_id: str | None = None,
        output_path: Path | str | None = None,
        force_fixture: bool = False,
    ) -> dict[str, Any]:
        proj = self.store.get_project(project_id)
        if not proj:
            raise KeyError(f"Project not found: {project_id}")

        # Resolve chained source artifact automatically if source_image wasn't explicitly set
        eff_recipe = dict(recipe)
        if not eff_recipe.get("source_image") and proj.get("active_source_artifact_id"):
            parent = self.store.get_artifact(proj["active_source_artifact_id"])
            if parent:
                eff_recipe["source_image"] = parent["image_path"]
                parent_artifact_id = parent_artifact_id or parent["id"]

        compiled = compile_recipe(eff_recipe, catalog=self.styles)
        if compiled["compiled_prompt"]["has_errors"]:
            errs = [w["message"] for w in compiled["compiled_prompt"]["warnings"] if w["level"] == "error"]
            raise ValueError("Recipe compilation failed: " + "; ".join(errs))

        run_id = uuid.uuid4().hex[:10]
        run_dir = Path(proj["workspace_dir"]) / "runs" / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "recipe.json").write_text(json.dumps(eff_recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (run_dir / "compiled_graph.json").write_text(json.dumps(compiled, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        backend = "fixture" if force_fixture else self._effective_backend()
        raw_out = run_dir / f"raw_{compiled['mode']}_{compiled['pipeline'].replace('+', '_')}.png"
        extras: dict[str, Any] = {"backend": backend, "run_dir": str(run_dir)}
        t_start = time.monotonic()

        if backend == "comfyui":
            exec_res = self.client.execute_compiled(
                compiled,
                run_dir,
                local_inputs={
                    "source_a": eff_recipe.get("source_image", ""),
                    "source_b": eff_recipe.get("source_image_b", ""),
                    "mask": eff_recipe.get("mask_image", ""),
                },
            )
            raw_out = Path(exec_res["final_image"])
            extras["stage_outputs"] = exec_res.get("stage_outputs", [])
            if len(exec_res["stage_outputs"]) > 1:
                stage0_ref = Path(exec_res["stage_outputs"][0])
            elif eff_recipe.get("source_image") and Path(eff_recipe["source_image"]).exists():
                stage0_ref = Path(eff_recipe["source_image"])
            else:
                stage0_ref = None
            if exec_res.get("face_roi"):
                extras["face_roi"] = exec_res["face_roi"]
        else:
            render_fixture_image(
                compiled,
                raw_out,
                source_image=eff_recipe.get("source_image"),
                source_image_b=eff_recipe.get("source_image_b"),
                mask_image=eff_recipe.get("mask_image"),
            )
            stage0_ref = Path(eff_recipe["source_image"]) if eff_recipe.get("source_image") and Path(eff_recipe["source_image"]).exists() else None

        extras["elapsed_s"] = round(time.monotonic() - t_start, 2)
        final_path = raw_out

        # Deterministic CPU post-processing
        pp = compiled["postprocess"]
        cm = pp.get("color_match")
        if cm and stage0_ref and stage0_ref.exists():
            matched_path = run_dir / "final_colormatched.png"
            matched = mkl_color_match(Image.open(raw_out), Image.open(stage0_ref), strength=float(cm.get("strength", 0.6)))
            matched.save(matched_path)
            final_path = matched_path
            extras["color_matched"] = True

        if pp.get("pixel"):
            pix_cfg = pp["pixel"]
            pix_meta = compile_pixel_art(
                final_path,
                run_dir / "pixel_export",
                target_size=int(pix_cfg["target_size"]),
                max_colors=int(pix_cfg["max_colors"]),
                remove_bg=bool(pix_cfg["remove_bg"]),
                preview_scale=int(pix_cfg["preview_scale"]),
                explicit_palette=pix_cfg.get("palette"),
            )
            final_path = Path(pix_meta["sprite_path"])
            extras["pixel"] = pix_meta

        if pp.get("sheet_slice"):
            sheet_meta = slice_character_sheet(final_path, run_dir / "sheet_panels")
            extras["sheet"] = sheet_meta

        if output_path:
            out_p = Path(output_path).expanduser().resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(final_path, out_p)
            final_path = out_p

        with Image.open(final_path) as im:
            w, h = im.size

        qa = evaluate_artifact(
            final_path,
            mode=compiled["mode"],
            reference_path=stage0_ref,
            max_colors=int(pp["pixel"]["max_colors"]) if pp.get("pixel") else 32,
        )

        art = self.store.record_artifact(
            project_id=project_id,
            parent_artifact_id=parent_artifact_id,
            mode=compiled["mode"],
            pipeline=compiled["pipeline"],
            image_path=final_path,
            width=w,
            height=h,
            sha256=sha256_file(final_path),
            recipe=eff_recipe,
            compiled=compiled,
            qa=qa,
            extras=extras,
        )
        self.store.update_project(project_id, active_mode=compiled["mode"], config={"last_recipe": eff_recipe})
        return art

    def run_batch(
        self,
        project_id: str,
        base_recipe: dict[str, Any],
        prompts: list[str],
        *,
        prompts_zh: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Execute a P5/P6 style multi-line batch prompt queue sequentially with incrementing seeds."""
        base_seed = int(base_recipe.get("seed", 42))
        results: list[dict[str, Any]] = []
        for idx, p_en in enumerate(prompts):
            p_clean = p_en.strip()
            if not p_clean:
                continue
            r = dict(base_recipe)
            r["prompt"] = p_clean
            if prompts_zh and idx < len(prompts_zh) and prompts_zh[idx].strip():
                r["prompt_zh"] = prompts_zh[idx].strip()
            r["seed"] = base_seed + idx
            results.append(self.run_recipe(project_id, r))
        return results

    def prepare_runtime(self, runtime_dir: Path | str | None = None, install_requirements: bool = True) -> dict[str, Any]:
        rt = Path(runtime_dir) if runtime_dir else self.runtime_dir
        return prepare_runtime(rt, self.models, install_requirements=install_requirements)

    def verify_all_graphs_live(self) -> dict[str, Any]:
        """Verify every single mode/pipeline compiled graph against a live ComfyUI /object_info."""
        if not self.client.is_alive():
            raise RuntimeError(f"ComfyUI is not running at {self.comfy_url}")
        obj_info = self.client.object_info()
        report = []
        all_ok = True
        for mode in SUPPORTED_MODES:
            for pipe in SUPPORTED_PIPELINES[mode]:
                compiled = compile_recipe({"mode": mode, "pipeline": pipe, "prompt": "schema verify", "seed": 1}, catalog=self.styles)
                stage_checks = []
                for st in compiled["stages"]:
                    chk = self.client.verify_graph_schema(st["graph"], obj_info=obj_info)
                    stage_checks.append({"stage": st["name"], **chk})
                    if not chk["ok"]:
                        all_ok = False
                report.append({"mode": mode, "pipeline": pipe, "ok": all(s["ok"] for s in stage_checks), "stages": stage_checks})
        return {"ok": all_ok, "comfy_url": self.comfy_url, "checked_pipelines": len(report), "pipelines": report}

    def export_artifact(self, artifact_id: str, dest_path: Path | str) -> dict[str, Any]:
        art = self.store.get_artifact(artifact_id)
        if not art:
            raise KeyError(f"Artifact not found: {artifact_id}")
        dst = Path(dest_path).expanduser().resolve()
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(art["image_path"], dst)
        return {"artifact_id": artifact_id, "exported_to": str(dst)}

    def set_comfy_mode(self, mode: str) -> dict[str, Any]:
        if mode not in ("studio", "native"):
            raise ValueError("comfy_mode must be 'studio' or 'native'")
        self.comfy_mode = mode
        return {"comfy_mode": self.comfy_mode, "comfy_url": self.comfy_url, "comfy_alive": self.client.is_alive()}

    def import_local_lora(self, source_path: str, **kwargs: Any) -> dict[str, Any]:
        return import_lora(source_path, self.models, self.store, **kwargs)

    def list_candidate_loras(self) -> list[dict[str, Any]]:
        return list_candidate_loras(self.models, self.store)

    def promote_candidate_loras(self, candidate_ids: list[str], *, download_missing: bool = True) -> dict[str, Any]:
        return promote_candidate_loras(self.models, self.store, candidate_ids, download_missing=download_missing)

    def export_training_kit(self, **kwargs: Any) -> dict[str, Any]:
        return export_lora_training_kit(**kwargs)
