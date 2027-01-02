"""Line-delimited JSON-RPC stdio worker invoked by the Electron desktop shell."""

from __future__ import annotations

import json
import sys
import threading
import traceback
from collections.abc import Iterable
from typing import Any, TextIO

from libkakunouko import KitError

from .graphs import compile_recipe
from .data_move import DataMoveError
from .models import fills_models
from .service import StudioService


def dispatch(service: StudioService, method: str, params: dict[str, Any]) -> Any:
    service.check_data()
    if method == "state":
        return service.get_state(project_id=params.get("project_id"))
    if method == "doctor":
        return service.doctor()
    if method == "project.new":
        proj = service.create_project(name=params.get("name") or "Untitled Project", mode=params.get("mode", "concept"))
        return {"project": proj, "state": service.get_state(proj["id"])}
    if method == "project.sample":
        res = service.create_sample_project(params["sample_id"])
        return {**res, "state": service.get_state(res["project"]["id"])}
    if method == "project.open":
        return service.get_state(project_id=params["project_id"])
    if method == "project.setMode":
        service.store.update_project(params["project_id"], active_mode=params["mode"])
        return service.get_state(project_id=params["project_id"])
    if method == "project.importImage":
        pid = params.get("project_id")
        if not pid:
            service.check_image(params["path"])
            pid = service.create_project(name=params.get("name") or "Untitled Project", mode=params.get("mode", "concept"))["id"]
        art = service.import_image_to_project(pid, params["path"], role=params.get("role", "source"), make_active=bool(params.get("make_active", True)))
        return {"artifact": art, "state": service.get_state(pid)}
    if method == "mask.load":
        return {"data_url": service.load_mask_data_url(params["project_id"], str(params["path"]))}
    if method == "mask.save":
        mask_path = service.save_mask_data_url(params["project_id"], params["data_url"])
        return {"mask_path": mask_path}
    if method == "styles.search":
        return {
            "styles": service.styles.search(
                query=params.get("query", ""),
                category=params.get("category") or None,
                mood=params.get("mood") or None,
                engine=params.get("engine") or None,
                featured_only=bool(params.get("featured_only", False)),
                limit=int(params.get("limit", 80)),
            ),
            "categories": service.styles.categories(),
            "moods": service.styles.moods(),
            "total": service.styles.count(),
        }
    if method == "presets.list":
        return service.list_presets(
            query=params.get("query", ""),
            category=params.get("category") or None,
            mood=params.get("mood") or None,
            engine=params.get("engine") or None,
            include_non_commercial=bool(params.get("include_non_commercial", False)),
            include_nsfw=bool(params.get("include_nsfw", False)),
            limit=int(params.get("limit", 100)),
        )
    if method == "presets.resolve":
        return service.resolve_preset(str(params["preset_ref"]))
    if method == "presets.saveCustom":
        rec = service.save_my_preset(
            str(params["name"]),
            dict(params.get("recipe") or {}),
            category=str(params.get("category") or "custom"),
            preset_id=params.get("preset_id") or None,
        )
        return {"preset": rec, "my_presets": service.list_my_presets()}
    if method == "presets.deleteCustom":
        rec = service.delete_my_preset(str(params["preset_id"]))
        return {"deleted": rec, "my_presets": service.list_my_presets()}
    if method == "blocks.list":
        return service.list_visual_blocks()
    if method == "reverse.analyze":
        return service.reverse_analyze(
            str(params["image_path"]),
            vlm_profile=str(params.get("vlm_profile") or "qwen3_vl_4b"),
        )
    if method == "reverse.compile":
        return service.reverse_compile(
            dict(params["analysis"]),
            keep=params.get("keep"),
            strategy=str(params.get("strategy") or "fresh_twist"),
            custom_subject=str(params.get("custom_subject") or ""),
            custom_subject_zh=str(params.get("custom_subject_zh") or ""),
            target_engine=params.get("target_engine") or None,
            selected_style_id=params.get("selected_style_id") or None,
            selected_lora_id=params.get("selected_lora_id") or None,
        )
    if method == "recipe.compile":
        return compile_recipe(params["recipe"], catalog=service.styles)
    if method == "job.run":
        art = service.run_recipe(params["project_id"], params["recipe"], parent_artifact_id=params.get("parent_artifact_id"))
        return {"artifact": art, "state": service.get_state(params["project_id"])}
    if method == "job.runBatch":
        arts = service.run_batch(
            params["project_id"],
            params["recipe"],
            params.get("prompts") or [],
            prompts_zh=params.get("prompts_zh"),
        )
        return {"artifacts": arts, "state": service.get_state(params["project_id"])}
    if method == "job.vary":
        arts = service.run_vary_grid(
            params["project_id"],
            params["recipe"],
            count=int(params.get("count", 2)),
            strategy=str(params.get("strategy") or "safe_creative"),
        )
        return {"artifacts": arts, "state": service.get_state(params["project_id"])}
    if method == "job.cancel":
        return service.cancel_active_job()
    if method == "runtime.verifyNodes":
        return service.verify_all_graphs_live()
    if method == "runtime.setEndpoint":
        return service.set_runtime_endpoint(params.get("remote_url"))
    if method == "qa.evaluate":
        return service.evaluate_qa(
            str(params["image_path"]),
            mode=str(params.get("mode") or "concept"),
            reference_path=params.get("reference_path") or None,
            mask_path=params.get("mask_path") or None,
            max_colors=int(params.get("max_colors", 32)),
            pipeline=params.get("pipeline") or None,
        )
    if method == "qa.lint":
        return service.lint_recipe(dict(params["recipe"]))
    if method == "qa.applyFix":
        return {"recipe": service.apply_qa_fix(dict(params["recipe"]), dict(params["fix_action"]))}
    if method == "qa.checkStatic":
        return service.qa_check_static()
    if method == "qa.checkReverse":
        return service.qa_check_reverse()
    if method == "qa.checkPresets":
        return service.check_presets_gate()
    if method == "project.rename":
        proj = service.rename_project(str(params["project_id"]), str(params["name"]))
        return {"project": proj, "state": service.get_state(proj["id"])}
    if method == "project.delete":
        deleted = service.delete_project(str(params["project_id"]))
        return {"deleted": deleted, "state": service.get_state()}
    if method == "project.setStyleLock":
        proj = service.set_project_style_lock(str(params["project_id"]), params.get("style_lock"))
        return {"project": proj, "state": service.get_state(proj["id"])}
    if method == "artifact.star":
        art = service.star_artifact(str(params["artifact_id"]), bool(params.get("starred", True)))
        return {"artifact": art, "state": service.get_state(art["project_id"])}
    if method == "artifact.delete":
        art = service.delete_artifact(str(params["artifact_id"]))
        return {"deleted": art, "state": service.get_state(art["project_id"])}
    if method == "pipeline.chain":
        service.chain_artifact(params["project_id"], params["artifact_id"], params["target_mode"])
        return service.get_state(project_id=params["project_id"])
    if method == "pipeline.clearSource":
        service.store.update_project(params["project_id"], active_source_artifact_id=None)
        return service.get_state(project_id=params["project_id"])
    if method == "artifact.export":
        return service.export_artifact(params["artifact_id"], params["dest_path"])
    if method == "artifact.exportFolder":
        return service.export_folder(params["artifact_id"], params["dest_dir"], subfolder=True)
    if method == "models.inspect":
        return service.models.inspect()
    if method == "kit.release":
        # Jobs and this run one after another, so no picture is being drawn now.
        service.managed.stop()
        return {}
    if method == "data.get":
        return service.data_location()
    if method == "data.move":
        return service.move_data(params["path"])
    if method == "loras.list":
        return {
            "loras": service.store.list_loras(
                family=params.get("family"),
                category=params.get("category"),
                favorite_only=bool(params.get("favorite_only", False)),
            )
        }
    if method == "loras.registry":
        return service.fetch_lora_registry(
            registry_url=params.get("registry_url") or None,
            refresh=bool(params.get("refresh", False)),
        )
    if method == "loras.resolveUrl":
        return service.resolve_lora_url(str(params["url"]))
    if method == "loras.installFromRegistry":
        res = service.install_lora_from_registry(
            str(params["registry_id"]),
            registry_url=params.get("registry_url") or None,
            favorite=bool(params.get("favorite", False)),
        )
        return {
            **res,
            "loras": service.store.list_loras(),
            "registry": service.fetch_lora_registry(registry_url=params.get("registry_url") or None, refresh=False),
        }
    if method == "loras.installFromUrl":
        res = service.install_lora_from_url(
            str(params["url"]),
            file=params.get("file") or None,
            display_name=params.get("display_name") or None,
            family=params.get("family") or None,
            base_variant=params.get("base_variant") or None,
            category=params.get("category") or None,
            trigger_word=params.get("trigger_word"),
            recommended_strength=params.get("recommended_strength"),
            nsfw=params.get("nsfw"),
            favorite=bool(params.get("favorite", False)),
        )
        return {**res, "loras": service.store.list_loras()}
    if method == "loras.updateMeta":
        rec = service.update_lora_meta(
            str(params["lora_id"]),
            display_name=params.get("display_name"),
            family=params.get("family"),
            base_variant=params.get("base_variant"),
            category=params.get("category"),
            trigger_word=params.get("trigger_word"),
            recommended_strength=params.get("recommended_strength"),
            nsfw=params.get("nsfw"),
            favorite=params.get("favorite"),
            tags=params.get("tags"),
        )
        return {"lora": rec, "loras": service.store.list_loras()}
    if method == "loras.uninstall":
        res = service.uninstall_lora(str(params["lora_id"]), delete_file=bool(params.get("delete_file", False)))
        return {**res, "loras": service.store.list_loras()}
    if method == "loras.quickTest":
        pid = service._scratch_project_id()
        res = service.quick_test_lora(
            pid,
            str(params["lora_id"]),
            prompt=params.get("prompt") or None,
            seed=int(params.get("seed", 4242)),
        )
        active_pid = params.get("project_id") or pid
        return {**res, "state": service.get_state(project_id=active_pid)}
    if method == "loras.strengthSweep":
        return service.run_strength_sweep(
            str(params["lora_id"]),
            prompt=params.get("prompt") or None,
            strengths=params.get("strengths") or None,
            seed=int(params.get("seed", 4242)),
        )
    if method == "loras.budget":
        return service.lora_budget(list(params.get("loras") or []))
    if method == "loras.setCivitaiToken":
        return service.set_civitai_token(str(params.get("token") or ""))
    if method == "loras.civitaiTokenStatus":
        return service.get_civitai_token_status()
    if method == "loras.candidates":
        return {"candidates": service.list_candidate_loras()}
    if method == "loras.promote":
        res = service.promote_candidate_loras(
            list(params.get("candidate_ids") or []),
            download_missing=bool(params.get("download_missing", True)),
        )
        return {**res, "loras": service.store.list_loras(), "candidates": service.list_candidate_loras()}
    if method == "loras.import":
        rec = service.import_local_lora(
            params["path"],
            category=params.get("category"),
            trigger_word=params.get("trigger_word"),
            recommended_strength=None if params.get("strength") is None else float(params["strength"]),
            nsfw=params.get("nsfw"),
        )
        return {"lora": rec, "loras": service.store.list_loras()}
    if method == "loras.exportTrainingKit":
        return service.export_training_kit(
            name=params["name"],
            target_family=params.get("target_family", "krea2"),
            trigger_word=params.get("trigger_word", "custom_style"),
            dataset_images=params.get("dataset_images", []),
            output_dir=params["output_dir"],
            resolution=int(params.get("resolution", 768)),
            steps=int(params.get("steps", 1500)),
        )
    if method == "comfy.setMode":
        return service.set_comfy_mode(params["mode"])
    raise KeyError(f"Unknown RPC method: {method}")


def problem_of(exc: BaseException) -> dict[str, Any]:
    """What the environment page needs to explain an error of kakunouko."""
    if isinstance(exc, InterruptedError):
        return {"key": "cancelled"}
    if isinstance(exc, KitError):
        return {"key": exc.key, "detail": str(exc), "values": exc.values}
    return {"key": "app.failed", "detail": str(exc)}


# These replace what ComfyUI may have open.
CHANGING = {"repair", "clean", "locations.move"}

# Stream ops that actively drive ComfyUI and should trigger /interrupt when cancelled.
COMFY_STREAM_OPS = frozenset({"job.run", "loras.strengthSweep", "job.vary"})


class Worker:
    def __init__(self, service: StudioService | None, refused: str, out: TextIO) -> None:
        self.service, self.refused, self.out = service, refused, out
        self._writing = threading.Lock()
        self._state_lock = threading.Lock()
        self._stops: dict[Any, threading.Event] = {}
        self._stream_ops: dict[Any, str] = {}
        self._threads: list[threading.Thread] = []

    def send(self, message: dict[str, Any]) -> None:
        with self._writing:
            self.out.write(json.dumps(message, ensure_ascii=False) + "\n")
            self.out.flush()

    def fail(self, req_id: Any, exc: BaseException) -> None:
        self.send({"id": req_id, "ok": False, "error": str(exc), "problem": problem_of(exc), "trace": "".join(traceback.format_exception(exc))[-800:]})

    def run(self, lines: Iterable[str]) -> None:
        for line in lines:
            if not line.strip():
                continue
            req_id = None
            try:
                message = json.loads(line)
                req_id, method, params = message.get("id"), message["method"], message.get("params") or {}
                if self.service is None:
                    raise DataMoveError(self.refused)
                if method == "kit.cancel":
                    with self._state_lock:
                        stop = self._stops.get(params.get("id"))
                    if stop is not None:
                        stop.set()
                elif method == "stream.cancel":
                    target_id = params.get("id")
                    with self._state_lock:
                        stop = self._stops.get(target_id)
                        op_name = self._stream_ops.get(target_id)
                    if stop is not None:
                        stop.set()
                    if op_name in COMFY_STREAM_OPS:
                        self.service.cancel_active_job()
                elif method == "kit.call":
                    # A download takes minutes; the rest of the app goes on meanwhile.
                    stop = threading.Event()
                    t = threading.Thread(target=self._kit, args=(req_id, params["method"], params.get("params") or {}, stop))
                    with self._state_lock:
                        self._stops[req_id] = stop
                        self._threads = [th for th in self._threads if th.is_alive()]
                        self._threads.append(t)
                    t.start()
                elif method == "stream.call":
                    # Non-blocking background execution with streaming progress and cancellation.
                    op_method = str(params["method"])
                    stop = threading.Event()
                    t = threading.Thread(target=self._stream, args=(req_id, op_method, params.get("params") or {}, stop))
                    with self._state_lock:
                        self._stops[req_id] = stop
                        self._stream_ops[req_id] = op_method
                        self._threads = [th for th in self._threads if th.is_alive()]
                        self._threads.append(t)
                    t.start()
                elif method == "data.move":
                    with self._state_lock:
                        active_streams = list(self._stream_ops.values())
                        has_active_bg = bool(self._stops)
                    if active_streams or has_active_bg:
                        detail = ", ".join(active_streams) if active_streams else "background task"
                        raise DataMoveError(
                            f"Cannot move the data folder while a background stream is active ({detail}). "
                            "Wait for it to finish or cancel it first."
                        )
                    self.send({"id": req_id, "ok": True, "result": dispatch(self.service, method, params)})
                else:
                    self.send({"id": req_id, "ok": True, "result": dispatch(self.service, method, params)})
            except Exception as exc:
                self.fail(req_id, exc)
        with self._state_lock:
            stops = list(self._stops.values())
            threads = list(self._threads)
        for stop in stops:
            stop.set()
        for thread in threads:
            thread.join()
        if self.service:
            self.service.close()

    def _kit(self, req_id: Any, method: str, params: dict[str, Any], stop: threading.Event) -> None:
        changing = method in CHANGING
        try:
            if changing:
                self.service.changing.set()
            models = self.service.models
            kit = models.kit_for_new_files() if fills_models(method, params) else models.kit
            result = kit.call(method, progress=lambda p: self.send({"id": req_id, "progress": p}), cancelled=stop.is_set, **params)
            if method in ("locations.set", "locations.move") and params.get("kind") == "models" and not params.get("read_only"):
                models.models_folder_chosen()
            self.send({"id": req_id, "ok": True, "result": result})
        except Exception as exc:
            self.fail(req_id, exc)
        finally:
            if changing:
                self.service.changing.clear()
            with self._state_lock:
                self._stops.pop(req_id, None)

    def _stream(self, req_id: Any, method: str, params: dict[str, Any], stop: threading.Event) -> None:
        progress = lambda p: self.send({"id": req_id, "progress": p})
        try:
            self.service.check_data()
            if method == "job.run":
                art = self.service.run_recipe(
                    params["project_id"],
                    params["recipe"],
                    parent_artifact_id=params.get("parent_artifact_id"),
                    progress_cb=progress,
                    cancel_event=stop,
                )
                result: Any = {"artifact": art, "state": self.service.get_state(params["project_id"])}
            elif method == "job.vary":
                arts = self.service.run_vary_grid(
                    params["project_id"],
                    params["recipe"],
                    count=int(params.get("count", 2)),
                    strategy=str(params.get("strategy") or "safe_creative"),
                    progress_cb=progress,
                    cancel_event=stop,
                )
                result = {"artifacts": arts, "state": self.service.get_state(params["project_id"])}
            elif method == "loras.strengthSweep":
                result = self.service.run_strength_sweep(
                    str(params["lora_id"]),
                    prompt=params.get("prompt") or None,
                    strengths=params.get("strengths") or None,
                    seed=int(params.get("seed", 4242)),
                    progress_cb=progress,
                    cancel_event=stop,
                )
            elif method == "loras.installFromRegistry":
                res = self.service.install_lora_from_registry(
                    str(params["registry_id"]),
                    registry_url=params.get("registry_url") or None,
                    favorite=bool(params.get("favorite", False)),
                    progress_cb=progress,
                    cancel_event=stop,
                )
                result = {
                    **res,
                    "loras": self.service.store.list_loras(),
                    "registry": self.service.fetch_lora_registry(registry_url=params.get("registry_url") or None, refresh=False),
                }
            elif method == "loras.installFromUrl":
                res = self.service.install_lora_from_url(
                    str(params["url"]),
                    file=params.get("file") or None,
                    display_name=params.get("display_name") or None,
                    family=params.get("family") or None,
                    base_variant=params.get("base_variant") or None,
                    category=params.get("category") or None,
                    trigger_word=params.get("trigger_word"),
                    recommended_strength=params.get("recommended_strength"),
                    nsfw=params.get("nsfw"),
                    favorite=bool(params.get("favorite", False)),
                    progress_cb=progress,
                    cancel_event=stop,
                )
                result = {**res, "loras": self.service.store.list_loras()}
            else:
                result = dispatch(self.service, method, params)
            self.send({"id": req_id, "ok": True, "result": result})
        except Exception as exc:
            self.fail(req_id, exc)
        finally:
            with self._state_lock:
                self._stops.pop(req_id, None)
                self._stream_ops.pop(req_id, None)


def main() -> int:
    try:
        service: StudioService | None = StudioService()
        refused = ""
    except DataMoveError as exc:
        # Answer every request with the reason instead of exiting, so the window can show it.
        service, refused = None, str(exc)
    Worker(service, refused, sys.stdout).run(sys.stdin)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
