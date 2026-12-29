"""Where the projects are: the folder the user chose, and the one-time move of what Krea Image Studio left.

That was the name before The Silent Cartographer. Its folder is renamed, never copied, and the absolute paths stored inside it follow. Shared model
weights live in `~/Models/shared` and are never touched.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import sqlite3
import sys
import time
from pathlib import Path

DATA_ENV = "SILENT_CARTOGRAPHER_DATA_DIR"
DATA_DIR_NAME = "silent-cartographer"
OLD_DATA_DIR_NAME = "krea-image-studio"
# Electron profile of the old desktop app; only read to see whether that app still runs.
OLD_APP_DIR_NAME = "Krea Image Studio"
# Written into the old folder before it is renamed, so the stored paths are rewritten even when the
# process that renamed it stops right after.
MOVE_MARKER = ".moved-from.json"
MOVE_LOG = "data-move.log"
# In the usual folder: which other folder the user chose.
CHOICE = "data-folder.json"
DATABASE = "studio.sqlite"


class DataMoveError(RuntimeError):
    """The old data folder could not be moved; nothing was changed."""


def share_dir() -> Path:
    return Path.home() / ".local" / "share"


def app_data_dir() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def default_data_dir() -> Path:
    """`$SILENT_CARTOGRAPHER_DATA_DIR`, else `~/.local/share/silent-cartographer` after moving old data there once."""
    env = os.environ.get(DATA_ENV, "").strip()
    if env:
        return Path(env).expanduser().resolve()
    move_old_data(share_dir(), app_data_dir())
    data_dir = (share_dir() / DATA_DIR_NAME).resolve()
    finish_move(data_dir)
    try:
        chosen = Path(json.loads((data_dir / CHOICE).read_text(encoding="utf-8"))["path"])
    except (OSError, ValueError, KeyError, TypeError):
        return data_dir
    if not chosen.is_dir():
        # Starting with an empty folder instead would look as if all work were lost.
        raise DataMoveError(f'The projects are in "{chosen}", which cannot be found. Connect that disk and start again, '
                            f'or delete "{data_dir / CHOICE}" to begin with an empty folder.')
    return chosen


def _note(folder: Path, line: str) -> None:
    """Record a move event once in the new folder's log; the log is for diagnosis only."""
    log = folder / MOVE_LOG
    try:
        if log.is_file() and line in log.read_text(encoding="utf-8"):
            return
        folder.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as stream:
            stream.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {line}\n")
    except OSError:
        pass


def _old_app_running(profile: Path) -> bool:
    """A running Chromium keeps `SingletonLock -> <host>-<pid>` in its profile (Linux and macOS).

    Windows holds the folder open instead, so the rename itself fails there.
    """
    try:
        target = os.readlink(profile / "SingletonLock")
    except OSError:
        return False
    host, _, pid = target.rpartition("-")
    if not host or not pid.isdigit() or host != socket.gethostname():
        return False
    try:
        os.kill(int(pid), 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def move_old_data(share: Path, app_data: Path) -> str:
    """Rename `<share>/krea-image-studio` to `<share>/silent-cartographer` once.

    Returns `none`, `moved` or `both` (both folders exist: the new one is used and the old one is left
    alone). Raises DataMoveError when the old app still runs or the rename fails; the old folder is then
    untouched.
    """
    old = share / OLD_DATA_DIR_NAME
    new = share / DATA_DIR_NAME
    if not old.is_dir():
        return "none"
    if os.path.lexists(new):
        _note(new, f'Both "{old}" and "{new}" exist: using "{new}", "{old}" was left untouched.')
        return "both"
    if _old_app_running(app_data / OLD_APP_DIR_NAME):
        raise DataMoveError(
            "Krea Image Studio is still open. Close it, then start The Silent Cartographer again so its data "
            "can move to the new folder."
        )
    marker = old / MOVE_MARKER
    wrote = False
    if not marker.exists():
        # Stored paths use the resolved folder (long names on Windows, symlinks followed), so record that form.
        marker.write_text(json.dumps({"from": str(old.resolve())}, ensure_ascii=False) + "\n", encoding="utf-8")
        wrote = True
    for attempt in range(5):
        try:
            old.rename(new)
            _note(new, f'Moved "{old}" to "{new}".')
            return "moved"
        except PermissionError:
            # Antivirus or indexing may hold a handle for a moment; a running old app holds it for good.
            if attempt == 4:
                break
            time.sleep(0.2)
        except OSError:
            break
    if wrote:
        marker.unlink(missing_ok=True)
    if not old.exists() and new.is_dir():
        return "moved"  # Another start moved it a moment earlier.
    raise DataMoveError(
        f"Could not move {old} to {new}; nothing was changed. Close Krea Image Studio and try again, "
        "or move the folder by hand."
    )


def _swap_prefix(value, old: str, new: str):
    if isinstance(value, str):
        if value == old:
            return new
        for sep in {os.sep, "/"}:
            if value.startswith(old + sep):
                return new + value[len(old):]
        return value
    if isinstance(value, list):
        return [_swap_prefix(item, old, new) for item in value]
    if isinstance(value, dict):
        return {key: _swap_prefix(item, old, new) for key, item in value.items()}
    return value


def _retarget_sqlite(db: Path, old: str, new: str) -> None:
    # Inside JSON text the old folder may be escaped: backslashes doubled on Windows, non-ASCII as \uXXXX.
    needles = sorted({old, json.dumps(old)[1:-1], json.dumps(old, ensure_ascii=False)[1:-1]})
    conn = sqlite3.connect(str(db), timeout=10.0)
    try:
        tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
        for table in tables:
            columns = [row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')]
            for column in columns:
                found = " OR ".join(f'instr("{column}", ?) > 0' for _ in needles)
                rows = conn.execute(
                    f'SELECT rowid, "{column}" FROM "{table}" WHERE typeof("{column}") = \'text\' AND ({found})',
                    needles,
                ).fetchall()
                for rowid, text in rows:
                    if text[:1] in "[{":
                        try:
                            data = json.loads(text)
                        except ValueError:
                            continue
                        swapped = _swap_prefix(data, old, new)
                        updated = json.dumps(swapped, ensure_ascii=False) if swapped != data else text
                    else:
                        updated = _swap_prefix(text, old, new)
                    if updated != text:
                        conn.execute(f'UPDATE "{table}" SET "{column}" = ? WHERE rowid = ?', (updated, rowid))
        conn.commit()
    finally:
        conn.close()


def _retarget_json(file: Path, old: str, new: str) -> None:
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    swapped = _swap_prefix(data, old, new)
    if swapped != data:
        file.write_text(json.dumps(swapped, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def finish_move(data_dir: Path) -> None:
    """Point the absolute paths stored in a moved data folder at its new place, then drop the marker.

    Covers `studio.sqlite` and the JSON files written next to the outputs (recipes, the LoRA store cache).
    """
    data_dir = Path(data_dir)
    marker = data_dir / MOVE_MARKER
    if not marker.is_file():
        return
    try:
        old = str(json.loads(marker.read_text(encoding="utf-8"))["from"])
    except (OSError, ValueError, KeyError, TypeError):
        marker.unlink(missing_ok=True)
        return
    new = str(data_dir)
    if old != new:
        db = data_dir / "studio.sqlite"
        if db.is_file():
            _retarget_sqlite(db, old, new)
        for file in sorted(data_dir.rglob("*.json")):
            if file != marker and "runtime" not in file.relative_to(data_dir).parts[:1]:
                _retarget_json(file, old, new)
    marker.unlink(missing_ok=True)
    _note(data_dir, f'Rewrote stored paths from "{old}" to "{new}".')


def _sha256(path: Path) -> bytes:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def move_data_dir(old: Path, target: Path) -> Path:
    """Copy projects and pictures to `target`, check them, switch over, then delete the old ones.

    A folder that already holds this app's data is used as it is, and the old one is left alone. In a folder with
    other files, a new one is made. Until the switch nothing changes in the old folder.
    """
    target = Path(target).expanduser().absolute()
    if target.is_dir() and not (target / DATABASE).is_file() and any(path.name != CHOICE for path in target.iterdir()):
        target = target / DATA_DIR_NAME
    if target.exists() and target.resolve() == old.resolve():
        return old
    usual = (share_dir() / DATA_DIR_NAME).resolve()
    if (target / DATABASE).is_file():
        _choose(usual, target)
        return target
    if old.resolve() in target.resolve().parents:
        raise ValueError("Choose a folder outside the current one")
    if target.is_dir() and any(path.name != CHOICE for path in target.iterdir()):
        raise ValueError(f"The folder is not empty: {target}")

    db = sqlite3.connect(str(old / DATABASE), timeout=10.0)
    try:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        db.close()
    # What our ComfyUI left behind is not worth taking along.
    names = [p.name for p in old.iterdir() if p.name not in ("runtime", CHOICE) and not p.name.startswith(f"{DATABASE}-")]
    files = [p for name in names for p in ([old / name] if (old / name).is_file() else (old / name).rglob("*")) if p.is_file()]
    made = not target.exists()
    target.mkdir(parents=True, exist_ok=True)
    needed, free = sum(p.stat().st_size for p in files), shutil.disk_usage(target).free
    try:
        if needed > free:
            raise ValueError(f"Not enough space in {target}: {needed / 1e9:.1f} GB needed, {free / 1e9:.1f} GB free")
        for name in names:
            if (old / name).is_dir():
                shutil.copytree(old / name, target / name)
            else:
                shutil.copy2(old / name, target / name)
        for path in files:
            if _sha256(path) != _sha256(target / path.relative_to(old)):
                raise OSError(f"The copy of {path} differs from it")
        (target / MOVE_MARKER).write_text(json.dumps({"from": str(old)}, ensure_ascii=False) + "\n", encoding="utf-8")
        finish_move(target)
        _choose(usual, target)
    except BaseException:
        for name in [*names, MOVE_MARKER, MOVE_LOG]:
            _remove(target / name)
        if made:
            target.rmdir()
        raise
    for name in [*names, "runtime"]:
        _remove(old / name)
    if old != usual and not any(old.iterdir()):
        old.rmdir()
    return target


def _choose(usual: Path, folder: Path) -> None:
    if folder.resolve() == usual:
        (usual / CHOICE).unlink(missing_ok=True)
        return
    usual.mkdir(parents=True, exist_ok=True)
    fresh = usual / f"{CHOICE}.new"
    fresh.write_text(json.dumps({"path": str(folder)}, ensure_ascii=False) + "\n", encoding="utf-8")
    fresh.replace(usual / CHOICE)


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)
