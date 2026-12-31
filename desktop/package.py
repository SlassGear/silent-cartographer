"""Build-host packaging for The Silent Cartographer on Linux x64 and Windows x64. The installed app never runs uv or pip.

    python3 desktop/package.py kit            # the kakunouko program -> desktop/kit, also to run from a checkout
    python3 desktop/package.py desktop        # relocatable Python + locked wheels + source -> desktop/resources
    npm --prefix desktop run pack             # electron-builder installers -> desktop/release
    python3 desktop/package.py checksums      # SHA256SUMS-<os>.txt for the installers
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "src"))

from silent_cartographer import __version__

PYTHON_VERSION = "3.12.12"
IS_WIN = sys.platform == "win32"
LOCK = HERE / "locks" / "cpu.txt"
KIT_LOCK = HERE / "kit.lock.json"
CLI = "silent-cartographer"


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*args: object, **kw) -> None:
    subprocess.run([str(a) for a in args], check=True, **kw)


def fetch_kit(folder: Path) -> Path:
    """The program that downloads and keeps models and packs, from its public release, checked by its hash."""
    lock = json.loads(KIT_LOCK.read_text(encoding="utf-8"))
    row, program = lock["windows" if IS_WIN else "linux"], folder / ("kakunouko.exe" if IS_WIN else "kakunouko")
    stamp = folder / "version.txt"
    if program.is_file() and stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == row["sha256"]:
        return program
    with urllib.request.urlopen(lock["url"] + row["file"], timeout=120) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise RuntimeError(f"{row['file']} does not have the hash in {KIT_LOCK.name}")
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        archive, new = Path(tmp) / row["file"], Path(tmp) / "new"
        archive.write_bytes(data)
        shutil.unpack_archive(archive, new)
        for path in new.iterdir():
            path.replace(folder / path.name)  # Also while an app from this checkout runs the old one.
    stamp.write_text(row["sha256"] + "\n", encoding="utf-8")
    return program


def py_exe(root: Path) -> Path:
    return root / ("python.exe" if IS_WIN else "bin/python3")


def site_packages(root: Path) -> Path:
    return root / ("Lib/site-packages" if IS_WIN else "lib/python3.12/site-packages")


def managed_python(uv: str, scratch: Path) -> Path:
    env = dict(os.environ, UV_PYTHON_INSTALL_DIR=str(scratch / "managed-python"))
    run(uv, "python", "install", PYTHON_VERSION, "--no-bin", env=env)
    seeds = [p for p in (scratch / "managed-python").glob(f"cpython-{PYTHON_VERSION}-*") if py_exe(p).is_file()]
    if len(seeds) != 1:
        raise RuntimeError(f"Expected one managed CPython {PYTHON_VERSION} seed, found {len(seeds)}")
    return seeds[0]


def prune_python(root: Path) -> None:
    """Drop what the worker never imports: headers, tests, Tk and pip."""
    lib = root / ("Lib" if IS_WIN else "lib/python3.12")
    targets = [root / "include", root / "share", root / "tcl"]
    targets += [lib / name for name in ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3")]
    targets += [site_packages(root) / "pip", *site_packages(root).glob("pip-*.dist-info")]
    if not IS_WIN:
        for pattern in ("tcl*", "tk*", "libtcl*", "libtk*"):
            targets += (root / "lib").glob(pattern)
    targets += (root / ("Scripts" if IS_WIN else "bin")).glob("pip*")
    targets += (root / ("Scripts" if IS_WIN else "bin")).glob("idle*")
    for target in targets:
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        elif target.exists() or target.is_symlink():
            target.unlink()
    for cache in list(root.rglob("__pycache__")):
        shutil.rmtree(cache, ignore_errors=True)


def make_desktop(args: argparse.Namespace) -> None:
    stage = Path(args.output)
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    python = stage / "python"
    with tempfile.TemporaryDirectory(prefix="silent-cartographer-stage-") as tmp:
        shutil.copytree(managed_python(args.uv, Path(tmp)), python, symlinks=not IS_WIN)
    run(args.uv, "pip", "install", "--target", site_packages(python), "--python", py_exe(python),
        "--require-hashes", "--only-binary", ":all:", "-r", LOCK)
    prune_python(python)
    prefix = subprocess.check_output([str(py_exe(python)), "-I", "-B", "-c", "import sys; print(sys.prefix)"], text=True).strip()
    if Path(prefix).resolve() != python.resolve():
        raise RuntimeError(f"Bundled Python is not relocatable: {prefix}")

    # The style catalog and component lock under data/ travel with the source.
    shutil.copytree(REPO / "src" / "silent_cartographer", stage / "source" / "silent_cartographer",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # The LoRA store falls back to this seed (lora_lab reads <source>/../registry) when slassgear.com is unreachable.
    (stage / "registry").mkdir()
    shutil.copyfile(REPO / "registry" / "loras-registry.json", stage / "registry" / "loras-registry.json")
    licenses = stage / "licenses"
    licenses.mkdir()
    for name in ("LICENSE", "LICENSE-VI.md", "THIRD_PARTY.md"):
        shutil.copyfile(REPO / name, licenses / name)
    shutil.copyfile(LOCK, licenses / "python-dependencies.txt")

    # The CLI that ships with the app: resources/studio/bin/silent-cartographer(.cmd).
    bin_dir = stage / "bin"
    bin_dir.mkdir()
    program = fetch_kit(HERE / "kit")
    shutil.copy2(program, bin_dir / program.name)
    for name in ("LICENSE", "THIRD_PARTY.txt"):
        shutil.copyfile(program.parent / name, licenses / f"kakunouko-{name}")
    if IS_WIN:
        launcher = bin_dir / f"{CLI}.cmd"
        launcher.write_text(
            "@echo off\r\nsetlocal\r\nset STUDIO_ROOT=%~dp0..\r\nset PYTHONPATH=%STUDIO_ROOT%\\source\r\n"
            "set PYTHONUTF8=1\r\nset PYTHONNOUSERSITE=1\r\nset PYTHONHOME=\r\n"
            "\"%STUDIO_ROOT%\\python\\python.exe\" -s -B -m silent_cartographer %*\r\n",
            encoding="utf-8",
        )
        probe = ["cmd", "/c", str(launcher), "--help"]
    else:
        launcher = bin_dir / CLI
        launcher.write_text(
            "#!/usr/bin/env bash\nset -euo pipefail\n"
            'STUDIO_ROOT="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"\n'
            'export PYTHONPATH="${STUDIO_ROOT}/source" PYTHONUTF8=1 PYTHONNOUSERSITE=1\n'
            "unset PYTHONHOME PYTHONSTARTUP VIRTUAL_ENV\n"
            'exec "${STUDIO_ROOT}/python/bin/python3" -s -B -m silent_cartographer "$@"\n',
            encoding="utf-8",
        )
        launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        probe = [str(launcher), "--help"]
    usage = subprocess.run(probe, check=True, capture_output=True, text=True).stdout
    if CLI not in usage:
        raise RuntimeError(f"Bundled CLI printed no usage: {usage!r}")
    check = "import numpy, PIL, yaml, cv2, silent_cartographer.worker; print(numpy.__version__, cv2.__version__)"
    out = subprocess.check_output([str(py_exe(python)), "-s", "-B", "-c", check], text=True,
                                  env=dict(os.environ, PYTHONPATH=str(stage / "source"), PYTHONNOUSERSITE="1")).strip()
    print(f"Staged The Silent Cartographer {__version__} resources ({out}) -> {stage}")


def make_checksums(args: argparse.Namespace) -> None:
    folder = Path(args.release_dir).resolve()
    os_tag = args.os or ("windows" if IS_WIN else "linux")
    patterns = (
        ("Silent-Cartographer-*-win-x64.exe",)
        if os_tag == "windows"
        else ("Silent-Cartographer-*-linux-*.AppImage", "Silent-Cartographer-*-linux-x64.tar.gz")
    )
    files = sorted({p for pattern in patterns for p in folder.glob(pattern)})
    if not files:
        raise SystemExit(f"No {os_tag} installers in {folder}")
    out = folder / f"SHA256SUMS-{os_tag}.txt"
    out.write_text("".join(f"{sha256(p)}  {p.name}\n" for p in files), encoding="utf-8")
    print(out.read_text(encoding="utf-8"), end="")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The Silent Cartographer desktop packager")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("kit", help="Fetch the kakunouko program into desktop/kit")
    p_desk = sub.add_parser("desktop", help="Stage relocatable Python, locked wheels and source into desktop/resources")
    p_desk.add_argument("--output", default=str(HERE / "resources"))
    p_desk.add_argument("--uv", default="uv")
    p_sums = sub.add_parser("checksums", help="Write SHA256SUMS-<os>.txt for the built installers")
    p_sums.add_argument("--release-dir", default=str(HERE / "release"))
    p_sums.add_argument("--os", choices=("linux", "windows"))
    args = parser.parse_args(argv)
    if args.cmd == "kit":
        print(fetch_kit(HERE / "kit"))
    elif args.cmd == "desktop":
        make_desktop(args)
    else:
        make_checksums(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
