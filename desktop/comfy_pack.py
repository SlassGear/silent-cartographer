"""Builds the small runtime pack of The Silent Cartographer.

    python3 desktop/comfy_pack.py --output <folder>      # Linux and Windows, both on this computer

Python and PyTorch come from the pack that other SG tools use too. This one adds the ComfyUI
version our graphs need, the custom nodes, and the few libraries that ComfyUI wants newer.
Each part keeps its own license; the app only talks to them over HTTP, as a separate process.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

VERSION = "1"
COMFY = ("https://github.com/Comfy-Org/ComfyUI.git", "3c786618c44d24ee483cc5a5ca9f943e10a8ee3a")
NODES = {
    "comfyui-krea2edit": ("https://github.com/lbouaraba/comfyui-krea2edit.git", "13ef60f20828949becada815d3cbc371eb5ccaab"),
    "comfyui-krea2-conditioning": ("https://github.com/huwhitememes/comfyui-krea2-conditioning.git", "729cda4fade982988a375b01928f515458407a5c"),
    "ComfyUI_UltimateSDUpscale": ("https://github.com/ssitu/ComfyUI_UltimateSDUpscale.git", "a5547db9e1d07d3318bb21e9e9c474f4c1e9c8df"),
}
# What ComfyUI's requirements.txt asks for beyond the shared pack, with the hashes for Linux and Windows.
WHEELS = {
    "comfy-kitchen==0.2.44": ("13ea0b225527ff71e8c277c8552f6f14f0036363ed8f5854e3d19c03359e5115", "1179bb0f5710ff9c98841a3c7066245ca68726cd3cd45738a60e0f454478c75c"),
    "comfy-aimdo==0.6.2": ("57a56b334c269f9caada16317d464654b961f8f0b3d5e3216c30041f824d8829", "912ad7a9a3548ac1dbd7717563d1b752afefa60a22f2680b82a21f5a7de66e60"),
}
PLATFORMS = {"linux-x64": "x86_64-manylinux_2_28", "windows-x64": "x86_64-pc-windows-msvc"}
UNUSED = (".ci", "tests", "tests-unit", "test", "workflows", "example_workflows", "assets", "node.zip")


def run(*args: object) -> None:
    subprocess.run([str(a) for a in args], check=True)


def checkout(target: Path, repo: str, commit: str) -> None:
    target.mkdir(parents=True)
    run("git", "-C", target, "init", "-q")
    run("git", "-C", target, "fetch", "-q", "--depth=1", repo, commit)
    run("git", "-C", target, "-c", "advice.detachedHead=false", "checkout", "-q", "FETCH_HEAD")
    run("git", "-C", target, "submodule", "update", "-q", "--init", "--depth=1")
    for path in [target / name for name in UNUSED] + sorted(target.rglob(".git*")):
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)


def pack(source: Path, out: Path) -> None:
    """The same content gives the same bytes, so a rebuild can be compared with what was published."""
    def plain(info: tarfile.TarInfo) -> tarfile.TarInfo:
        info.uid = info.gid = info.mtime = 0
        info.uname = info.gname = ""
        info.mode = 0o755 if info.isdir() or info.mode & 0o100 else 0o644
        return info

    with out.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as zipped, \
            tarfile.open(fileobj=zipped, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(source.rglob("*")):
            tar.add(path, path.relative_to(source).as_posix(), recursive=False, filter=plain)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--uv", default="uv")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory(prefix="comfy-pack-", dir=args.output) as tmp:
        common, wanted = Path(tmp) / "common", Path(tmp) / "wheels.txt"
        checkout(common / "comfy", *COMFY)
        for name, (repo, commit) in NODES.items():
            checkout(common / "nodes" / name, repo, commit)
        for platform, tag in PLATFORMS.items():
            stage = Path(tmp) / platform
            shutil.copytree(common, stage)
            wanted.write_text("".join(f"{name} {' '.join(f'--hash=sha256:{h}' for h in hashes)}\n" for name, hashes in WHEELS.items()))
            run(args.uv, "pip", "install", "-q", "--target", stage / "site", "--python-version", "3.12", "--python-platform", tag,
                "--only-binary", ":all:", "--no-deps", "--require-hashes", "-r", wanted)
            (stage / "site" / ".lock").unlink(missing_ok=True)
            (stage / "pack.json").write_text(json.dumps({"version": VERSION, "platform": platform, "comfy": COMFY[1],
                                                         "nodes": {n: c for n, (_, c) in NODES.items()}, "wheels": list(WHEELS)}, indent=2) + "\n")
            out = args.output / f"silent-cartographer-comfy-{VERSION}-{platform}.tar.gz"
            pack(stage, out)
            size = sum(p.stat().st_size for p in stage.rglob("*") if p.is_file())
            rows.append({"platform": platform, "unpacked_size": size,
                         "files": [{"name": out.name, "size": out.stat().st_size, "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}]})
    # For src/silent_cartographer/data/components.json.
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
