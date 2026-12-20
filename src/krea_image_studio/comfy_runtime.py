"""Managed ComfyUI client, Studio/Native mode bridge, and multi-stage VRAM-flushing executor."""

from __future__ import annotations

import json
import mimetypes
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from .models import ModelStore


class ComfyUIError(RuntimeError):
    pass


class ComfyUIClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8188", studio_key: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.studio_key = studio_key

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        h = {"User-Agent": "krea-image-studio/0.1.0"}
        if self.studio_key:
            h["X-Krea-Studio-Key"] = self.studio_key
        if extra:
            h.update(extra)
        return h

    def is_alive(self, timeout: float = 2.0) -> bool:
        try:
            req = urllib.request.Request(f"{self.base_url}/system_stats", headers=self._headers())
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status == 200
        except Exception:
            return False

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
        client_id = f"krea-studio-{uuid.uuid4().hex[:8]}"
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
            raise ComfyUIError(f"ComfyUI rejected graph ({exc.code}): {detail[:400]}") from exc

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
        """Run all compiled stages sequentially, uploading inputs and flushing VRAM between models."""
        output_dir.mkdir(parents=True, exist_ok=True)
        uploaded_map: dict[str, str] = {}
        for key, local_p in (local_inputs or {}).items():
            if local_p and Path(local_p).exists():
                uploaded_map[str(local_p)] = self.upload_image(local_p)

        stage_outputs: list[Path] = []
        for idx, stage in enumerate(compiled["stages"]):
            if idx > 0:
                self.free_vram(unload_models=True, free_memory=True)
            graph = json.loads(json.dumps(stage["graph"]))
            # Rewrite local paths & __STAGE_0_OUTPUT__ placeholders to ComfyUI uploaded filenames
            for node in graph.values():
                if node.get("class_type") == "LoadImage":
                    val = str(node["inputs"].get("image", ""))
                    if val == "__STAGE_0_OUTPUT__" and stage_outputs:
                        node["inputs"]["image"] = self.upload_image(stage_outputs[-1])
                    elif val in uploaded_map:
                        node["inputs"]["image"] = uploaded_map[val]
                    elif Path(val).exists():
                        node["inputs"]["image"] = self.upload_image(val)

            imgs = self.submit_graph(graph)
            out_file = output_dir / f"stage_{idx}_{stage['name']}.png"
            self.download_output(imgs[0], out_file)
            stage_outputs.append(out_file)

        return {
            "final_image": stage_outputs[-1],
            "stage_outputs": [str(p) for p in stage_outputs],
        }


def write_extra_model_paths(runtime_dir: Path, model_store: ModelStore) -> Path:
    """Write ComfyUI extra_model_paths.yaml pointing directly at ~/Models/shared (zero weight duplication)."""
    runtime_dir.mkdir(parents=True, exist_ok=True)
    lines = ["krea_image_studio_shared:"]
    lines.append(f"  base_path: {model_store.primary_dir}")
    for sub in ("checkpoints", "diffusion_models", "loras", "text_encoders", "vae", "upscale_models", "model_patches", "controlnet"):
        lines.append(f"  {sub}: {sub}")
    for idx, extra in enumerate(model_store.extra_dirs):
        if extra.exists():
            lines.append(f"krea_image_studio_extra_{idx}:")
            lines.append(f"  base_path: {extra}")
            for sub in ("checkpoints", "diffusion_models", "loras", "text_encoders", "vae", "upscale_models", "model_patches"):
                lines.append(f"  {sub}: {sub}")
    out = runtime_dir / "extra_model_paths.yaml"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
