"""ComfyUI: the client with its multi-stage, VRAM-flushing executor, and the server we start from the installed runtime."""

from __future__ import annotations

import json
import mimetypes
import os
import shlex
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PIL import Image

from .models import OWN_PACK, SHARED_PACK, ModelStore
from .postprocess import composite_face_roi, detect_face_roi


class ComfyUIError(RuntimeError):
    pass


class ComfyUIClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8188", studio_key: str | None = None, ended: Callable[[], str] = lambda: "") -> None:
        self.base_url = base_url.rstrip("/")
        self.studio_key = studio_key
        # Says why a server of our own is gone; waiting for it would be in vain.
        self.ended = ended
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
            try:
                with urllib.request.urlopen(hist_req, timeout=15) as resp:
                    hist = json.loads(resp.read().decode("utf-8"))
            except OSError:
                if reason := self.ended():
                    raise ComfyUIError(f"ComfyUI ended while drawing. {reason}") from None
                raise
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


def write_model_paths(path: Path, models: ModelStore, nodes: Path | None = None) -> Path:
    """The folders of every model for ComfyUI's --extra-model-paths-config. JSON is valid YAML."""
    rows = {name: "\n".join(folders) for name, folders in models.comfy_folders().items()}
    if nodes:
        rows["custom_nodes"] = str(nodes)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"silent_cartographer": rows}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


# Loaded by our ComfyUI as a custom node: it ends when the app is gone, however that happened.
EXIT_WITH_APP = """import os
import sys
import threading

NODE_CLASS_MAPPINGS = {}


def wait():
    sys.stdin.buffer.read()
    os._exit(0)


threading.Thread(target=wait, daemon=True).start()
"""


class ManagedComfyUI:
    """ComfyUI from the installed runtime, on a free port of this computer. Started when a picture needs it."""

    def __init__(self, work: Path, models: ModelStore) -> None:
        self.work, self.models = Path(work), models
        self.log = self.work / "comfyui.log"
        self.extra_args = shlex.split(os.environ.get("SILENT_CARTOGRAPHER_COMFY_ARGS", ""))
        self._process: subprocess.Popen[bytes] | None = None
        self._paths = ""
        self.url = ""

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self, timeout_s: float = 240.0) -> str:
        """Returns the address. Starts again when a model folder was added since."""
        own = self.models.kit.path(OWN_PACK)
        config = write_model_paths(self.work / "model-paths.yaml", self.models, own / "nodes")
        paths = config.read_text(encoding="utf-8")
        if self.running and paths == self._paths:
            return self.url
        self.stop()
        shared = self.models.kit.path(SHARED_PACK)
        python = shared / "python" / ("python.exe" if os.name == "nt" else "bin/python3")
        base = self.work / "comfyui"
        node = base / "custom_nodes" / "exit_with_app"
        node.mkdir(parents=True, exist_ok=True)
        (node / "__init__.py").write_text(EXIT_WITH_APP, encoding="utf-8")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONSTARTUP", "VIRTUAL_ENV", "CONDA_PREFIX")}
        # The packs are shared and read-only: nothing may be written next to their sources.
        env |= {"PYTHONPATH": str(own / "site"), "PYTHONNOUSERSITE": "1", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1"}
        with self.log.open("wb") as log:
            self._process = subprocess.Popen(
                [str(python), str(own / "comfy" / "main.py"), "--listen", "127.0.0.1", "--port", str(port),
                 "--base-directory", str(base), "--extra-model-paths-config", str(config),
                 "--disable-auto-launch", "--disable-api-nodes", "--preview-method", "none", *self.extra_args],
                cwd=self.work, env=env, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        self.url, self._paths = f"http://127.0.0.1:{port}", paths
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline and self.running:
            if ComfyUIClient(self.url).is_alive():
                return self.url
            time.sleep(0.3)
        ended = not self.running
        self.stop()
        raise ComfyUIError(f"ComfyUI {'ended while starting' if ended else 'did not start in time'}. {self.last_lines()}")

    def last_lines(self) -> str:
        """The end of the log, for an error message."""
        try:
            lines = self.log.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        except OSError:
            lines = []
        return f"Log: {self.log}\n" + "\n".join(lines[-6:])

    def stop(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        process.stdin.close()
