"""Where the projects are: the folder the user chose, and the one-time move of what Krea Image Studio left.

That was the name before The Silent Cartographer. Its folder is renamed, never copied, and the absolute paths stored inside it follow. Shared model
weights live in `~/Models/shared` and are never touched.
"""

from __future__ import annotations

import errno
import hashlib
import itertools
import json
import os
import shutil
import socket
import sqlite3
import stat
import sys
import time
from contextlib import closing
from pathlib import Path

from .data_lock import LOCK_FILES

DATA_ENV = "SILENT_CARTOGRAPHER_DATA_DIR"
DATA_DIR_NAME = "silent-cartographer"
OLD_DATA_DIR_NAME = "krea-image-studio"
# Electron profile of the old desktop app; only read to see whether that app still runs.
OLD_APP_DIR_NAME = "Krea Image Studio"
# Written into the old folder before it is renamed, so the stored paths are rewritten even when the
# process that renamed it stops right after.
MOVE_MARKER = ".moved-from.json"
MOVE_LOG = "data-move.log"
# In the usual folder: which other folder the user chose. Writing it is the one step that switches; until the move is
# through it also names the folder that was left (`from`). `left` is a folder of ours that an earlier move could not delete,
# `kept` are those that nothing deletes.
CHOICE = "data-folder.json"
DATABASE = "studio.sqlite"
# Only folders with these names, and with our note inside, are ever deleted.
UNFINISHED = "silent-cartographer-unfinished-move"  # in the new folder: the copy, until the switch
ASIDE = "silent-cartographer-projects-being-moved"  # in the old folder: the originals, just before the switch
OLD = "silent-cartographer-old-projects"  # the same after the switch
OLDS = (OLD, f"{OLD}-2", f"{OLD}-3")  # for the case that the user has a folder with this name
OURS = {UNFINISHED, ASIDE, *OLDS}
KEPT = "silent-cartographer-projects-changed-while-moving"  # never deleted: something was still written there
NOTE = "about-this-folder.json"
# These stay in the usual folder wherever the projects are.
STAYS = {CHOICE, f"{CHOICE}.new", *LOCK_FILES}
# The rest of `runtime` belongs to the user: workflows, pictures, own nodes and models of the app's ComfyUI.
REGENERATED = {Path("runtime", *parts) for parts in (
    ["comfyui.log"], ["model-paths.yaml"], ["extra_model_paths.yaml"], ["comfyui", "temp"], ["comfyui", "custom_nodes", "exit_with_app"])}
BUSY_SECONDS = 10.0
MOVING = "The projects are being moved to another folder. Wait until that has finished, then try again."
CUT_OFF = "A move of the projects was cut off and cannot be ended now. Check the disk and start The Silent Cartographer again."
NOT_ENDED = "A move of the projects in this folder was cut off. Start The Silent Cartographer once without naming a data folder, so that it can put them back."
INSIDE = "Choose a folder outside the current one"
IN_PROGRAM = "Choose a folder outside the one of the program, which is only for its own files."
CHANGED = "Another program keeps changing files of the projects, so nothing was moved. Close it and try again."
IN_USE = "Another window or command of The Silent Cartographer is using the projects. Close it, or wait until it has finished, and try again."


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


def usual_data_dir() -> Path:
    return (share_dir() / DATA_DIR_NAME).resolve()


def chosen_data_dir() -> Path:
    return Path(_choice()["path"])


def left_over() -> str:
    choice = _choice()
    active = Path(choice["path"])
    for left in (choice.get("left"), *choice.get("kept", [])):
        try:
            # The user may have gone on working in one of them.
            if left and _ours(Path(left)) and not any(_same(Path(left), place) for place in (active, *active.parents)):
                return left
        except OSError:
            pass
    return ""


def left_kind(left: Path) -> str:
    """`changed` when the folder may have something that is nowhere else, `copied` when everything was copied."""
    if left.name.startswith(KEPT) or left.name in (ASIDE, *OLDS) and _changed(left):
        return "changed"
    return "copied"


def _choice() -> dict:
    usual = usual_data_dir()
    try:
        choice = json.loads((usual / CHOICE).read_text(encoding="utf-8"))
        return {**choice, "path": str(Path(choice["path"]))}
    except (OSError, ValueError, KeyError, TypeError):
        return {"path": str(usual)}


def default_data_dir() -> Path:
    """`$SILENT_CARTOGRAPHER_DATA_DIR`, else `~/.local/share/silent-cartographer` after moving old data there once."""
    env = os.environ.get(DATA_ENV, "").strip()
    if env:
        return Path(env).expanduser().resolve()
    move_old_data(share_dir(), app_data_dir())
    data_dir = usual_data_dir()
    finish_move(data_dir)
    chosen = chosen_data_dir()
    if chosen != data_dir and not chosen.is_dir():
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
        db = data_dir / DATABASE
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


def move_data_dir(given: Path, target: Path) -> tuple[Path, Path | None]:
    """Copy projects and pictures to `target`, check them, switch over, then delete the old ones.

    A folder that already holds this app's data is used as it is, and the old one is left alone. In a folder with
    other files, a new one is made; the folder of the program is refused. The caller sees to it that nobody else uses the projects. Returns the folder now in
    use, and what of the old one is still there.

    The copy is made under a name of ours, then the originals get one too, then CHOICE is written, then the copy gets
    its real name. `settle` ends or takes back a move that stopped at any of these steps.
    """
    settle()
    old, target, usual = given.resolve(), Path(target).expanduser().resolve(), usual_data_dir()
    _adopt(old)
    if _same(target, old):
        return given, None
    program = program_folder()
    if program and any(_same(place, program) for place in (target, *target.parents)):
        raise ValueError(IN_PROGRAM)
    for place in (target, *target.parents):
        # Later moves clean these up, so nothing may live in there; except in one that is taken over as it is.
        if (place / NOTE).is_file() and _named_by_us(place) and not (place == target and (place / DATABASE).is_file() and (place.name != UNFINISHED or _complete(place))):
            raise _left_behind(place)
    _take_back(target)
    _clear(target)
    if target.is_dir() and not (target / DATABASE).is_file() and _occupied(target):
        target = target / DATA_DIR_NAME
        if _same(target, old):
            return given, None
        _take_back(target)
        _clear(target)
    if (target / DATABASE).is_file():
        _choose(target)
        _adopt(target)
        return target, None
    if program and any(_same(target, place) for place in program.parents):
        raise ValueError(IN_PROGRAM)
    if any(_same(place, old) for place in target.parents):
        raise ValueError(INSIDE)
    if target.is_dir() and _occupied(target):
        raise _not_empty(target)
    if os.path.lexists(old / ASIDE):
        raise _not_empty(old / ASIDE)

    _checkpoint(old)
    # The same folder may be written in several ways when there are links on the way.
    prefixes = list(dict.fromkeys([str(given), str(old)]))
    made = [p for p in (target, *target.parents) if not p.exists()]
    staged = target / UNFINISHED
    try:
        target.mkdir(parents=True, exist_ok=True)
        _begin(staged)
        names = _in_order(p.name for p in old.iterdir() if not _stays(p.name))
        # Better to learn now than after hours of copying that the projects cannot be renamed: a file of them is open, or
        # they are a disk of their own.
        _set_aside(old, reversed(names), target)
        _restore(old)
        _set_aside(old, [], target)
        # A mounted folder can show the inside of the old one under any path. Then the new folder turns up in there.
        if any(UNFINISHED in names for base, names, _ in _walk(old) if Path(base) != old):
            raise ValueError(INSIDE)
        found = _look(old)
        needed, free = sum(stamp[0] for stamp in found.values() if isinstance(stamp, tuple)), shutil.disk_usage(target).free
        if needed > free:
            raise ValueError(f"Not enough space in {target}: {needed / 1e9:.1f} GB needed, {free / 1e9:.1f} GB free")
        _copy(old, staged, found, old, target, prefixes)
        for folder in [target, *(p.parent for p in made)]:
            _sync(folder)
        written = {path: _identity(staged / path) for path, stamp in found.items() if isinstance(stamp, tuple)}

        names = _in_order(p.name for p in old.iterdir() if not _stays(p.name))
        _set_aside(old, reversed(names), target)
        try:
            whole = all(_identity(staged / path) == wrote for path, wrote in written.items())
        except OSError:
            whole = False
        if not whole:  # It went aside together with the originals.
            raise ValueError(INSIDE)
        # Other programs do not know about the move: what one of them wrote in the meantime has to come along.
        for _ in range(4):
            _checkpoint(old / ASIDE)
            news = _news(old / ASIDE, found)
            if not news:
                break
            _copy(old / ASIDE, staged, news, old, target, prefixes)
            found |= news
        else:
            raise ValueError(CHANGED)
        _begin(old / ASIDE, to=str(target), found=_listing(found))  # For whoever deletes them, perhaps at a later start.
        _begin(staged, complete="yes")
        _choose(target, given)
        _publish(target)
    except BaseException:
        try:
            _undo(given, target)
            for folder in made:
                folder.rmdir()
        except (OSError, ValueError):
            pass  # The next start or the next move does it.
        raise
    try:
        settle()
    except (OSError, ValueError):
        pass  # Still marked in CHOICE, so the next start goes on.
    if not _arrived(target):
        raise OSError(errno.EIO, "The new folder cannot be reached any more", str(target))
    kept = None
    try:
        _sync(target)
        place = _old_place(old)
        if _ours(place) and _arrived(target):
            kept = _discard(place)
            if "from" not in _choice():
                _choose(target)  # Nothing is left.
        if not _same(old, usual) and not any(old.iterdir()):
            old.rmdir()
    except (OSError, ValueError):
        pass  # The projects are in their new place all the same.
    return target, next((p for p in (kept, _old_place(old), old / ASIDE) if p and p.exists() and _ours(p)), None)


def unsettled() -> bool:
    choice = _choice()
    return "from" in choice or _ours(Path(choice["path"]) / ASIDE) or _stranded(Path(choice["path"]))


def _arrived(folder: Path) -> bool:
    """The projects have their real names."""
    return (folder / DATABASE).is_file() and not (_ours(folder / UNFINISHED) and _inside(folder / UNFINISHED))


def _complete(staged: Path) -> bool:
    try:
        return _ours(staged) and "complete" in json.loads((staged / NOTE).read_text(encoding="utf-8")) and bool(_inside(staged))
    except (OSError, ValueError):
        return False


def _stranded(folder: Path) -> bool:
    """A disk that was pulled can forget the last step of a move that seemed to be through. Then this is the only copy."""
    return _complete(folder / UNFINISHED) and not (folder / DATABASE).exists()


def only_tidying() -> bool:
    """The switch is done and the projects have their real names, so they can be used before `settle` is through."""
    return "from" in _choice() and _arrived(chosen_data_dir())


def settle() -> None:
    """End a move that stopped after the switch, or take back one that stopped before it."""
    choice = _choice()
    active = Path(choice["path"])
    if not active.is_dir():
        return  # default_data_dir() tells the user.
    if "from" in choice:
        old = Path(choice["from"])
        _publish(active)
        if (active / DATABASE).is_file() or not _ours(old / ASIDE):
            try:
                _sync(active)  # Before anything happens to the originals.
                place = _old_place(old)
                if _ours(old / ASIDE):
                    if _ours(place):
                        _discard(place)
                    _rename(old / ASIDE, place)
                if _ours(place) and not (old / DATABASE).exists():
                    # Earlier versions left `runtime` here and copied nothing of it. With the originals it is checked and named.
                    for name in ("runtime", f"{DATABASE}-wal", f"{DATABASE}-shm"):
                        if os.path.lexists(old / name) and not os.path.lexists(place / name):
                            _rename(old / name, place / name)
                    _sync(old)
                # Where the old disk is not connected, the originals are still under their former name.
                _choose(active, left=place if old.is_dir() else old / ASIDE)
            except OSError:
                pass  # The projects can be used; the next start tries again.
            return
        # The copy is gone, for example with another disk under the same path. The originals are not.
        _choose(old)
        active = old
    if _ours(active / ASIDE):
        goal = _goal(active / ASIDE)
        _restore(active)
        if goal:
            try:
                _choose(active, left=goal / UNFINISHED)
            except OSError:
                pass  # The projects are back all the same.
    if _stranded(active):
        _publish(active)


def _in_order(names) -> list[str]:
    """The database last: with it, a folder counts as one with projects."""
    return sorted(names, key=lambda name: name == DATABASE)


def _inside(place: Path) -> list[str]:
    return _in_order(p.name for p in place.iterdir() if p.name not in (NOTE, f"{NOTE}.new"))


def _take_back(folder: Path) -> None:
    """The user chose a folder where a move stopped before its switch: its originals are the projects to use."""
    aside, choice = folder / ASIDE, _choice()
    if not _ours(aside) or (folder / DATABASE).exists():
        return
    if _same(Path(choice.get("left", folder)), aside):
        _discard(aside)  # That move did switch, so they are outdated.
    elif not _has_projects(Path(choice["path"])) and not _same(Path(choice.get("from", aside)), folder) and not _same(_goal(aside) or aside, Path(choice["path"])):
        _restore(folder)
    # Otherwise they may be older than the projects in use, and `_clear` names the folder.


def _has_projects(folder: Path) -> bool:
    if not (folder / DATABASE).is_file():
        return False
    try:
        with closing(sqlite3.connect(folder / DATABASE)) as db:
            return db.execute("SELECT 1 FROM projects").fetchone() is not None
    except sqlite3.Error:
        return True  # Not certain that it is empty.


def _goal(aside: Path) -> Path | None:
    """Where these originals were to be moved."""
    try:
        return Path(json.loads((aside / NOTE).read_text(encoding="utf-8"))["to"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _old_place(old: Path) -> Path:
    """The name for the originals after the switch, unless something of the user has it."""
    return next((old / name for name in OLDS if _ours(old / name) or not os.path.lexists(old / name)), old / OLD)


def _set_aside(old: Path, names, target: Path) -> None:
    try:
        _begin(old / ASIDE, to=str(target))
        for name in names:
            _rename(old / name, old / ASIDE / name)
        _sync(old / ASIDE)
        _sync(old)
    except OSError as error:
        raise ValueError(f"The projects in {old} cannot be moved, so nothing was changed. Close programs that have files of them open. ({error})") from error


def _publish(target: Path) -> None:
    """Give the finished copy its real names."""
    staged = target / UNFINISHED
    if not _ours(staged):
        return
    for name in _inside(staged):
        _make_way(target / name)
        _rename(staged / name, target / name)
    _sync(staged)
    _sync(target)
    _drop(staged)


def _undo(given: Path, target: Path) -> None:
    """In this order every step leaves something that `settle` understands."""
    choice = _choice()
    if "from" in choice and _same(Path(choice["path"]), target):  # Not an earlier move whose tidying is stuck.
        try:
            _begin(target / UNFINISHED, complete="yes")  # It was verified before the switch.
            for name in reversed(_inside(given / ASIDE)):
                if not os.path.lexists(target / UNFINISHED / name):
                    _rename(target / name, target / UNFINISHED / name)
            _sync(target)
        except OSError:
            if os.path.lexists(target / DATABASE):
                raise  # Otherwise the disk is gone, or the copy cannot be used; then only the originals count.
        _choose(given)
    if _ours(given / ASIDE):
        _restore(given)
    if not os.path.lexists(given / DATABASE):
        return  # Its disk is gone, too: keep the copy.
    try:
        if _ours(target / UNFINISHED):
            _drop(target / UNFINISHED)
    except OSError:
        _choose(given, left=target / UNFINISHED)
        raise


def _restore(folder: Path) -> None:
    for name in _inside(folder / ASIDE):
        _make_way(folder / name, folder / ASIDE)
        _rename(folder / ASIDE / name, folder / name)
    _sync(folder)
    _drop(folder / ASIDE)


def _left_behind(path: Path) -> ValueError:
    if not _ours(path):
        return _not_empty(path)
    return ValueError(f"An earlier move left projects in {path}. Choose another folder, or delete that one if your projects are complete in The Silent Cartographer.")


def _not_empty(path: Path) -> ValueError:
    return ValueError(f"The folder is not empty: {path}")


def _make_way(path: Path, waiting: Path | None = None) -> None:
    if path.is_dir() and not any(path.iterdir()):
        path.rmdir()
    if os.path.lexists(path):
        if waiting:
            raise ValueError(f"The folder is not empty: {path}. Move it away, because the projects in {waiting} belong there, and start again.")
        raise _not_empty(path)


def _same(one: Path, other: Path) -> bool:
    """Also through links, mounts and other upper and lower case."""
    try:
        return one == other or one.samefile(other)
    except OSError:
        return False


def _identity(path: Path) -> tuple[int, int, int]:
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size


def _occupied(folder: Path) -> bool:
    return any(path.name not in STAYS and not path.name.startswith(KEPT) for path in folder.iterdir())


def program_folder() -> Path | None:
    """What an update replaces: the folder of the installed app, or the checkout."""
    source = Path(__file__).resolve().parents[1]
    if source.parent.name == "studio" and source.parents[1].name.lower() == "resources":
        app = source.parents[2]
        return app.parent if app.name == "Contents" else app
    return source.parent if source.name == "src" else None


def _named_by_us(folder: Path) -> bool:
    return folder.name in OURS or folder.name.startswith(KEPT)


def _adopt(folder: Path) -> None:
    """A folder in use is the user's, also when a move once made it: without the note nothing deletes it."""
    if _named_by_us(folder):
        (folder / NOTE).unlink(missing_ok=True)


def _stays(name: str) -> bool:
    """Not one of the user's things at the top of the folder."""
    return name in {*STAYS, *OURS, NOTE, f"{NOTE}.new", f"{DATABASE}-wal", f"{DATABASE}-shm"} or name.startswith(KEPT)


def _checkpoint(folder: Path) -> None:
    """Take what SQLite still keeps next to the database into it."""
    db = sqlite3.connect(str(folder / DATABASE), timeout=BUSY_SECONDS)
    try:
        if db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
            raise ValueError("Another program is using the projects. Close it and try again.")
    finally:
        db.close()


def _walk(top: Path, onerror=None):
    """Like `os.walk`, which does not go into links but on Windows does go into junctions."""
    for base, names, others in os.walk(top, onerror=onerror):
        yield base, names, others
        names[:] = [name for name in names if not os.path.isjunction(os.path.join(base, name))]


def _look(source: Path) -> dict[Path, tuple[int, int] | str | None]:
    """What of the user is in `source`, parents first: size and time of a file, where a link leads, None for a folder."""

    def refuse(error: OSError) -> None:
        raise error  # What cannot be read would be missing from the copy.

    found: dict[Path, tuple[int, int] | str | None] = {}
    for base, names, others in _walk(source, refuse):
        inside = Path(base).relative_to(source)
        names[:], others = ([name for name in some if inside / name not in REGENERATED and not (inside == Path() and _stays(name))] for some in (names, others))
        for name in [*names, *others]:
            path = Path(base) / name
            if path.is_symlink() or path.is_junction():
                found[inside / name] = os.readlink(path)
            elif path.is_dir():
                found[inside / name] = None
            else:
                stat = path.stat()
                found[inside / name] = (stat.st_size, stat.st_mtime_ns)
    return found


def _news(source: Path, known: dict) -> dict:
    """What is new or changed since `known` was found there."""
    return {path: stamp for path, stamp in _look(source).items() if path not in known or known[path] != stamp}


def _changed(place: Path) -> bool:
    """Whether the originals in `place` have something that was not copied."""
    log = place / f"{DATABASE}-wal"
    try:
        if log.exists() and log.stat().st_size:
            return True
        there = _look(place)
        if not there:
            return False
        try:
            known = {Path(path): tuple(stamp) if isinstance(stamp, list) else stamp for path, stamp in json.loads(json.loads((place / NOTE).read_text(encoding="utf-8"))["found"]).items()}
            return bool(_news(place, known))
        except (KeyError, ValueError, TypeError, AttributeError):
            pass  # A move by an earlier version left no list.
        goal = _goal(place)
        if goal is None:
            return True
        copied = _look(goal)
        return any(not _copied(path, stamp, copied) for path, stamp in there.items())
    except OSError:
        return True  # Not certain that the copy has everything.


def _copied(path: Path, stamp, copied: dict) -> bool:
    """Files were copied with their time. Stored paths were rewritten in some, which changes the size."""
    there = copied.get(path, 0)
    if isinstance(stamp, tuple) and isinstance(there, tuple):
        return stamp[1] == there[1] and (stamp[0] == there[0] or path == Path(DATABASE) or path.suffix == ".json")
    return type(stamp) is type(there)


def _listing(found: dict) -> str:
    """For the note of the originals. Text in text, because a file name need not be valid Unicode."""
    return json.dumps({path.as_posix(): stamp for path, stamp in found.items()})


def _discard(place: Path) -> Path | None:
    """Delete originals that a move has copied. If something in them is new since then, keep them under a name that nothing deletes."""
    if not _changed(place):
        _drop(place)
        return None
    kept = next(free for n in itertools.count(1) if not os.path.lexists(free := place.with_name(KEPT if n == 1 else f"{KEPT}-{n}")))
    choice = _choice()
    _write(usual_data_dir() / CHOICE, {**choice, "kept": [*choice.get("kept", []), str(kept)]})  # First, so that the user is told of it.
    _rename(place, kept)
    _sync(kept.parent)
    return kept


def _copy(source: Path, staged: Path, found: dict, old: Path, final: Path, prefixes: list[str]) -> None:
    """Copy what was `found` in `source` to `staged`, with the stored paths as they will be in `final`."""
    files = [path for path, stamp in found.items() if isinstance(stamp, tuple)]
    for path, stamp in found.items():
        if stamp is None:
            (staged / path).mkdir()
        else:
            _remove(staged / path)  # An earlier state of it. Writing into it would follow a link.
    for path in files:
        shutil.copyfile(source / path, staged / path)
        _sync(staged / path)
    for path in files:
        if hasattr(os, "posix_fadvise"):  # Read it from the disk, not from memory.
            with (staged / path).open("rb") as stream:
                os.posix_fadvise(stream.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        if _sha256(source / path) != _sha256(staged / path):
            raise OSError(f"The copy of {source / path} differs from it")
    for path, stamp in found.items():
        if isinstance(stamp, str):
            # Links stay links: what they lead to outside is not ours, and inside it is copied anyway.
            place = Path(os.path.realpath(source / path))
            inside = next((folder for folder in (source, old) if place.is_relative_to(folder)), None)
            if inside:
                place = final / place.relative_to(inside)
            _link(source / path, place, staged / path)
    for path in files:
        # In `runtime` are ComfyUI's own files and the user's workflows; `finish_move` leaves them alone as well.
        if path == Path(DATABASE) or path.suffix == ".json" and path.parts[0] != "runtime":
            for prefix in prefixes:
                (_retarget_json if path.suffix == ".json" else _retarget_sqlite)(staged / path, prefix, str(final))
            _sync(staged / path)
        shutil.copystat(source / path, staged / path)  # Last: it may make the copy read-only.
    for folder in dict.fromkeys([staged, *(staged / path.parent for path in found), *(staged / path for path, stamp in found.items() if stamp is None)]):
        _sync(folder)


def _link(source: Path, place: Path, link: Path) -> None:
    """A link like `source` that leads to `place`."""
    try:
        if source.is_junction():
            import _winapi  # Only on Windows, where a junction needs no special right and a link does.

            _winapi.CreateJunction(str(place), str(link))
        else:
            os.symlink(place, link, target_is_directory=source.is_dir())
    except OSError as error:
        raise ValueError(f"The link {source} cannot be made in the new folder, so nothing was moved. Remove it, or on Windows turn on Developer Mode. ({error})") from error


def _begin(place: Path, **more: str) -> None:
    """Make a folder of ours. The note comes first, so that whatever it holds is known as ours."""
    place.mkdir(exist_ok=True)
    _write(place / NOTE, {"about": "The Silent Cartographer made this folder while moving its projects and removes it afterwards. Start it once before you delete it.", **more})
    _sync(place)
    _sync(place.parent)


def _ours(place: Path) -> bool:
    if place.is_symlink() or place.is_junction() or not place.is_dir():
        return False
    return (place / NOTE).is_file() or all(path.name == f"{NOTE}.new" for path in place.iterdir())


def _clear(folder: Path) -> None:
    """Remove what an earlier move left in `folder`, which is not in use."""
    if _complete(folder / UNFINISHED) and not _same(Path(_choice().get("left", folder)), folder / UNFINISHED):
        raise _left_behind(folder / UNFINISHED)  # Perhaps the only copy: its last step got lost with the disk.
    if _ours(folder / UNFINISHED):
        _drop(folder / UNFINISHED)
    for name in OLDS:
        if _ours(folder / name):
            _discard(folder / name)
    if _ours(folder / ASIDE) and not _inside(folder / ASIDE):
        _drop(folder / ASIDE)  # That move stopped while it was copying.
    for name in (UNFINISHED, ASIDE):  # Somebody else's, or originals of a move that nobody has settled.
        if os.path.lexists(folder / name):
            raise _left_behind(folder / name)


def _drop(place: Path) -> None:
    for path in place.iterdir():
        if path.name != NOTE:
            _remove(path)
    (place / NOTE).unlink(missing_ok=True)  # Last, so that the rest stays recognizable.
    place.rmdir()


def _remove_read_only(remove, path, error) -> None:
    """Windows deletes a read-only file only after that mark is gone. What still cannot be deleted stays; `_remove` tells."""
    if remove not in (os.unlink, os.rmdir) or os.path.islink(path) or os.path.isjunction(path):
        return
    try:
        os.chmod(path, os.stat(path).st_mode | stat.S_IWRITE)
        remove(path)
    except OSError:
        pass


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink() and not path.is_junction():
        shutil.rmtree(path, onexc=_remove_read_only)  # As much as possible, not only up to the first problem.
    elif os.path.lexists(path):
        try:
            path.unlink()
        except OSError as error:
            _remove_read_only(os.unlink, path, error)
    if os.path.lexists(path):
        raise OSError(f"Could not delete {path}")


def _rename(source: Path, target: Path) -> None:
    for attempt in range(10):
        try:
            source.rename(target)
            return
        except PermissionError:
            # On Windows a virus scanner may still hold a new file for a moment.
            if attempt == 9:
                raise
            time.sleep(0.3)


def _choose(folder: Path, came_from: Path | None = None, left: Path | None = None) -> None:
    usual = usual_data_dir()
    usual.mkdir(parents=True, exist_ok=True)
    choice = {"path": str(folder)}
    left = left or _choice().get("left")
    try:
        gone = not left or Path(left).parent.is_dir() and not _ours(Path(left))
    except OSError:
        gone = False  # Perhaps it is on a disk that is not connected now.
    if not gone:
        choice["left"] = str(left)
    kept = [path for path in _choice().get("kept", []) if os.path.lexists(path) or not Path(path).parent.is_dir()]
    if kept:
        choice["kept"] = kept
    if came_from:
        choice["from"] = str(came_from)
    if len(choice) == 1 and _same(folder, usual):
        (usual / CHOICE).unlink(missing_ok=True)
    else:
        _write(usual / CHOICE, choice)
    _sync(usual)


def _write(path: Path, data: dict) -> None:
    """Like write_json, but on the disk before it takes the place of the old file."""
    fresh = path.with_name(f"{path.name}.new")
    try:
        fresh.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
        _sync(fresh)
        fresh.replace(path)
    except BaseException:
        fresh.unlink(missing_ok=True)
        raise


def _sync(path: Path) -> None:
    """Return when the file, or the list of names in the folder, is on the disk."""
    folder = path.is_dir()
    if folder and os.name == "nt":
        return  # Windows has no such call for folders; NTFS keeps a log of renames.
    # Without O_BINARY, Windows opens for reading and writing by cutting off a last byte 0x1A, the old mark for the end of a text.
    fd = os.open(path, os.O_RDWR | os.O_BINARY if os.name == "nt" else os.O_RDONLY)
    try:
        os.fsync(fd)
    except OSError as error:
        # Some file systems cannot do this for folders; a real write error must not pass.
        if not folder or error.errno not in (errno.EINVAL, errno.ENOTSUP):
            raise
    finally:
        os.close(fd)
