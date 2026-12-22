"""Managed ComfyUI client, runtime installer, live /object_info validator, and multi-stage VRAM-flushing executor."""

from __future__ import annotations

import json
import mimetypes
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from PIL import Image

from .models import ModelStore
from .postprocess import composite_face_roi, detect_face_roi


class ComfyUIError(RuntimeError):
    pass


class ComfyUIClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8188", studio_key: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.studio_key = studio_key
        self._alive: tuple[float, bool] | None = None

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        h = {"User-Agent": "silent-cartographer"}
        if self.studio_key:
            h["X-Silent-Cartographer-Key"] = self.studio_key
        if extra:
            h.update(extra)
        return h

    ALIVE_TTL = 3.0

    def is_alive(self, timeout: float = 2.0) -> bool:
        # One state refresh asks several times. On Windows a refused local connection takes about
        # two seconds, so reuse a fresh answer instead of probing again.
        now = time.monotonic()
        if self._alive and now - self._alive[0] < self.ALIVE_TTL:
            return self._alive[1]
        try:
            req = urllib.request.Request(f"{self.base_url}/system_stats", headers=self._headers())
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                alive = resp.status == 200
        except Exception:
            alive = False
        self._alive = (time.monotonic(), alive)
        return alive

    def object_info(self, timeout: float = 15.0) -> dict[str, Any]:
        req = urllib.request.Request(f"{self.base_url}/object_info", headers=self._headers())
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def verify_graph_schema(self, graph: dict[str, Any], obj_info: dict[str, Any] | None = None) -> dict[str, Any]:
        """Verify every class_type and required input key against a live ComfyUI /object_info registry."""
        info = obj_info if obj_info is not None else self.object_info()
        errors: list[str] = []
        checked = 0
        for nid, node in graph.items():
            ctype = node.get("class_type", "")
            checked += 1
            if ctype not in info:
                errors.append(f"Node [{nid}] missing class_type '{ctype}' in ComfyUI")
                continue
            spec = info[ctype].get("input", {})
            req_dict = spec.get("required") or {}
            opt_dict = spec.get("optional") or {}
            req_keys: set[str] = set()
            opt_keys: set[str] = set()
            for bucket, target_set in ((req_dict, req_keys), (opt_dict, opt_keys)):
                for key, val in bucket.items():
                    if isinstance(val, list) and len(val) >= 2 and val[0] == "COMFY_AUTOGROW_V3":
                        tmpl = (val[1] or {}).get("template", {})
                        prefix = tmpl.get("prefix", "")
                        names = tmpl.get("names") or [f"{prefix}{i}" for i in range(int(tmpl.get("max", 10)))]
                        min_cnt = int(tmpl.get("min", 1))
                        for idx_n, name in enumerate(names):
                            full = f"{key}.{name}"
                            if bucket is req_dict and idx_n < min_cnt:
                                req_keys.add(full)
                            else:
                                opt_keys.add(full)
                    else:
                        target_set.add(key)
            all_keys = req_keys | opt_keys
            provided = set((node.get("inputs") or {}).keys())
            missing_req = req_keys - provided
            if missing_req:
                errors.append(f"Node [{nid}] {ctype} missing required inputs: {sorted(missing_req)}")
            unknown_keys = provided - all_keys
            if unknown_keys:
                errors.append(f"Node [{nid}] {ctype} has unknown inputs: {sorted(unknown_keys)}")
        return {"ok": len(errors) == 0, "checked_nodes": checked, "errors": errors}

    def free_vram(self, unload_models: bool = True, free_memory: bool = True) -> None:
        """Issue ComfyUI /free between cross-model stages (critical for 12GB RTX 4070 SUPER)."""
        payload = json.dumps({"unload_models": unload_models, "free_memory": free_memory}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/free",
            data=payload,
            headers=self._headers({"Content-Type": "application/json"}),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15):
                pass
        except Exception:
            pass

    def upload_image(self, image_path: Path | str, overwrite: bool = True) -> str:
        src = Path(image_path)
        boundary = f"----KreaStudioBoundary{uuid.uuid4().hex}"
        ctype = mimetypes.guess_type(src.name)[0] or "image/png"
        data = src.read_bytes()
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="image"; filename="{src.name}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n"
        ).encode("utf-8") + data + (
            f"\r\n--{boundary}\r\n"
            f'Content-Disposition: form-data; name="overwrite"\r\n\r\n'
            f"{'true' if overwrite else 'false'}\r\n"
            f"--{boundary}--\r\n"
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/upload/image",
            data=body,
            headers=self._headers({"Content-Type": f"multipart/form-data; boundary={boundary}"}),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            info = json.loads(resp.read().decode("utf-8"))
        return str(info["name"])

    def submit_graph(self, graph: dict[str, Any], timeout_s: float = 900.0) -> list[dict[str, Any]]:
        client_id = f"silent-cartographer-{uuid.uuid4().hex[:8]}"
        payload = json.dumps({"prompt": graph, "client_id": client_id}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/prompt",
            data=payload,
            headers=self._headers({"Content-Type": "application/json"}),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                queued = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ComfyUIError(f"ComfyUI rejected graph ({exc.code}): {detail[:600]}") from exc

        prompt_id = queued["prompt_id"]
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            hist_req = urllib.request.Request(f"{self.base_url}/history/{prompt_id}", headers=self._headers())
            with urllib.request.urlopen(hist_req, timeout=15) as resp:
                hist = json.loads(resp.read().decode("utf-8"))
            if prompt_id in hist:
                entry = hist[prompt_id]
                status = entry.get("status", {})
                if status.get("status_str") == "error":
                    raise ComfyUIError(f"ComfyUI execution failed: {status}")
                images = []
                for node_out in entry.get("outputs", {}).values():
                    for img in node_out.get("images", []):
                        images.append(img)
                if images:
                    return images
                raise ComfyUIError(f"ComfyUI completed prompt {prompt_id} without image outputs")
            time.sleep(0.8)
        raise ComfyUIError(f"Timed out waiting for ComfyUI prompt {prompt_id}")

    def download_output(self, img_meta: dict[str, Any], dest_path: Path) -> Path:
        params = urllib.parse.urlencode({
            "filename": img_meta["filename"],
            "subfolder": img_meta.get("subfolder", ""),
            "type": img_meta.get("type", "output"),
        })
        req = urllib.request.Request(f"{self.base_url}/view?{params}", headers=self._headers())
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(req, timeout=60) as resp:
            dest_path.write_bytes(resp.read())
        return dest_path

    def execute_compiled(
        self,
        compiled: dict[str, Any],
        output_dir: Path,
        *,
        local_inputs: dict[str, Path | str] | None = None,
    ) -> dict[str, Any]:
        """Run all compiled stages sequentially, uploading inputs, flushing VRAM, and handling Face ROI repaint."""
        output_dir.mkdir(parents=True, exist_ok=True)
        uploaded_map: dict[str, str] = {}
        for _, local_p in (local_inputs or {}).items():
            if local_p and Path(local_p).exists():
                uploaded_map[str(local_p)] = self.upload_image(local_p)

        stage_outputs: list[Path] = []
        face_roi_used: list[int] | None = None
        for idx, stage in enumerate(compiled["stages"]):
            if idx > 0:
                self.free_vram(unload_models=True, free_memory=True)

            graph = json.loads(json.dumps(stage["graph"]))
            roi_box: tuple[int, int, int, int] | None = None
            base_for_roi: Path | None = None
            stage_input_file: Path | None = stage_outputs[-1] if stage_outputs else None

            if stage.get("face_roi_only") and stage_input_file and stage_input_file.exists():
                roi_box = detect_face_roi(stage_input_file)
                if roi_box is not None:
                    base_for_roi = stage_input_file
                    face_roi_used = list(roi_box)
                    crop_path = output_dir / f"stage_{idx}_face_crop.png"
                    with Image.open(stage_input_file) as base_im:
                        crop = base_im.crop(roi_box).resize((768, 768), Image.Resampling.LANCZOS)
                        crop.save(crop_path)
                    stage_input_file = crop_path

            for node in graph.values():
                if node.get("class_type") == "LoadImage":
                    val = str(node["inputs"].get("image", ""))
                    if val == "__STAGE_0_OUTPUT__" and stage_input_file:
                        node["inputs"]["image"] = self.upload_image(stage_input_file)
                    elif val in uploaded_map:
                        node["inputs"]["image"] = uploaded_map[val]
                    elif Path(val).exists():
                        node["inputs"]["image"] = self.upload_image(val)

            imgs = self.submit_graph(graph)
            out_file = output_dir / f"stage_{idx}_{stage['name']}.png"
            self.download_output(imgs[0], out_file)

            if roi_box is not None and base_for_roi is not None:
                comp_path = output_dir / f"stage_{idx}_face_composited.png"
                with Image.open(base_for_roi) as base_im, Image.open(out_file) as ref_im:
                    composited = composite_face_roi(base_im, ref_im, roi_box)
                    composited.save(comp_path)
                out_file = comp_path

            stage_outputs.append(out_file)

        return {
            "final_image": stage_outputs[-1],
            "stage_outputs": [str(p) for p in stage_outputs],
            "face_roi": face_roi_used,
        }


def write_extra_model_paths(runtime_dir: Path, model_store: ModelStore) -> Path:
    """Write ComfyUI extra_model_paths.yaml pointing directly at ~/Models/shared (zero weight duplication)."""
    runtime_dir.mkdir(parents=True, exist_ok=True)
    lines = ["silent_cartographer_shared:"]
    lines.append(f"  base_path: {model_store.primary_dir}")
    for sub in ("checkpoints", "diffusion_models", "loras", "text_encoders", "vae", "upscale_models", "model_patches", "controlnet"):
        lines.append(f"  {sub}: {sub}")
    for idx, extra in enumerate(model_store.extra_dirs):
        if extra.exists():
            lines.append(f"silent_cartographer_extra_{idx}:")
            lines.append(f"  base_path: {extra}")
            for sub in ("checkpoints", "diffusion_models", "loras", "text_encoders", "vae", "upscale_models", "model_patches"):
                lines.append(f"  {sub}: {sub}")
    out = runtime_dir / "extra_model_paths.yaml"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def prepare_runtime(
    runtime_dir: Path | str,
    model_store: ModelStore,
    *,
    python_exe: str | None = None,
    install_requirements: bool = True,
    pip_mirror: str = "https://pypi.tuna.tsinghua.edu.cn/simple",
) -> dict[str, Any]:
    """Clone Comfy-Org/ComfyUI and the 3 audited custom node packs, reusing system PyTorch CUDA."""
    rt = Path(runtime_dir).expanduser().resolve()
    rt.mkdir(parents=True, exist_ok=True)
    comfy_dir = rt / "ComfyUI"
    if not comfy_dir.exists():
        subprocess.run(
            ["git", "clone", "--depth", "1", "https://github.com/Comfy-Org/ComfyUI.git", str(comfy_dir)],
            check=True,
        )

    cn_dir = comfy_dir / "custom_nodes"
    cn_dir.mkdir(parents=True, exist_ok=True)
    installed_nodes = []
    for node in model_store.lock.get("custom_nodes", []):
        dst = cn_dir / node["id"]
        if not dst.exists():
            subprocess.run(["git", "clone", "--depth", "1", node["repo"], str(dst)], check=True)
        installed_nodes.append({"id": node["id"], "path": str(dst)})

    extra_yaml = write_extra_model_paths(rt, model_store)
    py = python_exe or sys.executable
    if install_requirements:
        req_file = comfy_dir / "requirements.txt"
        # Filter out torch/torchvision/torchaudio so we NEVER overwrite/redownload existing CUDA torch
        filtered = rt / "comfy_requirements_notorch.txt"
        lines = [
            l for l in req_file.read_text(encoding="utf-8").splitlines()
            if l.strip()
            and not l.strip().startswith("#")
            and l.strip().lower().split("=")[0].split(">")[0].split("<")[0].split("~")[0].split("!")[0].split("[")[0].strip()
            not in {"torch", "torchvision", "torchaudio", "comfyui-workflow-templates"}
        ]
        filtered.write_text("\n".join(lines) + "\n", encoding="utf-8")
        subprocess.run(
            [py, "-m", "pip", "install", "-i", pip_mirror, "-r", str(filtered)],
            check=True,
        )

    return {
        "runtime_dir": str(rt),
        "comfy_dir": str(comfy_dir),
        "extra_model_paths": str(extra_yaml),
        "custom_nodes": installed_nodes,
        "python": py,
    }
