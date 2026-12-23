"""Line-delimited JSON-RPC stdio worker invoked by the Electron desktop shell."""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any

from .graphs import compile_recipe
from .data_move import DataMoveError
from .service import StudioService


def dispatch(service: StudioService, method: str, params: dict[str, Any]) -> Any:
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
                limit=int(params.get("limit", 80)),
            ),
            "categories": service.styles.categories(),
            "total": service.styles.count(),
        }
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
    if method == "runtime.verifyNodes":
        return service.verify_all_graphs_live()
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
    if method == "models.select":
        service.models.primary_dir = Path(params["path"]).expanduser().resolve()
        return service.models.inspect()
    if method == "models.downloadGroup":
        return service.models.download_group(params["group_id"], dry_run=bool(params.get("dry_run", False)))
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
        pid = params.get("project_id")
        if not pid:
            proj = service.store.get_project("lora-quick-test")
            if not proj:
                proj = service.store.create_project("LoRA Quick A/B Test", service.projects_root / "lora-quick-test", project_id="lora-quick-test")
            pid = proj["id"]
        res = service.quick_test_lora(
            pid,
            str(params["lora_id"]),
            prompt=params.get("prompt") or None,
            seed=int(params.get("seed", 4242)),
        )
        return {**res, "state": service.get_state(project_id=pid)}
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
            category=params.get("category", "style"),
            trigger_word=params.get("trigger_word", ""),
            recommended_strength=float(params.get("strength", 0.85)),
            nsfw=bool(params.get("nsfw", False)),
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
    if method == "bundle.create":
        return service.models.create_offline_bundle(params["output_dir"], groups=params.get("groups"))
    if method == "bundle.verify":
        return service.models.verify_offline_bundle(params["manifest_path"])
    if method == "bundle.install":
        return service.models.install_offline_bundle(params["manifest_path"], mode=params.get("mode", "reference"))
    raise KeyError(f"Unknown RPC method: {method}")


def main() -> int:
    try:
        service: StudioService | None = StudioService()
        refused = ""
    except DataMoveError as exc:
        # Answer every request with the reason instead of exiting, so the window can show it.
        service, refused = None, str(exc)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req_id = None
        try:
            msg = json.loads(line)
            req_id = msg.get("id")
            if service is None:
                raise DataMoveError(refused)
            result = dispatch(service, msg["method"], msg.get("params") or {})
            out = {"id": req_id, "ok": True, "result": result}
        except Exception as exc:
            out = {"id": req_id, "ok": False, "error": str(exc), "trace": traceback.format_exc()[-800:]}
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
