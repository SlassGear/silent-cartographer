"""ComfyUI: the client with its multi-stage, VRAM-flushing executor, and the server we start from the installed runtime."""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import shlex
import socket
import ssl
import struct
import subprocess
import threading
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


class JobCancelledError(ComfyUIError):
    """Raised when a running ComfyUI generation is interrupted via cancel_event."""


class _ComfyWSListener:
    """Zero-dependency RFC 6455 WebSocket listener for ComfyUI /ws?clientId=... step progress.

    Silently degrades to HTTP polling if the server refuses WS upgrade or drops the connection.
    """

    _MAX_WS_PAYLOAD = 16 * 1024 * 1024

    def __init__(
        self,
        base_url: str,
        client_id: str,
        headers: dict[str, str],
        on_step: Callable[[int, int, str | None], None],
    ) -> None:
        self.base_url = base_url
        self.client_id = client_id
        self.headers = headers
        self.on_step = on_step
        self.connected = False
        self.received_step = False
        self._stop = threading.Event()
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._leftover = bytearray()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="comfy-ws-progress", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def _recv_exact(self, sock: socket.socket, n: int) -> bytes:
        buf = bytearray()
        if self._leftover:
            take = min(n, len(self._leftover))
            buf.extend(self._leftover[:take])
            del self._leftover[:take]
        while len(buf) < n and not self._stop.is_set():
            try:
                chunk = sock.recv(n - len(buf))
            except socket.timeout:
                continue
            if not chunk:
                return b""
            buf.extend(chunk)
        return bytes(buf)

    def _run(self) -> None:
        parsed = urllib.parse.urlparse(self.base_url)
        host = parsed.hostname or "127.0.0.1"
        use_tls = parsed.scheme == "https"
        port = parsed.port or (443 if use_tls else 80)
        path = f"{parsed.path.rstrip('/')}/ws?clientId={urllib.parse.quote(self.client_id)}"
        raw_sock: socket.socket | None = None
        try:
            raw_sock = socket.create_connection((host, port), timeout=3.0)
            if self._stop.is_set():
                return
            if use_tls:
                ctx = ssl.create_default_context()
                try:
                    raw_sock = ctx.wrap_socket(raw_sock, server_hostname=host)
                except Exception:
                    try:
                        raw_sock.close()
                    except OSError:
                        pass
                    raw_sock = None
                    raise
            if self._stop.is_set():
                return
            raw_sock.settimeout(0.6)
            self._sock = raw_sock
            ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
            req_lines = [
                f"GET {path} HTTP/1.1",
                f"Host: {host}:{port}",
                "Upgrade: websocket",
                "Connection: Upgrade",
                f"Sec-WebSocket-Key: {ws_key}",
                "Sec-WebSocket-Version: 13",
            ]
            for hk, hv in self.headers.items():
                if hk.lower() not in ("host", "upgrade", "connection"):
                    req_lines.append(f"{hk}: {hv}")
            req_lines.append("\r\n")
            raw_sock.sendall("\r\n".join(req_lines).encode("utf-8"))

            resp_buf = bytearray()
            while b"\r\n\r\n" not in resp_buf and len(resp_buf) < 8192 and not self._stop.is_set():
                try:
                    chunk = raw_sock.recv(1024)
                except socket.timeout:
                    continue
                if not chunk:
                    return
                resp_buf.extend(chunk)
            if b"\r\n\r\n" not in resp_buf:
                return
            header_part, trailing = bytes(resp_buf).split(b"\r\n\r\n", 1)
            if b" 101 " not in header_part.split(b"\r\n", 1)[0]:
                return
            self._leftover = bytearray(trailing)
            self.connected = True

            while not self._stop.is_set():
                hdr = self._recv_exact(raw_sock, 2)
                if len(hdr) < 2:
                    break
                b1, b2 = hdr[0], hdr[1]
                opcode = b1 & 0x0F
                masked = bool(b2 & 0x80)
                length = b2 & 0x7F
                if length == 126:
                    ext = self._recv_exact(raw_sock, 2)
                    if len(ext) < 2:
                        break
                    length = struct.unpack("!H", ext)[0]
                elif length == 127:
                    ext = self._recv_exact(raw_sock, 8)
                    if len(ext) < 8:
                        break
                    length = struct.unpack("!Q", ext)[0]
                if length > self._MAX_WS_PAYLOAD:
                    break
                mask_key = self._recv_exact(raw_sock, 4) if masked else b""
                if masked and len(mask_key) < 4:
                    break
                payload = self._recv_exact(raw_sock, length) if length else b""
                if length and len(payload) < length:
                    break
                if masked and mask_key:
                    payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
                if opcode == 0x8:  # close
                    break
                if opcode == 0x9:  # ping -> pong
                    try:
                        raw_sock.sendall(bytes([0x8A, 0x80, 0, 0, 0, 0]))
                    except OSError:
                        break
                    continue
                if opcode != 0x1:  # text frame only
                    continue
                try:
                    msg = json.loads(payload.decode("utf-8", errors="ignore"))
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                if msg.get("type") == "progress":
                    data = msg.get("data")
                    if not isinstance(data, dict):
                        continue
                    try:
                        val = int(data.get("value", 0))
                        mx = int(data.get("max", 0))
                    except (ValueError, TypeError):
                        continue
                    pid = data.get("prompt_id")
                    if mx > 0:
                        self.received_step = True
                        try:
                            self.on_step(val, mx, str(pid) if pid else None)
                        except Exception:
                            pass
        except OSError:
            return
        finally:
            sock, self._sock = self._sock, None
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            elif raw_sock is not None:
                try:
                    raw_sock.close()
                except OSError:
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

    def interrupt(self, clear_queue: bool = True) -> None:
        """Interrupt the active ComfyUI execution and optionally clear queued prompts."""
        req = urllib.request.Request(
            f"{self.base_url}/interrupt",
            data=b"{}",
            headers=self._headers({"Content-Type": "application/json"}),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10):
                pass
        except Exception:
            pass
        if clear_queue:
            q_req = urllib.request.Request(
                f"{self.base_url}/queue",
                data=json.dumps({"clear": True}).encode("utf-8"),
                headers=self._headers({"Content-Type": "application/json"}),
                method="POST",
            )
            try:
                with urllib.request.urlopen(q_req, timeout=10):
                    pass
            except Exception:
                pass

    def queue_status(self, timeout: float = 5.0) -> dict[str, Any]:
        req = urllib.request.Request(f"{self.base_url}/queue", headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            return {}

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

    def submit_graph(
        self,
        graph: dict[str, Any],
        timeout_s: float = 900.0,
        *,
        progress_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
        stage_index: int = 0,
        stage_total: int = 1,
        stage_label: str = "",
    ) -> list[dict[str, Any]]:
        if cancel_event is not None and cancel_event.is_set():
            raise JobCancelledError("Generation cancelled before ComfyUI submission")

        client_id = f"silent-cartographer-{uuid.uuid4().hex[:8]}"
        started = time.monotonic()
        step_state: dict[str, int] = {"step": 0, "max_steps": 0}
        prompt_id_box: list[str] = [""]

        def _emit(step: int, max_steps: int) -> None:
            if progress_cb is None:
                return
            stage_frac = (step / max_steps) if max_steps > 0 else 0.0
            overall = ((stage_index + min(1.0, max(0.0, stage_frac))) / max(1, stage_total)) * 100.0
            payload = {
                "stage_index": stage_index,
                "stage_total": stage_total,
                "stage_label": stage_label,
                "step": step,
                "max_steps": max_steps,
                "percent": round(min(100.0, max(0.0, overall)), 1),
                "elapsed_s": round(time.monotonic() - started, 2),
            }
            try:
                progress_cb(payload)
            except Exception:
                pass

        ws_listener: _ComfyWSListener | None = None
        if progress_cb is not None:
            def _on_ws_step(val: int, mx: int, pid: str | None) -> None:
                cur_pid = prompt_id_box[0]
                if pid and cur_pid and pid != cur_pid:
                    return
                step_state["step"] = val
                step_state["max_steps"] = mx
                _emit(val, mx)

            ws_listener = _ComfyWSListener(self.base_url, client_id, self._headers(), _on_ws_step)
            ws_listener.start()

        payload = json.dumps({"prompt": graph, "client_id": client_id}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/prompt",
            data=payload,
            headers=self._headers({"Content-Type": "application/json"}),
            method="POST",
        )
        try:
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    queued = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")
                raise ComfyUIError(f"ComfyUI rejected graph ({exc.code}): {detail[:600]}") from exc

            prompt_id = queued["prompt_id"]
            prompt_id_box[0] = prompt_id
            _emit(0, 0)
            deadline = time.monotonic() + timeout_s
            last_poll_emit = 0.0

            while time.monotonic() < deadline:
                if cancel_event is not None and cancel_event.is_set():
                    self.interrupt(clear_queue=True)
                    raise JobCancelledError(f"Generation cancelled for ComfyUI prompt {prompt_id}")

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
                        if cancel_event is not None and cancel_event.is_set():
                            raise JobCancelledError(f"Generation cancelled for ComfyUI prompt {prompt_id}")
                        raise ComfyUIError(f"ComfyUI execution failed: {status}")
                    images = []
                    for node_out in entry.get("outputs", {}).values():
                        for img in node_out.get("images", []):
                            images.append(img)
                    if images:
                        mx = max(1, step_state["max_steps"])
                        _emit(mx, mx)
                        return images
                    raise ComfyUIError(f"ComfyUI completed prompt {prompt_id} without image outputs")

                now = time.monotonic()
                if progress_cb is not None and (ws_listener is None or not ws_listener.received_step) and (now - last_poll_emit >= 1.5):
                    self.queue_status(timeout=3.0)
                    _emit(step_state["step"], step_state["max_steps"])
                    last_poll_emit = now
                time.sleep(0.5 if cancel_event is not None else 0.8)
            raise ComfyUIError(f"Timed out waiting for ComfyUI prompt {prompt_id}")
        finally:
            if ws_listener is not None:
                ws_listener.stop()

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
        progress_cb: Callable[[dict[str, Any]], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        """Run all compiled stages sequentially, uploading inputs, flushing VRAM, and handling Face ROI repaint."""
        output_dir.mkdir(parents=True, exist_ok=True)
        uploaded_map: dict[str, str] = {}
        for _, local_p in (local_inputs or {}).items():
            if local_p and Path(local_p).exists():
                uploaded_map[str(local_p)] = self.upload_image(local_p)

        stages = compiled["stages"]
        stage_total = len(stages)
        stage_outputs: list[Path] = []
        face_roi_used: list[int] | None = None
        for idx, stage in enumerate(stages):
            if cancel_event is not None and cancel_event.is_set():
                self.interrupt(clear_queue=True)
                raise JobCancelledError(f"Generation cancelled before stage {idx} ({stage.get('name', '')})")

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
                if node.get("class_type") in ("LoadImage", "LoadImageMask"):
                    val = str(node["inputs"].get("image", ""))
                    if val == "__STAGE_0_OUTPUT__" and stage_input_file:
                        node["inputs"]["image"] = self.upload_image(stage_input_file)
                    elif val in uploaded_map:
                        node["inputs"]["image"] = uploaded_map[val]
                    elif Path(val).exists():
                        node["inputs"]["image"] = self.upload_image(val)

            imgs = self.submit_graph(
                graph,
                progress_cb=progress_cb,
                cancel_event=cancel_event,
                stage_index=idx,
                stage_total=stage_total,
                stage_label=str(stage.get("name") or f"stage_{idx}"),
            )
            if cancel_event is not None and cancel_event.is_set():
                raise JobCancelledError(f"Generation cancelled after stage {idx} ({stage.get('name', '')})")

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

    def __init__(self, work: Path, models: ModelStore, *, remote_url: str | None = None) -> None:
        self.work, self.models = Path(work), models
        self.log = self.work / "comfyui.log"
        self.extra_args = shlex.split(os.environ.get("SILENT_CARTOGRAPHER_COMFY_ARGS", ""))
        self._process: subprocess.Popen[bytes] | None = None
        self._paths = ""
        env_remote = os.environ.get("SILENT_CARTOGRAPHER_REMOTE_COMFY_URL", "")
        self._remote_url = (remote_url if remote_url is not None else env_remote).strip().rstrip("/")
        self.url = self._remote_url

    @property
    def remote_url(self) -> str:
        return self._remote_url

    @remote_url.setter
    def remote_url(self, value: str | None) -> None:
        cleaned = (value or "").strip().rstrip("/")
        self._remote_url = cleaned
        if cleaned:
            self.url = cleaned
        elif not self._process or self._process.poll() is not None:
            self.url = ""

    @property
    def running(self) -> bool:
        if self._remote_url:
            return ComfyUIClient(self._remote_url).is_alive()
        return self._process is not None and self._process.poll() is None

    def start(self, timeout_s: float = 240.0) -> str:
        """Returns the address. Uses remote_url if configured; starts again when a model folder was added since."""
        if self._remote_url:
            self.url = self._remote_url
            return self.url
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
