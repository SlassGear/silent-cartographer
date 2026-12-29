"""Models and runtime packs, kept by kakunouko in the folders that all SG tools share, and safetensors inspection."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

from libkakunouko import Kit, KitError

from . import __version__

DATA_DIR = Path(__file__).resolve().parent / "data"
# What this version needs, with the size and SHA-256 of every file. It only changes with the app.
COMPONENTS_FILE = DATA_DIR / "components.json"
# What the app says about them: titles of the groups, roles, licenses for commercial work.
MODELS_FILE = DATA_DIR / "models.json"
RUNTIME = "runtime"
SHARED_PACK = "comfy-runtime-cu130"
OWN_PACK = "silent-cartographer-comfy"
# The folders of ComfyUI that our models lie in.
COMFY_FOLDERS = ("checkpoints", "diffusion_models", "loras", "text_encoders", "vae", "upscale_models", "model_patches", "controlnet")

SAFE_WEIGHT_EXTENSIONS = {".safetensors", ".gguf"}
TRUSTED_LEGACY_FILES = {"RealESRGAN_x4plus.pth", "RealESRNet_x4plus.pth", "toonout.pth"}
USABLE = ("ready", "unverified")


def kit_program() -> Path:
    """The kakunouko program: in resources/studio/bin of an installed app, in desktop/kit of a checkout."""
    given = os.environ.get("SILENT_CARTOGRAPHER_KAKUNOUKO")
    if given:
        return Path(given)
    root, name = Path(__file__).resolve().parents[2], "kakunouko.exe" if os.name == "nt" else "kakunouko"
    for path in (root / "bin" / name, root / "desktop" / "kit" / name):
        if path.is_file():
            return path
    raise KitError("kit.gone", "The kakunouko program is missing. In a checkout, run: python3 desktop/package.py kit")


def _chosen_before(folder: Path) -> bool:
    """Whether the user had named this folder as the one for new models."""
    named = os.environ.get("SILENT_CARTOGRAPHER_MODELS_DIR")
    return bool(named) and Path(named).expanduser().absolute() == folder


def _folders_of_older_versions() -> list[Path]:
    named, workbench = os.environ.get("SILENT_CARTOGRAPHER_MODELS_DIR"), os.environ.get("ASSET_WORKBENCH_HOME")
    folders = [Path(workbench) / "models"] if workbench else []
    folders += [Path.home() / ".asset-workbench" / "models", Path.home() / "Models" / "jibijibi-comfyui"]
    folders = [f for folder in folders for f in (folder, folder / "custom") if f.is_dir()]
    if named:
        folders.append(Path(named))
        folders[-1].expanduser().mkdir(parents=True, exist_ok=True)
    return [f.expanduser().absolute() for f in folders]


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def inspect_safetensors_header(path: Path) -> dict[str, Any]:
    """Safely read ONLY the JSON metadata header of a .safetensors file (never unpickles)."""
    if path.suffix.lower() != ".safetensors":
        raise ValueError(f"Refusing non-safetensors inspection on {path.name}; pickle files are disallowed")
    with path.open("rb") as f:
        raw_len = f.read(8)
        if len(raw_len) < 8:
            raise ValueError(f"Corrupt safetensors file (too short): {path}")
        header_len = struct.unpack("<Q", raw_len)[0]
        if header_len > 64 * 1024 * 1024:
            raise ValueError(f"Suspicious safetensors header length ({header_len} bytes) in {path.name}")
        header_bytes = f.read(header_len)
    header = json.loads(header_bytes.decode("utf-8"))
    metadata = header.get("__metadata__", {}) if isinstance(header, dict) else {}
    keys = [k for k in header.keys() if k != "__metadata__"]
    family = _detect_family_from_keys(keys, metadata, path.name)
    is_lora = any("lora" in k.lower() for k in keys[:64]) or "lora" in path.name.lower()
    return {
        "filename": path.name,
        "size_bytes": path.stat().st_size,
        "tensor_count": len(keys),
        "family": family,
        "kind": "lora" if is_lora else "checkpoint",
        "metadata": {k: str(v)[:200] for k, v in list(metadata.items())[:16]},
        "trigger_words": _extract_triggers(metadata),
    }


def _detect_family_from_keys(keys: list[str], metadata: dict[str, Any], filename: str) -> str:
    joined = " ".join(keys[:120]).lower()
    meta_str = json.dumps(metadata, ensure_ascii=False).lower()
    fn = filename.lower()
    if "krea" in fn or "krea2" in meta_str or "krea-2" in meta_str:
        return "krea2"
    if "moss" in fn or "moss_image" in meta_str or "moss-image" in meta_str:
        return "moss"
    if "z_image" in fn or "z-image" in fn or "zimage" in fn or "lumina2" in meta_str:
        return "zimage"
    if "single_transformer_blocks" in joined or "img_in" in joined:
        return "krea2"
    if "context_embedder" in joined and "layers." in joined:
        return "moss"
    return "unknown"


def _extract_triggers(metadata: dict[str, Any]) -> list[str]:
    triggers: list[str] = []
    for k in ("ss_tag_frequency", "trigger_word", "trigger_words", "instance_prompt", "modelspec.trigger_phrase"):
        val = metadata.get(k)
        if not val:
            continue
        if isinstance(val, str) and not val.strip().startswith("{"):
            triggers.extend([t.strip() for t in val.split(",") if t.strip()])
    return list(dict.fromkeys(triggers))[:8]


def detect_hardware() -> dict[str, Any]:
    gpu_name = "None"
    vram_mib = 0
    driver = ""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        if out:
            parts = [p.strip() for p in out.splitlines()[0].split(",")]
            gpu_name = parts[0]
            vram_mib = int(float(parts[1])) if len(parts) > 1 else 0
            driver = parts[2] if len(parts) > 2 else ""
    except Exception:
        pass

    ram_gib = 0.0
    try:
        with open("/proc/meminfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    ram_gib = round(kb / (1024 * 1024), 1)
                    break
    except Exception:
        pass

    return {
        "os": platform.system().lower(),
        "arch": platform.machine(),
        "gpu_name": gpu_name,
        "vram_mib": vram_mib,
        "driver_version": driver,
        "ram_gib": ram_gib,
        "recommended_profile": "rtx4070s-12gb" if 10000 <= vram_mib <= 16500 else ("high-vram" if vram_mib > 16500 else "low-vram"),
    }


class ModelStore:
    """Every model and pack of this app. One per process, because moving a folder waits until nobody else uses it."""

    def __init__(self, models_dir: Path | str | None = None, data_dir: Path | str | None = None) -> None:
        self._first = Path(models_dir).expanduser().absolute() if models_dir else None
        self._brought: Path | None = None
        if data_dir:
            self.keep_notes_in(Path(data_dir))
        self.info = json.loads(MODELS_FILE.read_text(encoding="utf-8"))
        lock = json.loads(COMPONENTS_FILE.read_text(encoding="utf-8"))
        self.components = {c["id"]: c for c in lock["components"]}
        self.features = {f["id"]: f["components"] for f in lock["features"]}
        self._kit: Kit | None = None
        self._opening = threading.Lock()

    def keep_notes_in(self, data_dir: Path) -> None:
        self._brought = data_dir / "model-folders.json"

    @property
    def kit(self) -> Kit:
        """Started on first use, so that commands without models do without it."""
        with self._opening:
            if self._kit is None:
                program = kit_program()
                try:
                    kit = Kit(program, COMPONENTS_FILE, __version__, os.environ.get("SILENT_CARTOGRAPHER_APP", ""))
                except OSError as exc:
                    raise KitError("kit.gone", f"Could not start {program}: {exc}") from exc
                try:
                    self._bring_folders(kit)
                except BaseException:
                    kit.close()
                    raise
                self._kit = kit
            return self._kit

    def close(self) -> None:
        with self._opening:
            if self._kit:
                self._kit.close()
                self._kit = None

    def _bring_folders(self, kit: Kit) -> None:
        """Take over the folders this app was given before kakunouko, each of them once."""
        if self._first and Path(kit.locations()["models"][0]["path"]) != self._first:
            kit.set_location("models", self._first)
        if not self._brought:
            return
        try:
            done = json.loads(self._brought.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            done = []
        news = [f for f in _folders_of_older_versions() if str(f) not in done]
        for folder in news:
            current = [Path(row["path"]) for row in kit.locations()["models"]]
            if folder not in current:
                kit.set_location("models", folder)
                if not _chosen_before(folder):
                    kit.set_location("models", current[0])  # Still only read from the other one.
        if news:
            self._brought.write_text(json.dumps(done + [str(f) for f in news], ensure_ascii=False) + "\n", encoding="utf-8")

    def folders(self) -> list[Path]:
        """The model folders on connected disks. The first receives new files."""
        return [Path(row["path"]) for row in self.kit.locations()["models"] if row["connected"]]

    @property
    def primary_dir(self) -> Path:
        first = self.kit.locations()["models"][0]
        if not first["connected"]:
            raise KitError("location.offline", f"{first['path']} is not connected", {"path": first["path"]})
        return Path(first["path"])

    def find_lora(self, filename: str) -> str | None:
        """The name ComfyUI knows a LoRA by, in whichever shared folder or subfolder it lies."""
        for base in self.folders():
            root = base / "loras"
            if (root / filename).is_file():
                return filename
            found = next(iter(sorted(root.rglob(filename))), None) if root.is_dir() else None
            if found:
                return found.relative_to(root).as_posix()
        return None

    def comfy_folders(self) -> dict[str, list[str]]:
        """Where ComfyUI has to look, by its own folder names. A single file chosen elsewhere brings its folder along."""
        out = {name: [str(base / name) for base in self.folders()] for name in COMFY_FOLDERS}
        for feature in self.info["groups"]:
            for row in self.kit.status(feature):
                name = self.components[row["id"]]["path"].split("/")[0]
                if row["state"] in USABLE and name in out:
                    folder = str(Path(row["path"]).parent)
                    if folder not in out[name]:
                        out[name].append(folder)
        return out

    def runtime_ready(self) -> bool:
        return self.kit.ready(RUNTIME)

    def missing_for(self, graph: dict[str, Any]) -> list[str]:
        """Groups that have to be installed before ComfyUI can run this graph."""
        named = {str(v) for node in graph.values() for v in (node.get("inputs") or {}).values() if isinstance(v, str)}
        groups = []
        for group in self.info["groups"]:
            if any(row["state"] not in USABLE and self.components[row["id"]]["files"][0]["name"] in named for row in self.kit.status(group)):
                groups.append(group)
        return groups

    def inspect(self) -> dict[str, Any]:
        groups = []
        for group, info in self.info["groups"].items():
            models = []
            for row in self.kit.status(group):
                component = self.components[row["id"]]
                folder, _, filename = component["path"].rpartition("/")
                models.append({
                    "id": row["id"], "filename": filename, "subdir": folder, "license": component["license"],
                    **self.info["models"][row["id"]],
                    "size_bytes": row["size"], "state": row["state"], "present": row["state"] in USABLE, "path": row.get("path"),
                })
            groups.append({
                **info, "id": group, "ready": all(m["present"] for m in models),
                "installed_count": sum(m["present"] for m in models), "total_count": len(models),
                "total_bytes": sum(m["size_bytes"] for m in models), "models": models,
            })
        folders = self.kit.locations()["models"]
        return {
            "primary_dir": folders[0]["path"],
            "search_dirs": [row["path"] for row in folders],
            "groups": groups,
            "runtime": self.kit.status(RUNTIME),
            "not_found_on_hf": self.info["not_found_on_hf"],
            "hardware": detect_hardware(),
        }

    def install(self, feature: str, progress: Callable[[dict[str, Any]], None] | None = None) -> dict[str, Any]:
        """Download what is missing in a model group or in the runtime, and check what was never checked."""
        if feature not in self.features:
            raise KeyError(f"Unknown group: {feature}. Valid: {', '.join(self.features)}")
        self.kit.install(feature, progress)
        return {"group": feature, "components": self.kit.status(feature)}

    def register_local_weight(
        self,
        source_path: Path | str,
        *,
        subdir: str = "loras",
        mode: str = "reference",
        allow_legacy_pth: bool = False,
    ) -> dict[str, Any]:
        """Safely register a user-supplied local .safetensors weight into ~/Models/shared."""
        src = Path(source_path).expanduser().resolve()
        if not src.exists() or not src.is_file():
            raise FileNotFoundError(f"Weight file not found: {src}")
        ext = src.suffix.lower()
        if ext not in SAFE_WEIGHT_EXTENSIONS:
            if not (allow_legacy_pth and src.name in TRUSTED_LEGACY_FILES):
                raise ValueError(
                    f"Blocked unsafe weight extension '{ext}' ({src.name}). Only .safetensors/.gguf are allowed to prevent pickle code execution."
                )
        info = inspect_safetensors_header(src) if ext == ".safetensors" else {"filename": src.name, "family": "shared", "kind": subdir, "trigger_words": []}
        digest = sha256_file(src)
        dest = self.primary_dir / subdir / src.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            if mode == "copy":
                shutil.copy2(src, dest)
            else:
                os.symlink(src, dest)
        return {
            **info,
            "sha256": digest,
            "subdir": subdir,
            "path": str(dest),
            "source_path": str(src),
            "mode": mode,
        }
