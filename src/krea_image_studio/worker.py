"""Line-delimited JSON-RPC stdio worker invoked by the Electron desktop shell."""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any

from .graphs import compile_recipe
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
        art = service.import_image_to_project(params["project_id"], params["path"], role=params.get("role", "source"))
        return {"artifact": art, "state": service.get_state(params["project_id"])}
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
    if method == "models.inspect":
        return service.models.inspect()
    if method == "models.select":
        service.models.primary_dir = Path(params["path"]).expanduser().resolve()
        return service.models.inspect()
    if method == "models.downloadGroup":
        return service.models.download_group(params["group_id"], dry_run=bool(params.get("dry_run", False)))
    if method == "loras.list":
        return {"loras": service.store.list_loras(family=params.get("family"), category=params.get("category"))}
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
    service = StudioService()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req_id = None
        try:
            msg = json.loads(line)
            req_id = msg.get("id")
            result = dispatch(service, msg["method"], msg.get("params") or {})
            out = {"id": req_id, "ok": True, "result": result}
        except Exception as exc:
            out = {"id": req_id, "ok": False, "error": str(exc), "trace": traceback.format_exc()[-800:]}
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
