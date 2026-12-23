"""4-layer shared model store, safetensors inspection, deduplicated downloads, and offline bundles."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import urllib.request
from pathlib import Path
from typing import Any, Callable

from . import __version__

DATA_DIR = Path(__file__).resolve().parent / "data"
LOCK_FILE = DATA_DIR / "models.lock.json"
BUNDLE_TYPE = "silent-cartographer-offline-bundle/1"

DEFAULT_PRIMARY_MODEL_DIR = Path.home() / "Models" / "shared"
DEFAULT_CHINA_MIRRORS = [
    "https://modelscope.cn/models",
    "https://hf-mirror.com",
]


def _default_secondary_dirs() -> list[Path]:
    dirs: list[Path] = []
    aw_home = os.environ.get("ASSET_WORKBENCH_HOME")
    if aw_home:
        dirs.append(Path(aw_home).expanduser() / "models")
    dirs.append(Path.home() / ".asset-workbench" / "models")
    dirs.append(Path.home() / "Models" / "jibijibi-comfyui")
    return dirs


SECONDARY_MODEL_DIRS = _default_secondary_dirs()

SAFE_WEIGHT_EXTENSIONS = {".safetensors", ".gguf"}
TRUSTED_LEGACY_FILES = {"RealESRGAN_x4plus.pth", "RealESRNet_x4plus.pth", "toonout.pth"}


def load_lockfile() -> dict[str, Any]:
    return json.loads(LOCK_FILE.read_text(encoding="utf-8"))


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
    """Manages shared model resolution without ever re-downloading weights already on disk."""

    def __init__(
        self,
        primary_dir: Path | str | None = None,
        extra_dirs: list[Path | str] | None = None,
        hf_mirror: str | None = None,
        mirrors: list[str] | None = None,
        allow_hf_fallback: bool | None = None,
    ) -> None:
        self.primary_dir = Path(primary_dir or os.environ.get("SILENT_CARTOGRAPHER_MODELS_DIR") or DEFAULT_PRIMARY_MODEL_DIR).expanduser()
        self.extra_dirs = [Path(d).expanduser() for d in (extra_dirs if extra_dirs is not None else _default_secondary_dirs())]
        self.lock = load_lockfile()
        if mirrors is not None:
            self.mirrors = [m.rstrip("/") for m in mirrors if m.strip()]
        elif hf_mirror:
            self.mirrors = [hf_mirror.rstrip("/")]
        elif os.environ.get("SILENT_CARTOGRAPHER_MIRRORS"):
            self.mirrors = [m.strip().rstrip("/") for m in os.environ["SILENT_CARTOGRAPHER_MIRRORS"].split(",") if m.strip()]
        elif os.environ.get("HF_ENDPOINT"):
            env_ep = os.environ["HF_ENDPOINT"].rstrip("/")
            self.mirrors = [env_ep] + [m for m in DEFAULT_CHINA_MIRRORS if m != env_ep]
        else:
            self.mirrors = list(self.lock.get("china_mirrors") or DEFAULT_CHINA_MIRRORS)
        self.hf_mirror = self.mirrors[0]
        self.allow_hf_fallback = (
            allow_hf_fallback
            if allow_hf_fallback is not None
            else os.environ.get("SILENT_CARTOGRAPHER_ALLOW_HF_FALLBACK", "1").lower() in ("1", "true", "yes")
        )

    def search_dirs(self) -> list[Path]:
        dirs = [self.primary_dir]
        for d in self.extra_dirs:
            if d != self.primary_dir and d not in dirs:
                dirs.append(d)
        return dirs

    def locate_model(self, entry: dict[str, Any]) -> tuple[Path | None, str]:
        """Locate model in primary or secondary shared dirs. Returns (path, source_kind)."""
        subdir = entry["subdir"]
        filename = entry["filename"]
        primary_target = self.primary_dir / subdir / filename
        if primary_target.exists() and primary_target.stat().st_size > 0:
            return primary_target, "primary"
        for idx, base in enumerate(self.extra_dirs):
            cand = base / subdir / filename
            if cand.exists() and cand.stat().st_size > 0:
                return cand, f"reused:{base}"
            # Also check direct basename under custom/ subdir if present
            alt = base / "custom" / subdir / filename
            if alt.exists() and alt.stat().st_size > 0:
                return alt, f"reused:{base}"
        return None, "missing"

    def find_lora(self, filename: str) -> str | None:
        """The name ComfyUI knows a LoRA by, in whichever shared folder or subfolder it lies."""
        for base in self.search_dirs():
            root = base / "loras"
            if (root / filename).is_file():
                return filename
            found = next(iter(sorted(root.rglob(filename))), None) if root.is_dir() else None
            if found:
                return found.relative_to(root).as_posix()
        return None

    def inspect(self) -> dict[str, Any]:
        groups_meta = self.lock["groups"]
        group_status: dict[str, dict[str, Any]] = {}
        for gid, gmeta in groups_meta.items():
            group_status[gid] = {
                **gmeta,
                "id": gid,
                "ready": True,
                "installed_count": 0,
                "total_count": 0,
                "installed_bytes": 0,
                "total_bytes": 0,
                "reused_count": 0,
                "models": [],
            }

        for m in self.lock["models"]:
            loc, source = self.locate_model(m)
            present = loc is not None
            g = group_status[m["group"]]
            g["total_count"] += 1
            g["total_bytes"] += int(m.get("size_bytes", 0))
            if present:
                g["installed_count"] += 1
                g["installed_bytes"] += loc.stat().st_size if loc else 0
                if source.startswith("reused:"):
                    g["reused_count"] += 1
            else:
                g["ready"] = False
            g["models"].append({
                "id": m["id"],
                "filename": m["filename"],
                "subdir": m["subdir"],
                "repo": m["repo"],
                "revision": m["revision"],
                "role": m["role"],
                "family": m["family"],
                "license": m["license"],
                "commercial_ok": m.get("commercial_ok", True),
                "nsfw": m.get("nsfw", False),
                "size_bytes": m.get("size_bytes", 0),
                "present": present,
                "source": source,
                "path": str(loc) if loc else None,
            })

        return {
            "primary_dir": str(self.primary_dir),
            "search_dirs": [str(d) for d in self.search_dirs()],
            "hf_mirror": self.hf_mirror,
            "mirrors": list(self.mirrors),
            "groups": list(group_status.values()),
            "custom_nodes": self.lock.get("custom_nodes", []),
            "not_found_on_hf": self.lock.get("not_found_on_hf", []),
            "hardware": detect_hardware(),
        }

    def candidate_urls_for(self, entry: dict[str, Any]) -> list[str]:
        """Build ordered China-mirror-first URLs (modelscope.cn -> hf-mirror.com) with optional last-resort HF fallback."""
        urls: list[str] = []
        for base in self.mirrors:
            low = base.lower()
            if "modelscope.cn" in low:
                # ModelScope mirrors HuggingFace repos under 'master'
                urls.append(f"{base}/{entry['repo']}/resolve/master/{entry['file']}")
            else:
                urls.append(f"{base}/{entry['repo']}/resolve/{entry['revision']}/{entry['file']}")
                if entry["revision"] != "main":
                    urls.append(f"{base}/{entry['repo']}/resolve/main/{entry['file']}")
        if self.allow_hf_fallback:
            urls.append(f"https://huggingface.co/{entry['repo']}/resolve/{entry['revision']}/{entry['file']}")
            if entry["revision"] != "main":
                urls.append(f"https://huggingface.co/{entry['repo']}/resolve/main/{entry['file']}")
        return list(dict.fromkeys(urls))

    def download_url_for(self, entry: dict[str, Any]) -> str:
        return self.candidate_urls_for(entry)[0]

    def download_group(
        self,
        group_id: str,
        *,
        dry_run: bool = False,
        progress_cb: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        if group_id not in self.lock["groups"]:
            raise KeyError(f"Unknown model group: {group_id}")
        entries = [m for m in self.lock["models"] if m["group"] == group_id]
        results = []
        for m in entries:
            loc, source = self.locate_model(m)
            dest = self.primary_dir / m["subdir"] / m["filename"]
            if loc is not None:
                if source.startswith("reused:") and not dest.exists() and not dry_run:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        os.symlink(loc, dest)
                    except OSError:
                        pass
                results.append({"id": m["id"], "status": "reused" if source != "primary" else "present", "path": str(loc)})
                if progress_cb:
                    progress_cb({"id": m["id"], "status": "skipped_existing", "path": str(loc)})
                continue

            urls = self.candidate_urls_for(m)
            if dry_run:
                results.append({"id": m["id"], "status": "would_download", "url": urls[0], "candidate_urls": urls, "dest": str(dest)})
                continue

            dest.parent.mkdir(parents=True, exist_ok=True)
            part = dest.with_suffix(dest.suffix + ".part")
            downloaded_from = None
            last_err: Exception | None = None
            for url in urls:
                try:
                    existing = part.stat().st_size if part.exists() else 0
                    headers = {"User-Agent": "Mozilla/5.0 silent-cartographer"}
                    if existing > 0:
                        headers["Range"] = f"bytes={existing}-"
                    req = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(req, timeout=120) as resp:
                        mode = "ab" if existing > 0 and resp.status == 206 else "wb"
                        total = int(resp.headers.get("Content-Length") or 0) + (existing if mode == "ab" else 0)
                        written = existing if mode == "ab" else 0
                        with part.open(mode) as out:
                            while True:
                                buf = resp.read(2 * 1024 * 1024)
                                if not buf:
                                    break
                                out.write(buf)
                                written += len(buf)
                                if progress_cb:
                                    progress_cb({"id": m["id"], "status": "downloading", "mirror": url, "downloaded": written, "total": total})
                    downloaded_from = url
                    break
                except Exception as exc:
                    last_err = exc
                    continue

            if not downloaded_from:
                results.append({
                    "id": m["id"],
                    "status": "mirror_unavailable",
                    "error": str(last_err),
                    "tried_urls": urls,
                })
                continue

            part.rename(dest)
            digest = sha256_file(dest)
            results.append({"id": m["id"], "status": "downloaded", "mirror": downloaded_from, "path": str(dest), "sha256": digest})
        return {"group": group_id, "dry_run": dry_run, "mirrors": list(self.mirrors), "results": results}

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

    def create_offline_bundle(self, output_dir: Path | str, groups: list[str] | None = None) -> dict[str, Any]:
        out = Path(output_dir).expanduser().resolve()
        out.mkdir(parents=True, exist_ok=True)
        selected_groups = set(groups or list(self.lock["groups"].keys()))
        manifest_models = []
        checksum_lines = []
        models_out = out / "models"
        for m in self.lock["models"]:
            if m["group"] not in selected_groups:
                continue
            loc, _ = self.locate_model(m)
            if loc is None:
                continue
            rel = Path("models") / m["subdir"] / m["filename"]
            dst = out / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists():
                shutil.copy2(loc, dst)
            digest = sha256_file(dst)
            checksum_lines.append(f"{digest}  {rel.as_posix()}")
            manifest_models.append({
                "id": m["id"],
                "group": m["group"],
                "relpath": rel.as_posix(),
                "subdir": m["subdir"],
                "filename": m["filename"],
                "size_bytes": dst.stat().st_size,
                "sha256": digest,
                "license": m["license"],
            })
        manifest = {
            "schema_version": 1,
            "bundle_type": BUNDLE_TYPE,
            "groups": sorted(selected_groups),
            "models": manifest_models,
        }
        manifest_path = out / f"silent-cartographer-offline-v{__version__}.json"
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (out / "SHA256SUMS.txt").write_text("\n".join(checksum_lines) + ("\n" if checksum_lines else ""), encoding="utf-8")
        return {"manifest": str(manifest_path), "model_count": len(manifest_models), "output_dir": str(out)}

    def verify_offline_bundle(self, manifest_path: Path | str) -> dict[str, Any]:
        mp = Path(manifest_path).expanduser().resolve()
        data = json.loads(mp.read_text(encoding="utf-8"))
        if data.get("bundle_type") != BUNDLE_TYPE:
            raise ValueError(
                f"{mp.name} is not a The Silent Cartographer offline bundle (bundle_type {data.get('bundle_type')!r}). "
                "Krea Image Studio bundles (krea-image-offline-*.json) are not accepted; use a silent-cartographer-offline-*.json bundle."
            )
        root = mp.parent
        ok = True
        issues = []
        for item in data.get("models", []):
            fp = root / item["relpath"]
            if not fp.exists():
                ok = False
                issues.append(f"missing: {item['relpath']}")
                continue
            actual = sha256_file(fp)
            if actual != item["sha256"]:
                ok = False
                issues.append(f"sha256_mismatch: {item['relpath']}")
        return {"ok": ok, "bundle_type": data.get("bundle_type"), "model_count": len(data.get("models", [])), "issues": issues}

    def install_offline_bundle(self, manifest_path: Path | str, *, mode: str = "reference") -> dict[str, Any]:
        check = self.verify_offline_bundle(manifest_path)
        if not check["ok"]:
            raise ValueError(f"Offline bundle verification failed: {check['issues']}")
        mp = Path(manifest_path).expanduser().resolve()
        data = json.loads(mp.read_text(encoding="utf-8"))
        root = mp.parent
        installed = []
        for item in data.get("models", []):
            src = root / item["relpath"]
            dst = self.primary_dir / item["subdir"] / item["filename"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                installed.append({"id": item["id"], "status": "already_present", "path": str(dst)})
                continue
            if mode == "copy":
                shutil.copy2(src, dst)
            else:
                os.symlink(src, dst)
            installed.append({"id": item["id"], "status": f"installed_{mode}", "path": str(dst)})
        return {"primary_dir": str(self.primary_dir), "mode": mode, "installed": installed}
