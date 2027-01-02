"""Unified StudioService facade shared by Desktop JSON-RPC Worker, HTTP Server, and CLI."""

from __future__ import annotations

import base64
import itertools
import json
import os
import random
import re
import shutil
import threading
import time
import urllib.parse
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from . import __version__
from .data_lock import DataInUse, DataLock, DataLockMissing
from .data_move import (
    ASIDE,
    CUT_OFF,
    DATABASE,
    IN_USE,
    MOVING,
    NOT_ENDED,
    DataMoveError,
    chosen_data_dir,
    default_data_dir,
    left_kind,
    left_over,
    move_data_dir,
    only_tidying,
    settle,
    unsettled,
    usual_data_dir,
)
from .comfy_runtime import ComfyUIClient, ComfyUIError, JobCancelledError, ManagedComfyUI, write_model_paths
from .fixture import render_fixture_image, render_ui_stage
from .graphs import (
    SUPPORTED_MODES,
    SUPPORTED_PIPELINES,
    compile_recipe,
    compile_vary_recipes,
)
from .lora_lab import (
    DEFAULT_REGISTRY_URL,
    UNSAFE_WEIGHT_EXTENSIONS,
    _sanitize_filename,
    compute_lora_budget,
    export_lora_training_kit,
    fetch_remote_registry,
    get_civitai_token_status,
    import_lora,
    install_lora_from_spec,
    list_candidate_loras,
    promote_candidate_loras,
    recommended_test_prompt,
    resolve_lora_url,
    scan_local_loras,
    set_civitai_token,
    uninstall_lora,
)
from .models import ModelStore, sha256_file
from .postprocess import compile_pixel_art, mkl_color_match, slice_character_sheet
from .prompts import PresetCatalog, StyleCatalog, VisualBlockCatalog
from .qa import evaluate_artifact
from .qa_gate import check_presets_catalog, check_reverse_benchmark, check_static_catalog
from .qa_linter import apply_qa_fix, lint_recipe_before_render
from .store import StudioStore
from .style_reverse import analyze_reference_image, compile_reverse_recipe, release_reverse_vram
from .ui_kit import ICONS_MANIFEST, MANIFEST, PIXEL_LORA, check_kit, cut_part, has_chinese, parse_items, snap_screen, write_icons, write_kit

SAMPLES: dict[str, dict[str, Any]] = {
    "concept-dual": {
        "name": "Ashen Swordswoman (MOSS + Krea 2)",
        "mode": "concept",
        "recipe": {
            "mode": "concept",
            "pipeline": "moss+krea2",
            "prompt": "silver-haired swordswoman holding a longsword with both hands on a snowy cliff, dramatic golden rim light",
            "prompt_zh": "白发女剑士双手持长剑立于雪崖之上，金色逆光，史诗构图",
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
    "ui-kit": {
        "name": "Bronze Inventory UI Kit",
        "mode": "ui",
        "recipe": {
            "mode": "ui",
            "pipeline": "ui_kit",
            "ui_look": "painted",
            "prompt": "dark fantasy game interface, aged bronze frame, deep navy faces",
            "prompt_zh": "暗黑幻想风格游戏界面，做旧青铜边框，深蓝色底面",
            "source_image": "",
            "seed": 202605,
        },
    },
}


class MissingModels(ComfyUIError):
    def __init__(self, groups: list[str]) -> None:
        # The window finds the ids in this text and shows their titles.
        super().__init__(f"Not installed yet: {', '.join(groups)}")
        self.groups = groups


_SAFE_IMPORT_ROLE_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def _flaws(cut: dict[str, Any]) -> int:
    """What makes a cut part worth another drawing."""
    return len(cut["fixed_axes"]) + int(cut["off_grid"]) + 3 * int(cut["keyed_face"])


class StudioService:
    def __init__(
        self,
        data_dir: Path | str | None = None,
        models_dir: Path | str | None = None,
        comfy_url: str | None = None,
        backend: str | None = None,
    ) -> None:
        self.styles = StyleCatalog()
        self.presets = PresetCatalog()
        self.visual_blocks = VisualBlockCatalog()
        self._active_cancel: threading.Event | None = None
        self._active_client: ComfyUIClient | None = None
        given = comfy_url or os.environ.get("SILENT_CARTOGRAPHER_COMFY_URL")
        self.comfy_url = given or "http://127.0.0.1:8188"
        # A named server is the only one used. Otherwise one that runs at the usual address goes first, then our own.
        self.may_start = not given
        self.backend = (backend or os.environ.get("SILENT_CARTOGRAPHER_TEST_BACKEND") or "auto").lower()
        self.comfy_mode = "studio"  # "studio" | "native"
        self.client = ComfyUIClient(self.comfy_url)
        # Set while a pack or model folder is being replaced: ComfyUI must not start from it then.
        self.changing = threading.Event()
        self.data_given = bool(data_dir)
        self.cut_off = ""  # Why the projects cannot be used after a failed move.
        folder = Path(data_dir).expanduser().resolve() if data_dir else default_data_dir()
        # Only the folder the app uses can move away; it may be the one given, too.
        self.data_lock = self._share_data(patience=2) if not self.data_fixed or folder == chosen_data_dir().resolve() else None
        try:
            if self.data_lock:
                self._settle()
                if not self.data_fixed:
                    folder = default_data_dir()  # It may have moved until we had the lock.
            elif (folder / ASIDE).is_dir() and not (folder / DATABASE).exists():
                raise DataMoveError(NOT_ENDED)
        except BaseException:
            if self.data_lock:
                self.data_lock.close()
            raise
        self._use_data_dir(folder)
        self.models = ModelStore(models_dir, self.data_dir)
        self.managed = ManagedComfyUI(self.runtime_dir, self.models)

    @property
    def data_fixed(self) -> bool:
        return self.data_given or bool(os.environ.get("SILENT_CARTOGRAPHER_DATA_DIR"))

    @staticmethod
    def _share_data(patience: float = 0) -> DataLock:
        usual = usual_data_dir()
        usual.mkdir(parents=True, exist_ok=True)
        try:
            return DataLock(usual, patience)  # Another start may end a move just now.
        except DataInUse:
            raise DataMoveError(MOVING) from None

    def _settle(self) -> None:
        """Before anything opens the projects: a move that was cut off is ended or taken back."""
        try:
            end = time.monotonic() + 10
            while True:
                self.data_lock.share(patience=2)  # First, so that no other move can begin after the look.
                if not unsettled():
                    return
                try:
                    with self.data_lock.alone():
                        return settle()
                except DataInUse:
                    if only_tidying():
                        return  # The projects can be used, and a later start tidies up.
                    if time.monotonic() >= end:
                        raise DataMoveError(MOVING) from None
                except DataLockMissing:
                    return settle()
                # Another start does it at this moment. Two that went on sharing would keep each other from it.
                self.data_lock.step_back()
                time.sleep(random.uniform(0.05, 0.15))
        except DataInUse:
            raise DataMoveError(MOVING) from None
        except (OSError, ValueError) as error:
            raise DataMoveError(f"{CUT_OFF} ({error})") from error

    def check_data(self) -> None:
        if self.cut_off:
            raise DataMoveError(self.cut_off)

    @contextmanager
    def using_data(self) -> Iterator[None]:
        """Around a request that may run beside others, so that the projects do not move under it."""
        lock = self._share_data() if self.data_lock else None
        try:
            self.check_data()
            yield
        finally:
            if lock:
                lock.close()

    def _use_data_dir(self, folder: Path) -> None:
        self.data_dir = folder
        self.projects_root = folder / "projects"
        self.projects_root.mkdir(parents=True, exist_ok=True)
        self.runtime_dir = folder / "runtime"
        self.runtime_dir.mkdir(exist_ok=True)
        self.store = StudioStore(folder / "studio.sqlite")

    def close(self) -> None:
        release_reverse_vram()
        self.managed.stop()
        self.models.close()
        if self.data_lock:
            self.data_lock.close()

    def cancel_active_job(self) -> dict[str, Any]:
        cancelled = False
        cancel_ev = self._active_cancel
        client = self._active_client
        if cancel_ev is not None:
            cancel_ev.set()
            cancelled = True
        if client is not None:
            try:
                client.interrupt(clear_queue=True)
                cancelled = True
            except Exception:
                pass
        return {"cancelled": cancelled}

    def set_runtime_endpoint(self, remote_url: str | None) -> dict[str, Any]:
        url = (remote_url or "").strip().rstrip("/")
        if url:
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise ValueError(f"Invalid ComfyUI runtime endpoint '{url}': must start with http:// or https://")
        self.managed.remote_url = url or None
        if url:
            self.comfy_url = url
            self.client = ComfyUIClient(url)
        else:
            self.comfy_url = os.environ.get("SILENT_CARTOGRAPHER_COMFY_URL") or "http://127.0.0.1:8188"
            self.client = ComfyUIClient(self.comfy_url)
        return {
            "remote_comfy_url": self.managed.remote_url or "",
            "comfy_url": self.comfy_url,
            "comfy_alive": self.client.is_alive() or self.managed.running,
            "backend_effective": self._effective_backend(),
        }

    def data_location(self) -> dict[str, Any]:
        """Where the projects and pictures are, and whether this can be changed here.

        `left` is a folder that a move could not delete; with `left_kind` "changed" it may have the only copy of something.
        """
        left = "" if self.data_fixed else left_over()
        return {"path": str(self.data_dir), "free": shutil.disk_usage(self.data_dir).free, "fixed": self.data_fixed, "left": left,
                "left_kind": left_kind(Path(left)) if left else ""}

    def move_data(self, target: Path | str) -> dict[str, Any]:
        """Take projects and pictures to another folder, or use the ones that are already there."""
        if self.data_fixed:
            raise ValueError("The data folder was given by --data-dir or SILENT_CARTOGRAPHER_DATA_DIR; change it there")
        try:
            with self.data_lock.alone():
                self.managed.stop()
                old, folder = self.data_dir, None
                try:
                    folder, left = move_data_dir(old, Path(target))
                    self._use_data_dir(folder)
                    self.models.keep_notes_in(folder)
                    self.managed = ManagedComfyUI(self.runtime_dir, self.models)
                except BaseException as error:
                    if folder or not (old / DATABASE).is_file():
                        # Going on would start an empty library there. Only a new start finds the right folder.
                        self.cut_off = f"{CUT_OFF} ({error})"
                        raise DataMoveError(self.cut_off) from error
                    raise
        except DataInUse:
            raise DataMoveError(IN_USE) from None
        except DataLockMissing as missing:
            raise DataMoveError(f"The projects cannot be moved safely, because no lock file can be used in {usual_data_dir()}. ({missing})") from None
        place = self.data_location()
        return {**place, "left": str(left), "left_kind": left_kind(left)} if left else place

    def _can_start(self) -> bool:
        return self.may_start and self.models.runtime_ready()

    def _effective_backend(self) -> str:
        if self.backend in ("fixture", "comfyui"):
            return self.backend
        return "comfyui" if self.client.is_alive() or self._can_start() else "fixture"

    def _comfy(self, compiled: dict[str, Any] | None = None, *, cancel_event: threading.Event | None = None) -> ComfyUIClient:
        """The server for the next picture."""
        if cancel_event is not None and cancel_event.is_set():
            raise JobCancelledError("Generation cancelled before ComfyUI startup")
        # Ensure GPU Style Reverse VLM subprocess releases 100% of VRAM before every ComfyUI draw.
        release_reverse_vram()
        if self.client.is_alive():
            self.managed.stop()  # Only one of them can have the graphics card.
            return self.client
        if not self._can_start():
            raise ComfyUIError(f"ComfyUI is not running at {self.comfy_url}, and the runtime is not installed")
        if self.changing.is_set():
            raise ComfyUIError("Models or the runtime are being changed. Try again when that has finished.")
        if compiled:
            missing = {g for stage in compiled["stages"] for g in self.models.missing_for(stage["graph"])}
            if missing:
                if self.models.offline(missing):
                    raise ComfyUIError("The disk with the models is not connected. Connect it and try again.")
                raise MissingModels(sorted(missing))
        return ComfyUIClient(self.managed.start(), ended=lambda: "" if self.managed.running else self.managed.last_lines())

    def doctor(self) -> dict[str, Any]:
        models_info = self.models.inspect()
        comfy_alive = self.client.is_alive()
        loras = scan_local_loras(self.models, self.store)
        extra_paths = write_model_paths(self.runtime_dir / "extra_model_paths.yaml", self.models)
        return {
            "version": __version__,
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
            "comfy_alive": self.client.is_alive() or self.managed.running,
            "comfy_url": self.managed.url if self.managed.running else self.comfy_url,
            "remote_comfy_url": self.managed.remote_url or "",
            "runtime_ready": self.models.runtime_ready(),
            "logs": [str(self.managed.log)] if self.managed.log.is_file() else [],
            "comfy_mode": self.comfy_mode,
            "modes": list(SUPPORTED_MODES),
            "pipelines": SUPPORTED_PIPELINES,
            "style_categories": self.styles.categories(),
            "style_moods": self.styles.moods(),
            "style_count": self.styles.count(),
            "preset_categories": self.presets.categories(),
            "preset_moods": self.presets.moods(),
            "preset_count": self.presets.count(),
            "visual_blocks": {
                "rails": self.visual_blocks.rails(),
                "blocks": self.visual_blocks.list(),
            },
            "my_presets": self.store.list_my_presets(),
            "civitai_token": get_civitai_token_status(),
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
        # Always the demo renderer: a sample must work without models, and some samples have no source picture.
        art = self.run_recipe(proj["id"], spec["recipe"], force_fixture=True)
        return {"project": self.store.get_project(proj["id"]), "artifact": art}

    @staticmethod
    def check_image(source_path: Path | str) -> Path:
        """Refuse a missing or broken picture before anything is created for it."""
        src = Path(source_path).expanduser().resolve()
        if not src.exists():
            raise FileNotFoundError(f"Image not found: {src}")
        try:
            with Image.open(src) as im:
                im.load()
        except (OSError, SyntaxError) as exc:
            raise ValueError(f"Not a readable image: {src.name}") from exc
        return src

    def import_image_to_project(self, project_id: str, source_path: Path | str, role: str = "source", *, make_active: bool = True) -> dict[str, Any]:
        proj = self.store.get_project(project_id)
        if not proj:
            raise KeyError(f"Project not found: {project_id}")
        clean_role = str(role or "").strip()
        if not _SAFE_IMPORT_ROLE_RE.fullmatch(clean_role):
            raise ValueError(f"Invalid image role {role!r}: only alphanumeric characters, '_' and '-' are allowed")
        role = clean_role
        src = self.check_image(source_path)
        inputs_dir = Path(proj["workspace_dir"]) / "inputs"
        inputs_dir.mkdir(parents=True, exist_ok=True)
        dst = inputs_dir / f"{role}_{uuid.uuid4().hex[:6]}_{src.name}"
        with Image.open(src) as im:
            if im.getexif().get(0x0112, 1) == 1:
                shutil.copy2(src, dst)
                w, h = im.size
            else:
                # Turn phone photos upright once, so the brush and every model see the same picture.
                upright = ImageOps.exif_transpose(im)
                kind = "JPEG" if im.format == "MPO" else im.format
                options = {"quality": 95} if kind in ("JPEG", "WEBP") else {}
                upright.save(dst, format=kind, icc_profile=im.info.get("icc_profile"), **options)
                w, h = upright.size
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
        if make_active:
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

    def load_mask_data_url(self, project_id: str, mask_path: str) -> str:
        """Give a saved mask of this project back to the brush."""
        proj = self.store.get_project(project_id)
        if not proj:
            raise KeyError(f"Project not found: {project_id}")
        path = Path(mask_path).resolve()
        if path.parent != (Path(proj["workspace_dir"]) / "masks").resolve():
            raise ValueError("The mask does not belong to this project")
        return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")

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
        remember: bool = True,
        progress_cb: Any = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        proj = self.store.get_project(project_id)
        if not proj:
            raise KeyError(f"Project not found: {project_id}")

        # Resolve chained source artifact automatically if source_image wasn't explicitly set
        eff_recipe = dict(recipe)
        # Resolve curated preset@variant into base defaults if specified
        if eff_recipe.get("preset_id") and not eff_recipe.get("_preset_resolved"):
            try:
                resolved_p = self.presets.resolve(str(eff_recipe["preset_id"]))
                if resolved_p:
                    for str_key in ("mode", "pipeline", "aspect", "style_id", "ui_look"):
                        if not eff_recipe.get(str_key) and resolved_p.get(str_key):
                            eff_recipe[str_key] = resolved_p[str_key]
                    if not eff_recipe.get("visual_blocks") and resolved_p.get("default_blocks"):
                        eff_recipe["visual_blocks"] = list(resolved_p["default_blocks"])
                    for val_key in (
                        "steps",
                        "cfg",
                        "sampler",
                        "scheduler",
                        "fast_8step",
                        "pixel_grid",
                        "max_colors",
                        "full_image_polish",
                        "remove_bg",
                    ):
                        if (val_key not in eff_recipe or eff_recipe[val_key] is None) and resolved_p.get(val_key) is not None:
                            eff_recipe[val_key] = resolved_p[val_key]
                    if not eff_recipe.get("loras") and resolved_p.get("loras"):
                        norm_loras: list[dict[str, Any]] = []
                        for item in resolved_p["loras"]:
                            if isinstance(item, dict):
                                entry = dict(item)
                                fname = str(entry.get("filename") or entry.get("name") or entry.get("file") or entry.get("id") or "").strip()
                                if fname:
                                    entry["filename"] = fname
                                entry["strength"] = float(entry.get("strength", entry.get("recommended_strength", 0.85)))
                                norm_loras.append(entry)
                            elif isinstance(item, str) and item.strip():
                                norm_loras.append({"filename": item.strip(), "strength": 0.85})
                        if norm_loras:
                            eff_recipe["loras"] = norm_loras
                    eff_recipe["_preset_resolved"] = True
            except KeyError:
                pass

        if eff_recipe.get("mode") == "ui":
            eff_recipe = self._prepare_ui(eff_recipe, demo=force_fixture or self._effective_backend() == "fixture")
        # An empty string means "deliberately none", so the active source stays out of runs that do not use it.
        if eff_recipe.get("source_image") is None and proj.get("active_source_artifact_id"):
            parent = self.store.get_artifact(proj["active_source_artifact_id"])
            if parent:
                eff_recipe["source_image"] = parent["image_path"]
                parent_artifact_id = parent_artifact_id or parent["id"]

        # Auto-enrich stacked LoRAs with stored metadata (family, base_variant, trigger_word)
        if eff_recipe.get("loras"):
            enriched_loras: list[dict[str, Any]] = []
            for item in eff_recipe["loras"]:
                entry = dict(item)
                fname = str(entry.get("filename") or entry.get("name") or "")
                stored = self.store.get_lora(fname) if fname else None
                if stored:
                    entry.setdefault("family", stored["family"])
                    entry.setdefault("base_variant", stored.get("base_variant", "default"))
                    if not entry.get("trigger_word") and stored.get("trigger_word"):
                        entry["trigger_word"] = stored["trigger_word"]
                enriched_loras.append(entry)
            eff_recipe["loras"] = enriched_loras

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
        if compiled.get("routing_note"):
            extras["routing_note"] = compiled["routing_note"]
        t_start = time.monotonic()

        ui_report: dict[str, Any] | None = None
        if cancel_event is not None and cancel_event.is_set():
            raise JobCancelledError("Generation cancelled before execution")
        if compiled["mode"] == "ui":
            raw_out, extras["ui"], ui_report = self._run_ui(
                compiled,
                eff_recipe,
                run_dir,
                backend,
                progress_cb=progress_cb,
                cancel_event=cancel_event,
            )
            stage0_ref = None
        elif backend == "comfyui":
            client = self._comfy(compiled, cancel_event=cancel_event)
            self._active_client = client
            self._active_cancel = cancel_event or threading.Event()
            try:
                exec_res = client.execute_compiled(
                    compiled,
                    run_dir,
                    local_inputs={
                        "source_a": eff_recipe.get("source_image", ""),
                        "source_b": eff_recipe.get("source_image_b", ""),
                        "mask": eff_recipe.get("mask_image", ""),
                    },
                    progress_cb=progress_cb,
                    cancel_event=self._active_cancel,
                )
            finally:
                self._active_client = None
                self._active_cancel = None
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
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelledError("Generation cancelled")
            if progress_cb:
                progress_cb({"stage_index": 0, "stage_total": 1, "stage_label": compiled["pipeline"], "step": 1, "max_steps": 1, "percent": 50, "elapsed_s": 0.0})
            render_fixture_image(
                compiled,
                raw_out,
                source_image=eff_recipe.get("source_image"),
                source_image_b=eff_recipe.get("source_image_b"),
                mask_image=eff_recipe.get("mask_image"),
            )
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelledError("Generation cancelled")
            if progress_cb:
                progress_cb({"stage_index": 0, "stage_total": 1, "stage_label": compiled["pipeline"], "step": 1, "max_steps": 1, "percent": 100, "elapsed_s": round(time.monotonic() - t_start, 2)})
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
            mask_path=eff_recipe.get("mask_image") or None,
            max_colors=int(pp["pixel"]["max_colors"]) if pp.get("pixel") else 32,
            ui_report=ui_report,
            pipeline=compiled["pipeline"],
            recipe=eff_recipe,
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
        # Redoing one part of a kit is a correction, not the work to come back to.
        if remember and not eff_recipe.get("ui_from"):
            self.store.update_project(project_id, active_mode=compiled["mode"], config={"last_recipe": eff_recipe})
        return art

    def _prepare_ui(self, recipe: dict[str, Any], *, demo: bool) -> dict[str, Any]:
        """Fills in what a UI run takes from its kit and from this computer."""
        r = dict(recipe)
        if r.get("ui_from"):
            art = self.store.get_artifact(str(r["ui_from"]))
            folder = Path(art["extras"].get("ui", {}).get("folder", "")) if art else Path(str(r["ui_from"])).expanduser().resolve()
            if not (folder / MANIFEST).is_file():
                raise ValueError(f"Not a UI kit: {r['ui_from']}")
            kit = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
            r["ui_from"] = str(folder)
            r["ui_look"] = r.get("ui_look") or kit["look"]
            # A redone part has to match the others, so it is described as they were unless told otherwise.
            if not (r.get("prompt") or r.get("prompt_zh")):
                before = art["recipe"] if art else {"prompt": kit.get("description", "")}
                r.update({k: before[k] for k in ("prompt", "prompt_zh", "style_id", "source_image", "loras") if before.get(k) and not r.get(k)})
            r["source_image"] = r.get("source_image") or ""
        if r.get("pipeline") == "ui_icons":
            r["source_image"] = ""
            needs_lora = has_chinese("".join(parse_items(r.get("ui_items")) or [str(r.get("prompt") or "")]))
        else:
            needs_lora = r.get("ui_look") == "pixel"
        if needs_lora and not demo:
            found = self.models.find_lora(PIXEL_LORA)
            if not found:
                raise ValueError(
                    "The pixel look and icons named in Chinese need the LoRA 'MOSS Pixel Art' (civ_3024672_moss_pixelart). "
                    "Install it from the LoRA page, or with: silent-cartographer loras install-registry civ_3024672_moss_pixelart"
                )
            r["ui_pixel_lora"] = found
        return r

    def _run_ui(
        self,
        compiled: dict[str, Any],
        recipe: dict[str, Any],
        run_dir: Path,
        backend: str,
        *,
        progress_cb: Any = None,
        cancel_event: threading.Event | None = None,
    ) -> tuple[Path, dict[str, Any], dict[str, Any]]:
        """Draws each screen, part or icon on its own and turns the drawings into files a game can load.

        Returns the picture to show, what was made, and what the checks found.
        """
        cfg = compiled["postprocess"]["ui"]
        make, look = cfg["make"], cfg["look"]
        total_stages = max(1, len(compiled["stages"]))

        def _make_stage_cb(stage_idx: int, stage_total: int, label: str) -> Any:
            if not progress_cb:
                return None

            def _cb(p: dict[str, Any]) -> None:
                inner = float(p.get("percent", 0.0))
                overall = round(min(100.0, ((stage_idx + min(100.0, max(0.0, inner)) / 100.0) / max(1, stage_total)) * 100.0), 1)
                progress_cb({
                    **p,
                    "stage_index": stage_idx,
                    "stage_total": stage_total,
                    "stage_label": label,
                    "percent": overall,
                })

            return _cb

        def draw(plan: dict[str, Any], stage: dict[str, Any], folder: str = "drawings", *, stage_idx: int = 0, stage_total: int = 1) -> Path:
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelledError("UI generation cancelled")
            label = str(stage.get("part") or stage.get("item") or stage.get("name") or "ui")
            stage_cb = _make_stage_cb(stage_idx, stage_total, label)
            if backend != "comfyui":
                if stage_cb:
                    stage_cb({"step": 0, "max_steps": 1, "percent": 50.0})
                out_path = render_ui_stage(plan, stage, run_dir / folder / f"{stage['name']}.png")
                if cancel_event is not None and cancel_event.is_set():
                    raise JobCancelledError("UI generation cancelled")
                if stage_cb:
                    stage_cb({"step": 1, "max_steps": 1, "percent": 100.0})
                return out_path
            # One stage at a time: the models stay loaded, and a part can be cut before the next one is drawn.
            client = self._comfy(plan, cancel_event=cancel_event)
            self._active_client = client
            self._active_cancel = cancel_event or threading.Event()
            try:
                done = client.execute_compiled(
                    {**plan, "stages": [stage]},
                    run_dir / folder,
                    progress_cb=stage_cb,
                    cancel_event=self._active_cancel,
                )
            finally:
                self._active_client = None
                self._active_cancel = None
            return Path(done["final_image"])

        if make == "screen":
            path = draw(compiled, compiled["stages"][0], stage_idx=0, stage_total=1)
            info: dict[str, Any] = {"make": make, "look": look}
            if look != "pixel":
                return path, info, {}
            snapped = snap_screen(path, run_dir / "ui_screen")
            if not snapped["locked"]:
                return path, info, {"issues": ["The screen was not drawn on one pixel grid, so it is kept as it is"], "lock": snapped["lock"]}
            info.update({"folder": str(run_dir / "ui_screen"), "true_size": snapped["true_size"], "true_size_path": snapped["true_size_path"]})
            return Path(snapped["path"]), info, {"lock": snapped["lock"], "unique_colors": snapped["color_count"]}

        if make == "icons":
            sprites, warnings = [], []
            for idx, stage in enumerate(compiled["stages"]):
                if cancel_event is not None and cancel_event.is_set():
                    raise JobCancelledError("UI icon generation cancelled")
                sprite = compile_pixel_art(
                    draw(compiled, stage, stage_idx=idx, stage_total=total_stages),
                    run_dir / "sprites" / stage["name"],
                    target_size=cfg["grid"],
                    max_colors=cfg["max_colors"],
                )
                if not sprite["grid_aligned"]:
                    warnings.append(f"{stage['item']}: not drawn on one pixel grid, so edges may be uneven")
                if not sprite["color_count"]:
                    warnings.append(f"{stage['item']}: nothing was left after removing the backdrop")
                sprites.append((stage["item"], Path(sprite["sprite_path"])))
            folder = run_dir / "ui_icons"
            manifest = write_icons(sprites, folder, grid=cfg["grid"])
            return folder / manifest["overview"], {"make": make, "look": look, "folder": str(folder), "manifest": manifest}, {"warnings": warnings, "icons": len(sprites)}

        cuts: dict[str, dict[str, Any]] = {}
        for idx, stage in enumerate(compiled["stages"]):
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelledError("UI kit generation cancelled")
            part_id = stage["part"]
            cut, error = self._try_cut(draw(compiled, stage, stage_idx=idx, stage_total=total_stages), part_id, look)
            if cut is None or _flaws(cut):
                if cancel_event is not None and cancel_event.is_set():
                    raise JobCancelledError("UI kit generation cancelled")
                # Mostly a matter of luck: another seed usually gives plain edges, an even pixel grid and a clean face.
                again = compile_recipe({**recipe, "ui_parts": [part_id], "seed": compiled["seed"] + 100}, catalog=self.styles)
                second, error = self._try_cut(
                    draw(again, again["stages"][0], "drawings_retry", stage_idx=idx, stage_total=total_stages),
                    part_id,
                    look,
                )
                if second and (cut is None or _flaws(second) < _flaws(cut)):
                    cut = second
            if cut is None:
                raise RuntimeError(f"The {part_id} could not be cut out after two drawings: {error}")
            cuts[part_id] = cut
        folder = run_dir / "ui_kit"
        manifest = write_kit(cuts, folder, look=look, base_dir=recipe.get("ui_from") or None, description=(recipe.get("prompt_zh") or recipe.get("prompt") or "").strip())
        info = {"make": make, "look": look, "folder": str(folder), "manifest": manifest, "drawn": list(cuts)}
        return folder / manifest["overview"], info, check_kit(folder)

    @staticmethod
    def _try_cut(drawing: Path, part_id: str, look: str) -> tuple[dict[str, Any] | None, str]:
        try:
            return cut_part(drawing, part_id, look), ""
        except ValueError as exc:
            return None, str(exc)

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
        if results:
            # Remember the batch as it was asked for, not its last line.
            self.store.update_project(project_id, config={"last_recipe": {**base_recipe, "batch_prompts": prompts}})
        return results

    def verify_all_graphs_live(self) -> dict[str, Any]:
        """Verify every single mode/pipeline compiled graph against a live ComfyUI /object_info."""
        client = self._comfy()
        obj_info = client.object_info()
        report = []
        all_ok = True
        for mode in SUPPORTED_MODES:
            for pipe in SUPPORTED_PIPELINES[mode]:
                compiled = compile_recipe({"mode": mode, "pipeline": pipe, "prompt": "schema verify", "seed": 1}, catalog=self.styles)
                stage_checks = []
                for st in compiled["stages"]:
                    chk = client.verify_graph_schema(st["graph"], obj_info=obj_info)
                    stage_checks.append({"stage": st["name"], **chk})
                    if not chk["ok"]:
                        all_ok = False
                report.append({"mode": mode, "pipeline": pipe, "ok": all(s["ok"] for s in stage_checks), "stages": stage_checks})
        return {"ok": all_ok, "comfy_url": client.base_url, "checked_pipelines": len(report), "pipelines": report}

    def export_artifact(self, artifact_id: str, dest_path: Path | str) -> dict[str, Any]:
        art = self.store.get_artifact(artifact_id)
        if not art:
            raise KeyError(f"Artifact not found: {artifact_id}")
        dst = Path(dest_path).expanduser().resolve()
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(art["image_path"], dst)
        return {"artifact_id": artifact_id, "exported_to": str(dst)}

    def export_folder(self, artifact_id: str, dest_dir: Path | str, *, subfolder: bool = False) -> dict[str, Any]:
        """Copies a kit, an icon set or a pixel screen with all its files."""
        art = self.store.get_artifact(artifact_id)
        if not art:
            raise KeyError(f"Artifact not found: {artifact_id}")
        source = art["extras"].get("ui", {}).get("folder")
        if not source or not Path(source).is_dir():
            raise ValueError("This picture has no folder of files to export")
        dst = Path(dest_dir).expanduser().resolve()
        if subfolder:
            dst = dst / f"{Path(source).name}_{artifact_id[-6:]}"
        names = {p.name for p in Path(source).iterdir()}
        ours = any((dst / m).is_file() for m in (MANIFEST, ICONS_MANIFEST))
        if not ours and dst.is_dir() and any(p.name in names for p in dst.iterdir()):
            raise ValueError(f"The folder already has files with the same names: {dst}")
        if ours and any((old := dst / p.relative_to(source)).exists() and old.read_bytes() != p.read_bytes() for p in Path(source).rglob("*") if p.is_file()):
            # An earlier export. The user may have painted over its pictures.
            dst = next(free for n in itertools.count(2) if not os.path.lexists(free := dst.with_name(f"{dst.name}-{n}")))
        shutil.copytree(source, dst, dirs_exist_ok=True)
        return {"artifact_id": artifact_id, "exported_to": str(dst), "files": sorted(names)}

    def set_comfy_mode(self, mode: str) -> dict[str, Any]:
        if mode not in ("studio", "native"):
            raise ValueError("comfy_mode must be 'studio' or 'native'")
        self.comfy_mode = mode
        return {"comfy_mode": self.comfy_mode, "comfy_url": self.comfy_url, "comfy_alive": self.client.is_alive()}

    def import_local_lora(self, source_path: str, **kwargs: Any) -> dict[str, Any]:
        return import_lora(source_path, self.models, self.store, **kwargs)

    def fetch_lora_registry(self, *, registry_url: str | None = None, refresh: bool = False) -> dict[str, Any]:
        return fetch_remote_registry(self.data_dir, self.store, registry_url=registry_url, refresh=refresh)

    def resolve_lora_url(self, url: str) -> dict[str, Any]:
        return resolve_lora_url(url)

    def install_lora_from_registry(
        self,
        registry_id: str,
        *,
        registry_url: str | None = None,
        favorite: bool = False,
        progress_cb: Any = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        reg = self.fetch_lora_registry(registry_url=registry_url, refresh=False)
        match = next((x for x in reg["loras"] if x["id"] == registry_id), None)
        if not match:
            raise KeyError(f"LoRA '{registry_id}' not found in registry ({reg['registry_url']})")
        return install_lora_from_spec(match, self.models, self.store, favorite=favorite, progress_cb=progress_cb, cancel_event=cancel_event)

    def install_lora_from_url(
        self,
        url: str,
        *,
        file: str | None = None,
        display_name: str | None = None,
        family: str | None = None,
        base_variant: str | None = None,
        category: str | None = None,
        trigger_word: str | None = None,
        recommended_strength: float | None = None,
        nsfw: bool | None = None,
        favorite: bool = False,
        progress_cb: Any = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        clean_file_rel: str | None = None
        clean_filename: str | None = None
        if file is not None and str(file).strip():
            raw_file = str(file).strip()
            norm_rel = raw_file.replace("\\", "/")
            parts = [p for p in norm_rel.split("/") if p]
            if norm_rel.startswith("/") or ".." in parts or "." in parts:
                raise ValueError(f"Invalid LoRA file override {file!r}: path traversal is not allowed")
            suffix = Path(parts[-1]).suffix.lower()
            if suffix in UNSAFE_WEIGHT_EXTENSIONS or suffix != ".safetensors":
                raise ValueError(
                    f"Blocked unsafe weight format '{suffix or '<none>'}'. Only .safetensors LoRAs are allowed (zero pickle risk)."
                )
            clean_file_rel = "/".join(parts)
            clean_filename = _sanitize_filename(parts[-1])

        resolved = self.resolve_lora_url(url)
        spec = dict(resolved)
        if clean_file_rel and clean_filename:
            spec["file"] = clean_file_rel
            spec["selected_file"] = clean_file_rel
            spec["filename"] = clean_filename
        else:
            spec["file"] = resolved["selected_file"]
        if display_name:
            spec["display_name"] = display_name
        if family:
            spec["family"] = family
        if base_variant:
            spec["base_variant"] = base_variant
        if category:
            spec["category"] = category
        if trigger_word is not None:
            spec["trigger_word"] = trigger_word
        if recommended_strength is not None:
            spec["recommended_strength"] = float(recommended_strength)
        if nsfw is not None:
            spec["nsfw"] = bool(nsfw)
        typed = {
            "display_name": display_name, "family": family, "base_variant": base_variant, "category": category,
            "trigger_word": trigger_word, "recommended_strength": recommended_strength, "nsfw": nsfw,
        }
        given = {name for name, value in typed.items() if value is not None}
        return install_lora_from_spec(spec, self.models, self.store, favorite=favorite, given=given, progress_cb=progress_cb, cancel_event=cancel_event)

    def update_lora_meta(self, lora_id: str, **fields: Any) -> dict[str, Any]:
        return self.store.update_lora_meta(lora_id, **fields)

    def uninstall_lora(self, lora_id: str, *, delete_file: bool = False) -> dict[str, Any]:
        return uninstall_lora(lora_id, self.store, delete_file=delete_file)

    def quick_test_lora(
        self,
        project_id: str,
        lora_id: str,
        *,
        prompt: str | None = None,
        seed: int = 4242,
    ) -> dict[str, Any]:
        """Run a 1-click same-seed Baseline vs LoRA A/B check and compute pixel-space Delta%."""
        import numpy as np

        lora = self.store.get_lora(lora_id)
        if not lora:
            raise KeyError(f"Installed LoRA not found: {lora_id}")
        fam = lora["family"] if lora["family"] in ("krea2", "moss", "zimage", "anima") else "krea2"
        variant = lora.get("base_variant", "default")
        trig = lora.get("trigger_word", "").strip()
        base_prompt = (prompt or "").strip() or recommended_test_prompt(lora.get("category", "style"), fam, trigger_word="")
        full_prompt = f"{trig}, {base_prompt}" if (trig and trig.lower() not in base_prompt.lower()) else base_prompt

        common: dict[str, Any] = {
            "mode": "concept",
            "pipeline": fam,
            "prompt": full_prompt,
            "prompt_zh": full_prompt,
            "width": 768,
            "height": 768,
            "seed": int(seed),
            "source_image": "",
        }
        if fam == "moss":
            common["fast_8step"] = True
        elif fam == "anima":
            common["fast_8step"] = True
        elif fam == "zimage" and variant == "turbo":
            common["checkpoint"] = "z_image_turbo_int8_convrot.safetensors"
            common["steps"] = 8
            common["cfg"] = 1.0
            common["fast_8step"] = False
        elif fam == "zimage":
            common["fast_8step"] = True

        art_base = self.run_recipe(project_id, {**common, "loras": []}, remember=False)
        art_lora = self.run_recipe(
            project_id,
            {
                **common,
                "loras": [
                    {
                        "filename": lora["filename"],
                        "strength": float(lora.get("recommended_strength", 0.85)),
                        "family": fam,
                        "base_variant": variant,
                        "trigger_word": trig,
                    }
                ],
            },
            parent_artifact_id=art_base["id"],
            remember=False,
        )

        with Image.open(art_base["image_path"]) as ia, Image.open(art_lora["image_path"]) as ib:
            a = np.asarray(ia.convert("RGB").resize((256, 256), Image.Resampling.BILINEAR), dtype=np.float32)
            b = np.asarray(ib.convert("RGB").resize((256, 256), Image.Resampling.BILINEAR), dtype=np.float32)
        delta_pct = round(float(np.mean(np.abs(a - b)) / 255.0 * 100.0), 2)

        return {
            "lora": lora,
            "baseline_artifact": art_base,
            "lora_artifact": art_lora,
            "delta_pct": delta_pct,
            "effective_shift": delta_pct >= 2.0,
            "prompt_used": full_prompt,
            "seed": int(seed),
            "default_registry_url": DEFAULT_REGISTRY_URL,
        }

    def list_candidate_loras(self) -> list[dict[str, Any]]:
        return list_candidate_loras(self.models, self.store)

    def promote_candidate_loras(self, candidate_ids: list[str], *, download_missing: bool = True) -> dict[str, Any]:
        return promote_candidate_loras(self.models, self.store, candidate_ids, download_missing=download_missing)

    def export_training_kit(self, **kwargs: Any) -> dict[str, Any]:
        return export_lora_training_kit(**kwargs)

    # --- V2.1 Presets, Visual Blocks, Style Reverse, Strength Sweep, QA & Project Mgmt ---

    def _scratch_project_id(self) -> str:
        proj = self.store.get_project("lora-quick-test")
        if not proj:
            proj = self.store.create_project(
                "LoRA Quick A/B Test",
                self.projects_root / "lora-quick-test",
                project_id="lora-quick-test",
            )
        return proj["id"]

    def list_presets(
        self,
        *,
        query: str = "",
        category: str | None = None,
        mood: str | None = None,
        engine: str | None = None,
        include_non_commercial: bool = False,
        include_nsfw: bool = False,
        limit: int = 100,
    ) -> dict[str, Any]:
        items = self.presets.search(
            query=query,
            category=category,
            mood=mood,
            engine=engine,
            limit=limit,
        )
        if not include_non_commercial:
            items = [p for p in items if p.get("commercial_ok", True) or p.get("outputs_commercial_ok", False)]
        if not include_nsfw:
            items = [p for p in items if not p.get("nsfw", False)]
        return {
            "presets": items,
            "categories": self.presets.categories(),
            "moods": self.presets.moods(),
            "total": self.presets.count(),
            "opt_in_packs": self.presets.opt_in_packs() if callable(self.presets.opt_in_packs) else self.presets.opt_in_packs,
        }

    def resolve_preset(self, preset_ref: str) -> dict[str, Any]:
        resolved = self.presets.resolve(preset_ref)
        if not resolved:
            raise KeyError(f"Preset not found: {preset_ref}")
        return resolved

    def list_visual_blocks(self) -> dict[str, Any]:
        return {
            "rails": self.visual_blocks.rails(),
            "blocks": self.visual_blocks.list(),
        }

    def reverse_analyze(self, image_path: str, *, vlm_profile: str = "qwen3_vl_4b") -> dict[str, Any]:
        src = self.check_image(image_path)
        backend = self._effective_backend()

        def _pre_release() -> None:
            if backend == "comfyui" and (self.client.is_alive() or self.managed.running):
                try:
                    c = self.client if self.client.is_alive() else ComfyUIClient(self.managed.url)
                    c.free_vram()
                except Exception:
                    pass

        reg = self.fetch_lora_registry(refresh=False)
        try:
            folders = self.models.folders()
        except Exception:
            folders = []
        return analyze_reference_image(
            src,
            backend=backend,
            vlm_profile=vlm_profile,
            model_folders=folders,
            pre_release_cb=_pre_release,
            style_catalog=self.styles,
            preset_catalog=self.presets,
            loras=reg.get("loras") or [],
        )

    def reverse_compile(
        self,
        analysis: dict[str, Any],
        *,
        keep: dict[str, bool] | None = None,
        strategy: str = "fresh_twist",
        custom_subject: str = "",
        custom_subject_zh: str = "",
        target_engine: str | None = None,
        selected_style_id: str | None = None,
        selected_lora_id: str | None = None,
    ) -> dict[str, Any]:
        return compile_reverse_recipe(
            analysis,
            keep=keep,
            strategy=strategy,
            custom_subject=custom_subject,
            custom_subject_zh=custom_subject_zh,
            target_engine=target_engine,
            selected_style_id=selected_style_id,
            selected_lora_id=selected_lora_id,
        )

    def run_strength_sweep(
        self,
        lora_id: str,
        *,
        prompt: str | None = None,
        strengths: list[float] | None = None,
        seed: int = 4242,
        progress_cb: Any = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        lora = self.store.get_lora(lora_id)
        if not lora:
            raise KeyError(f"Installed LoRA not found: {lora_id}")
        fam = lora["family"] if lora["family"] in ("krea2", "moss", "zimage", "anima") else "krea2"
        trig = lora.get("trigger_word", "").strip()
        base_prompt = (prompt or "").strip() or recommended_test_prompt(lora.get("category", "style"), fam, trigger_word="")
        full_prompt = f"{trig}, {base_prompt}" if (trig and trig.lower() not in base_prompt.lower()) else base_prompt
        vals = [float(s) for s in (strengths or ([0.0, 0.6, 0.85, 1.0] if lora.get("category") == "pixel" else [0.0, 0.5, 0.8, 1.1]))]
        pid = self._scratch_project_id()
        base_recipe: dict[str, Any] = {
            "mode": "concept",
            "pipeline": fam,
            "prompt": full_prompt,
            "prompt_zh": full_prompt,
            "width": 768,
            "height": 768,
            "seed": int(seed),
            "source_image": "",
            "fast_8step": fam in ("moss", "anima", "zimage"),
            "loras": [
                {
                    "id": lora["id"],
                    "filename": lora["filename"],
                    "strength": float(lora.get("recommended_strength", 0.85)),
                    "family": fam,
                    "base_variant": lora.get("base_variant", "default"),
                    "trigger_word": trig,
                }
            ],
        }
        items: list[dict[str, Any]] = []
        total = max(1, len(vals))
        for idx, strength in enumerate(vals):
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelledError("Strength sweep cancelled")
            r = dict(base_recipe)
            if strength <= 0.0:
                r["loras"] = []
            else:
                r["loras"] = [{**base_recipe["loras"][0], "strength": strength}]
            label = f"Strength {strength:.2f}"
            if progress_cb:
                progress_cb({"stage_index": idx, "stage_total": total, "stage_label": label, "step": 0, "max_steps": 1, "percent": round((idx / total) * 100.0, 1)})

            def _tile_progress(p: dict[str, Any], _idx: int = idx, _label: str = label) -> None:
                if not progress_cb:
                    return
                inner = float(p.get("percent", 0.0))
                overall = round(min(100.0, ((_idx + min(100.0, max(0.0, inner)) / 100.0) / total) * 100.0), 1)
                progress_cb({
                    **p,
                    "stage_index": _idx,
                    "stage_total": total,
                    "stage_label": _label,
                    "percent": overall,
                })

            art = self.run_recipe(
                pid,
                r,
                remember=False,
                progress_cb=_tile_progress if progress_cb else None,
                cancel_event=cancel_event,
            )
            items.append({"strength": strength, "artifact": art})
        return {
            "lora": lora,
            "seed": int(seed),
            "prompt_used": full_prompt,
            "items": items,
        }

    def run_vary_grid(
        self,
        project_id: str,
        recipe: dict[str, Any],
        *,
        count: int = 2,
        strategy: str = "safe_creative",
        progress_cb: Any = None,
        cancel_event: threading.Event | None = None,
    ) -> list[dict[str, Any]]:
        variants = compile_vary_recipes(recipe, count=max(1, min(int(count), 4)), strategy=strategy)
        results: list[dict[str, Any]] = []
        total = max(1, len(variants))
        for idx, v_recipe in enumerate(variants):
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelledError("Vary grid cancelled")
            label = f"Take {idx + 1}/{total}"
            if progress_cb:
                progress_cb({"stage_index": idx, "stage_total": total, "stage_label": label, "step": 0, "max_steps": 1, "percent": round((idx / total) * 100.0, 1)})

            def _take_progress(p: dict[str, Any], _idx: int = idx, _label: str = label) -> None:
                if not progress_cb:
                    return
                inner = float(p.get("percent", 0.0))
                overall = round(min(100.0, ((_idx + min(100.0, max(0.0, inner)) / 100.0) / total) * 100.0), 1)
                progress_cb({
                    **p,
                    "stage_index": _idx,
                    "stage_total": total,
                    "stage_label": _label,
                    "percent": overall,
                })

            results.append(
                self.run_recipe(
                    project_id,
                    v_recipe,
                    remember=(idx == 0),
                    progress_cb=_take_progress if progress_cb else None,
                    cancel_event=cancel_event,
                )
            )
        return results

    def evaluate_qa(
        self,
        image_path: str,
        *,
        mode: str = "concept",
        reference_path: str | None = None,
        mask_path: str | None = None,
        max_colors: int = 32,
        pipeline: str | None = None,
    ) -> dict[str, Any]:
        return evaluate_artifact(
            image_path,
            mode=mode,
            reference_path=reference_path,
            mask_path=mask_path,
            max_colors=max_colors,
            pipeline=pipeline,
        )

    def lint_recipe(self, recipe: dict[str, Any]) -> dict[str, Any]:
        return lint_recipe_before_render(recipe, loras=recipe.get("loras"))

    def apply_qa_fix(self, recipe: dict[str, Any], fix_action: dict[str, Any]) -> dict[str, Any]:
        return apply_qa_fix(recipe, fix_action)

    def qa_check_static(self) -> dict[str, Any]:
        return check_static_catalog()

    def qa_check_reverse(self) -> dict[str, Any]:
        return check_reverse_benchmark()

    def check_presets_gate(self) -> dict[str, Any]:
        return check_presets_catalog()

    qa_check_presets = check_presets_gate

    def set_civitai_token(self, token: str) -> dict[str, Any]:
        return set_civitai_token(token)

    def get_civitai_token_status(self) -> dict[str, Any]:
        return get_civitai_token_status()

    def lora_budget(self, loras: list[dict[str, Any]]) -> dict[str, Any]:
        return compute_lora_budget(loras)

    def rename_project(self, project_id: str, name: str) -> dict[str, Any]:
        return self.store.rename_project(project_id, name)

    def delete_project(self, project_id: str) -> dict[str, Any]:
        return self.store.delete_project(project_id)

    def set_project_style_lock(self, project_id: str, style_lock: dict[str, Any] | None) -> dict[str, Any]:
        return self.store.update_project(project_id, config={"style_lock": style_lock})

    def star_artifact(self, artifact_id: str, starred: bool) -> dict[str, Any]:
        return self.store.set_artifact_starred(artifact_id, starred)

    def delete_artifact(self, artifact_id: str) -> dict[str, Any]:
        return self.store.delete_artifact(artifact_id)

    def list_my_presets(self) -> list[dict[str, Any]]:
        return self.store.list_my_presets()

    def save_my_preset(self, name: str, recipe: dict[str, Any], *, category: str = "custom", preset_id: str | None = None) -> dict[str, Any]:
        return self.store.save_my_preset(name, recipe, category=category, preset_id=preset_id)

    def delete_my_preset(self, preset_id: str) -> dict[str, Any]:
        return self.store.delete_my_preset(preset_id)
