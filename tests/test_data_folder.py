"""Projects and pictures moving to another folder."""

from __future__ import annotations

import errno
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from contextlib import closing
from pathlib import Path
from unittest import mock

from silent_cartographer import data_lock, data_move
from silent_cartographer import service as service_module
from silent_cartographer.data_move import DataMoveError
from silent_cartographer.worker import dispatch
from support import IsolatedCase

SRC = str(Path(__file__).resolve().parents[1] / "src")


class TestDataFolder(IsolatedCase):
    def setUp(self) -> None:
        super().setUp()
        self.service = self.new_service(backend="fixture")
        self.old, self.disk = self.service.data_dir, self.home / "disk"
        self.pid = self.service.create_project("Mill")["id"]
        self.picture = Path(self.service.run_recipe(self.pid, {"mode": "concept", "prompt": "A mill"})["image_path"])

    def check_whole(self, service, folder: Path, projects: int = 1) -> None:
        self.assertEqual(service.data_dir, folder)
        state = service.get_state(self.pid)
        self.assertEqual(len(state["projects"]), projects)
        for art in state["artifacts"]:
            self.assertTrue(Path(art["image_path"]).is_relative_to(folder) and Path(art["image_path"]).is_file())
            self.assertTrue(Path(art["extras"]["run_dir"]).is_dir())

    def test_projects_move_and_open_from_the_new_place(self) -> None:
        self.disk.mkdir()
        (self.disk / "holiday.txt").write_text("mine", encoding="utf-8")
        place = Path(dispatch(self.service, "data.move", {"path": str(self.disk)})["path"])
        self.assertEqual(place.parent, self.disk)  # Not between the files of the user.
        self.assertFalse(self.picture.exists())
        self.service.close()
        again = self.new_service(backend="fixture")
        self.check_whole(again, place)
        # And back to the usual folder.
        self.assertEqual(Path(again.move_data(self.old)["path"]), self.old)
        self.check_whole(self.new_service(backend="fixture"), self.old)
        self.assertEqual([p.name for p in self.disk.iterdir()], ["holiday.txt"])

    def test_a_failed_move_changes_nothing(self) -> None:
        with mock.patch("silent_cartographer.data_move._sha256", side_effect=lambda path: str(path).encode()):
            with self.assertRaises(OSError):
                self.service.move_data(self.disk)
        self.assertFalse(self.disk.exists())
        self.check_whole(self.new_service(backend="fixture"), self.old)

    def test_a_missing_disk_is_reported_instead_of_starting_empty(self) -> None:
        self.service.move_data(self.disk)
        self.disk.rename(self.home / "unplugged")
        with self.assertRaisesRegex(DataMoveError, "cannot be found"):
            self.new_service(backend="fixture")

    def test_a_full_disk_changes_nothing(self) -> None:
        self.disk.mkdir()
        real = shutil.copyfile

        def full(source, target, **kwargs):
            if os.fspath(source).endswith(".png"):
                raise OSError(errno.ENOSPC, "No space left on device")
            return real(source, target, **kwargs)

        with mock.patch.object(shutil, "copyfile", full), self.assertRaises(OSError):
            self.service.move_data(self.disk)
        self.assertEqual(list(self.disk.iterdir()), [])
        self.check_whole(self.service, self.old)

    def test_a_disk_too_full_for_the_note(self) -> None:
        self.disk.mkdir(exist_ok=True)

        def full(fd: int) -> None:
            raise OSError(errno.ENOSPC, "No space left on device")

        with mock.patch.object(os, "fsync", full), self.assertRaises(OSError):
            self.service.move_data(self.disk)
        self.assertEqual(list(self.disk.iterdir()), [])
        self.check_whole(self.service, self.old)

    def test_what_was_saved_in_the_comfyui_of_the_app_comes_along(self) -> None:
        mine = {"user/default/workflows/mine.json": json.dumps({"path": str(self.old)}), "input/a.png": "in", "output/b.png": "out",
                "custom_nodes/own/node.py": "node", "models/loras/own.safetensors": "weights", "user/comfyui.db": "db"}
        ours = ("comfyui.log", "model-paths.yaml", "comfyui/temp/preview.png", "comfyui/custom_nodes/exit_with_app/__init__.py")
        for name, text in {**{f"comfyui/{name}": text for name, text in mine.items()}, **dict.fromkeys(ours, "")}.items():
            path = self.old / "runtime" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        for place in (self.disk, self.old):
            self.service.move_data(place)
            base = place / "runtime" / "comfyui"
            self.assertEqual({name: (base / name).read_text(encoding="utf-8") for name in mine}, mine)
            self.assertFalse([name for name in ours if (place / "runtime" / name).exists()])
            self.check_whole(self.service, place)

    def test_not_into_the_folder_of_the_program(self) -> None:
        program = self.home / "apps" / "The Silent Cartographer"
        (program / "resources").mkdir(parents=True)
        with mock.patch.object(data_move, "program_folder", return_value=program, create=True):
            for inside in (program, program / "mine"):
                with self.assertRaisesRegex(ValueError, "outside the one of the program"):
                    self.service.move_data(inside)
            self.assertEqual([p.name for p in program.iterdir()], ["resources"])
            self.assertEqual(Path(self.service.move_data(program.parent)["path"]), program.parent / "silent-cartographer")
            shutil.copytree(program.parent / "silent-cartographer", self.disk)
            (self.disk / "Programs").mkdir()
        with mock.patch.object(data_move, "program_folder", return_value=self.disk / "Programs", create=True):
            self.service.move_data(self.disk)  # Projects around it can be used as they are.
            self.assertEqual(self.service.data_dir, self.disk)

    def test_the_folder_of_the_program(self) -> None:
        for module, program in (
            ("app/resources/studio/source/silent_cartographer/data_move.py", "app"),
            ("My.app/Contents/Resources/studio/source/silent_cartographer/data_move.py", "My.app"),
            ("repo/src/silent_cartographer/data_move.py", "repo"),
            ("env/site-packages/silent_cartographer/data_move.py", None),
        ):
            with mock.patch.object(data_move, "__file__", str(self.home.resolve() / module)):
                self.assertEqual(data_move.program_folder(), program and self.home.resolve() / program)

    # Another program writes during the move

    def test_what_is_written_during_the_copy_comes_along(self) -> None:
        real, calls, note = data_move._set_aside, [], self.old / "projects" / self.pid / "note.json"
        note.write_text("{}", encoding="utf-8")

        def set_aside(old, names, target) -> None:
            names = list(names)
            if names:
                calls.append(names)
            if names and len(calls) == 2:  # Everything is copied.
                (old / "projects" / self.pid / "late").mkdir()
                (old / "projects" / self.pid / "late" / "new.png").write_bytes(b"new")
                note.write_text(json.dumps({"path": str(self.picture)}), encoding="utf-8")
                with closing(sqlite3.connect(old / "studio.sqlite")) as conn:
                    conn.execute("CREATE TABLE late (path TEXT)")
                    conn.execute("INSERT INTO late VALUES (?)", (str(self.picture),))
                    conn.commit()
            real(old, names, target)

        with mock.patch.object(data_move, "_set_aside", set_aside):
            self.service.move_data(self.disk)
        moved, picture = self.disk / "projects" / self.pid, str(self.disk / self.picture.relative_to(self.old))
        self.assertEqual((moved / "late" / "new.png").read_bytes(), b"new")
        self.assertEqual(json.loads((moved / "note.json").read_text(encoding="utf-8")), {"path": picture})
        with closing(sqlite3.connect(self.disk / "studio.sqlite")) as conn:
            self.assertEqual(conn.execute("SELECT path FROM late").fetchone()[0], picture)
        self.check_whole(self.service, self.disk)

    def test_what_is_written_at_the_very_end_is_kept(self) -> None:
        real = data_move.settle

        def settle() -> None:
            real()
            if (self.old / data_move.OLD / "projects").exists():
                (self.old / data_move.OLD / "projects" / "late.txt").write_text("late", encoding="utf-8")

        with mock.patch.object(data_move, "settle", settle):
            left = Path(self.service.move_data(self.disk)["left"])
        self.assertEqual((left / "projects" / "late.txt").read_text(encoding="utf-8"), "late")
        self.assertEqual(data_move.left_over(), str(left))
        self.assertEqual(self.service.data_location()["left_kind"], "changed")
        for place in (self.old, self.disk):
            self.assertEqual(Path(self.service.move_data(place)["path"]), place)
            self.assertEqual((left / "projects" / "late.txt").read_text(encoding="utf-8"), "late")
            self.check_whole(self.service, place)

    def test_what_is_written_after_a_cut_is_kept(self) -> None:
        """The power went after the switch. No later start or move deletes what is new in the originals."""
        old_note = "; begin = data_move._begin; data_move._begin = lambda place, **more: begin(place, **{k: v for k, v in more.items() if k != 'found'})"
        cuts = {
            "before tidying": "data_move.settle = lambda real=data_move.settle: os._exit(9) if 'from' in data_move._choice() else real()",
            "before deleting": "data_move._drop = lambda place, real=data_move._drop: os._exit(9) if place.name == data_move.OLD else real(place)",
        }
        # Releases so far left no list of what they had copied.
        for name, cut, written in [(name, cut + more, written) for name, cut in cuts.items() for more in ("", old_note) for written in (True, False)]:
            with self.subTest(name, recorded="begin" not in cut, written=written):
                note = self.old / "projects" / self.pid / "note.txt"
                note.write_text("before", encoding="utf-8")
                self.killed_at(cut)
                aside = next(p for p in (self.old / data_move.ASIDE, self.old / data_move.OLD) if (p / "projects").exists())
                project = aside / "projects" / self.pid
                if written:
                    (project / "late.txt").write_text("late", encoding="utf-8")
                    (project / "note.txt").write_text("after!", encoding="utf-8")
                self.service = self.new_service(backend="fixture")
                self.check_whole(self.service, self.disk)
                self.assertEqual(self.service.data_location()["left_kind"], "changed" if written else "copied")
                for place in (self.old, self.disk, self.old):
                    self.assertEqual(Path(self.service.move_data(place)["path"]), place)
                kept = self.old / data_move.KEPT
                self.assertEqual(kept.exists(), written)
                if written:
                    texts = [(kept / "projects" / self.pid / name).read_text(encoding="utf-8") for name in ("late.txt", "note.txt")]
                    self.assertEqual(texts, ["late", "after!"])
                    self.assertEqual(data_move.left_over(), str(kept))
                    shutil.rmtree(kept)

    def test_runtime_that_an_earlier_version_did_not_come_to_is_named(self) -> None:
        """It switched and set the originals aside, but was cut off before `runtime`, which it never copied."""
        workflow = self.old / "runtime" / "comfyui" / "user" / "mine.json"
        workflow.parent.mkdir(parents=True, exist_ok=True)
        workflow.write_text("{}", encoding="utf-8")
        self.service.close()
        shutil.copytree(self.old, self.disk, ignore=shutil.ignore_patterns("runtime", "data-folder.json"))
        data_move._retarget_sqlite(self.disk / "studio.sqlite", str(self.old), str(self.disk))
        data_move._begin(self.old / data_move.ASIDE, to=str(self.disk))
        for name in ("projects", "studio.sqlite"):
            (self.old / name).rename(self.old / data_move.ASIDE / name)
        data_move._choose(self.disk, self.old)
        self.service = self.new_service(backend="fixture")
        self.check_whole(self.service, self.disk)
        place = self.service.data_location()
        self.assertEqual(place["left_kind"], "changed")
        self.assertTrue((Path(place["left"]) / workflow.relative_to(self.old)).is_file())
        self.assertEqual(Path(self.service.move_data(self.old)["path"]), self.old)  # Nothing is in the way of going back.
        place = self.service.data_location()
        self.assertTrue((Path(place["left"]) / workflow.relative_to(self.old)).is_file())

    def test_a_folder_that_a_move_left_can_be_used(self) -> None:
        """Then nothing calls it a leftover or tidies it away."""
        with mock.patch.object(data_move, "_discard", side_effect=OSError("held")):
            old = Path(self.service.move_data(self.disk)["left"])
        (old / data_move.NOTE).write_text('{"found": "{}"}', encoding="utf-8")
        self.assertEqual(self.service.data_location()["left_kind"], "changed")
        with self.assertRaisesRegex(ValueError, "left projects in"):
            self.service.move_data(old / "inside")
        self.assertEqual((self.service.move_data(old)["left"], self.service.data_dir), ("", old))
        back = Path(self.service.move_data(self.old)["path"])
        self.assertTrue((back / self.picture.relative_to(self.old)).is_file())
        self.assertEqual([project["id"] for project in self.service.get_state(self.pid)["projects"]], [self.pid])

    def test_read_only_files_do_not_stop_the_tidying(self) -> None:
        """Windows refuses to delete them, for example the packs of a git repository."""
        real = os.unlink

        def unlink(path, *args, dir_fd=None, **kwargs) -> None:
            if not os.stat(path, dir_fd=dir_fd, follow_symlinks=False).st_mode & 0o200:
                raise PermissionError(errno.EACCES, "Access is denied", str(path))
            real(path, *args, dir_fd=dir_fd, **kwargs)

        pack = self.old / "projects" / self.pid / "pack.idx"
        pack.write_text("git")
        pack.chmod(0o444)
        with mock.patch.object(os, "unlink", unlink):
            with mock.patch.object(data_move, "_listing", side_effect=OSError("disk full")), self.assertRaisesRegex(OSError, "disk full"):
                self.service.move_data(self.disk)
            self.assertEqual(self.service.move_data(self.disk)["left"], "")
        self.assertEqual((self.disk / pack.relative_to(self.old)).read_text(), "git")

    def test_of_a_junction_only_the_link_goes(self) -> None:
        """Windows calls a junction a folder and not a link."""
        outside = self.disk.parent / "outside"
        outside.mkdir()
        (outside / "mine.txt").write_text("mine")
        outside.chmod(0o500)
        mode = outside.stat().st_mode  # Windows knows only read-only or not.
        self.addCleanup(outside.chmod, 0o700)
        junction = self.disk.parent / "junction"
        junction.symlink_to(outside, target_is_directory=True)
        with mock.patch.object(Path, "is_symlink", return_value=False), mock.patch.object(os.path, "islink", return_value=False), \
                mock.patch.object(Path, "is_junction", lambda path: path == junction), mock.patch.object(os.path, "isjunction", lambda path: Path(path) == junction):
            with mock.patch.object(os, "unlink", side_effect=PermissionError("held")), self.assertRaisesRegex(OSError, "Could not delete"):
                data_move._remove(junction)
            self.assertEqual(outside.stat().st_mode, mode)
            data_move._remove(junction)
        self.assertFalse(os.path.lexists(junction))
        self.assertEqual((outside / "mine.txt").read_text(), "mine")

    def test_a_link_that_cannot_be_made_is_named(self) -> None:
        link = self.old / "projects" / "aside"
        link.symlink_to(self.home, target_is_directory=True)
        with mock.patch.object(os, "symlink", side_effect=OSError(1314, "A required privilege is not held")), self.assertRaisesRegex(Exception, "link .*aside.* Developer Mode"):
            self.service.move_data(self.disk)
        self.assertTrue(link.is_symlink())
        self.check_whole(self.service, self.old)
        # A junction needs no such right.
        made = mock.Mock(CreateJunction=lambda place, link: os.symlink(place, link))
        with mock.patch.object(Path, "is_junction", lambda path: path.is_symlink()), mock.patch.dict(sys.modules, _winapi=made):
            self.service.move_data(self.disk)
        self.assertTrue((self.disk / link.relative_to(self.old)).samefile(self.home))

    def test_runtime_left_by_an_earlier_version_is_kept(self) -> None:
        """Earlier versions did not copy `runtime`, only put it with the originals to be deleted."""
        self.service.move_data(self.disk)
        old = self.old / data_move.OLD
        data_move._begin(old, to=str(self.disk))
        workflow = old / "runtime" / "comfyui" / "user" / "mine.json"
        workflow.parent.mkdir(parents=True)
        workflow.write_text("{}", encoding="utf-8")
        self.service.move_data(self.old)
        self.assertTrue((self.old / data_move.KEPT / workflow.relative_to(old)).is_file())

    def test_a_program_that_never_stops_writing_ends_the_move(self) -> None:
        self.disk.mkdir()
        real, count = data_move._news, iter(range(99))

        def news(source: Path, known: dict) -> dict:
            (source / "projects" / "busy.txt").write_text("x" * next(count), encoding="utf-8")
            return real(source, known)

        with mock.patch.object(data_move, "_news", news), self.assertRaisesRegex(ValueError, "keeps changing"):
            self.service.move_data(self.disk)
        self.check_whole(self.service, self.old)
        self.assertTrue((self.old / "projects" / "busy.txt").exists())
        self.assertEqual(list(self.disk.iterdir()), [])

    # Interrupted moves

    def killed_at(self, where: str) -> None:
        """Move in another process that dies like in a power cut: `where` patches the function that never returns."""
        self.service.close()
        code = (
            "import os, shutil\nfrom silent_cartographer import data_move\nfrom silent_cartographer.service import StudioService\n"
            f"service = StudioService(backend='fixture')\n{where}\nservice.move_data({str(self.disk)!r})\n"
        )
        done = subprocess.run([sys.executable, "-c", code], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 9, done.stderr)

    def test_killed_while_copying(self) -> None:
        # Whatever comes last is missing. The database first would look like a whole library.
        for last in (".sqlite", ".png"):
            with self.subTest(last=last):
                self.killed_at("real = shutil.copyfile\n"
                               f"def copy(a, b, **k):\n    os.fspath(a).endswith({last!r}) and os._exit(9)\n    return real(a, b, **k)\n"
                               "shutil.copyfile = copy")
                self.service = self.new_service(backend="fixture")
                self.check_whole(self.service, self.old)
        self.assertEqual(Path(self.service.move_data(self.disk)["path"]), self.disk)
        self.check_whole(self.service, self.disk)
        self.assertEqual(sorted(p.name for p in self.disk.iterdir() if p.name != "model-folders.json"), ["projects", "runtime", "studio.sqlite"])

    def test_killed_just_before_the_switch(self) -> None:
        """The copy was complete, but work went on in the old folder: a later move must not take the outdated copy."""
        self.killed_at("data_move._choose = lambda *a: os._exit(9)")
        again = self.new_service(backend="fixture")
        again.create_project("Made afterwards")
        self.assertEqual(Path(again.move_data(self.disk)["path"]), self.disk)
        self.check_whole(again, self.disk, projects=2)

    def test_killed_between_putting_the_copy_in_place(self) -> None:
        for times in (1, 2):
            with self.subTest(times=times):
                self.killed_at(f"real, left = data_move._rename, [{times}]\n"
                               "def rename(a, b):\n    left[0] -= 1\n    return real(a, b) if left[0] else os._exit(9)\ndata_move._rename = rename")
                self.service = self.new_service(backend="fixture")
                self.check_whole(self.service, self.old)
        self.assertEqual(Path(self.service.move_data(self.disk)["path"]), self.disk)
        self.check_whole(self.service, self.disk)

    def test_killed_just_after_the_switch(self) -> None:
        self.killed_at("real = data_move._choose\ndata_move._choose = lambda *a: (real(*a), os._exit(9))")
        again = self.new_service(backend="fixture")
        self.check_whole(again, self.disk)
        self.assertFalse((self.disk / data_move.UNFINISHED).exists())

    def test_originals_that_stay_are_no_failure_and_no_library(self) -> None:
        real = shutil.rmtree

        def stuck(path, *args, **kwargs):  # A file is open in another program (Windows).
            if Path(path) != self.old / data_move.OLD / "projects":
                real(path, *args, **kwargs)

        with mock.patch.object(shutil, "rmtree", stuck):
            answer = self.service.move_data(self.disk)
        self.assertEqual((answer["path"], answer["left"]), (str(self.disk), str(self.old / data_move.OLD)))
        self.assertTrue((self.old / data_move.OLD / self.picture.relative_to(self.old)).exists())
        self.service.create_project("Made afterwards")
        self.assertEqual(Path(self.service.move_data(self.old)["path"]), self.old)
        self.check_whole(self.service, self.old, projects=2)

    def test_a_note_that_comes_back(self) -> None:
        """The disk was pulled before the end of the move was written down on it."""
        place, notes, real = self.disk / data_move.UNFINISHED, {}, data_move._choose

        def choose(*args, **kwargs) -> None:
            if place.is_dir():
                notes.update({p.name: p.read_bytes() for p in place.iterdir() if p.is_file() and p.name.endswith("move.json") or p.name == getattr(data_move, "NOTE", "")})
            real(*args, **kwargs)

        with mock.patch.object(data_move, "_choose", choose):
            self.service.move_data(self.disk)
        self.assertTrue(notes)
        self.service.close()
        place.mkdir()
        for name, content in notes.items():
            (place / name).write_bytes(content)
        (self.old / data_move.CHOICE).unlink()  # The user began with an empty folder and takes the projects again.
        again = self.new_service(backend="fixture")
        again.move_data(self.disk)
        self.check_whole(again, self.disk)

    def test_the_folder_given_by_name_after_a_cut_off_move(self) -> None:
        for how in ({"data_dir": self.disk}, {}):
            with self.subTest(how=how):
                self.killed_at("real = data_move._choose\ndata_move._choose = lambda *a: (real(*a), os._exit(9))")
                with mock.patch.dict(os.environ, {} if how else {data_move.DATA_ENV: str(self.disk)}):
                    named = self.new_service(backend="fixture", **how)
                    self.check_whole(named, self.disk)
                    late = named.create_project("Late")["id"]
                    named.close()
                self.service = self.new_service(backend="fixture")
                self.check_whole(self.service, self.disk, projects=2)
                self.service.move_data(self.old)
                self.check_whole(self.service, self.old, projects=2)
                self.service.move_data(self.disk)
                self.check_whole(self.service, self.disk, projects=2)
                self.service.move_data(self.old)
                with self.service.store._connect() as conn:
                    conn.execute("DELETE FROM projects WHERE id = ?", (late,))

    def test_originals_set_aside_are_not_started_as_an_empty_folder(self) -> None:
        self.killed_at("data_move._choose = lambda *a: os._exit(9)")
        elsewhere = {"HOME": str(self.home / "other user"), "USERPROFILE": str(self.home / "other user")}
        with mock.patch.dict(os.environ, elsewhere), self.assertRaisesRegex(DataMoveError, "cut off"):
            self.new_service(data_dir=self.old, backend="fixture")
        self.check_whole(self.new_service(data_dir=self.old, backend="fixture"), self.old)

    def test_a_foreign_folder_is_never_removed(self) -> None:
        mine = self.disk / data_move.UNFINISHED / "mine.txt"
        mine.parent.mkdir(parents=True)
        mine.write_text("mine", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not empty"):
            self.service.move_data(self.disk)
        self.assertEqual(mine.read_text(encoding="utf-8"), "mine")
        self.check_whole(self.service, self.old)

    def test_on_the_disk_before_the_originals_go(self) -> None:
        synced, real_sync, real_choose, real_remove = set(), os.fsync, data_move._choose, shutil.rmtree

        def fsync(fd: int) -> None:
            real_sync(fd)
            stat = os.fstat(fd)
            synced.add((stat.st_dev, stat.st_ino))

        def check(*paths: Path) -> None:
            for path in paths:
                if path.is_file() or os.name != "nt":  # Windows has no sync for folders.
                    self.assertIn((path.stat().st_dev, path.stat().st_ino), synced, path)

        def choose(*args, **kwargs) -> None:
            check(self.disk, *self.disk.rglob("*"), self.old)
            real_choose(*args, **kwargs)

        def rmtree(path, *args, **kwargs):
            if Path(path).is_relative_to(self.old):
                check(self.disk, *(p for p in self.disk.iterdir()), self.old, self.old / data_move.CHOICE)
            real_remove(path, *args, **kwargs)

        with mock.patch.object(os, "fsync", fsync), mock.patch.object(data_move, "_choose", choose), mock.patch.object(shutil, "rmtree", rmtree):
            self.service.move_data(self.disk)
        self.check_whole(self.service, self.disk)

    def test_a_database_in_use_is_not_left_behind(self) -> None:
        """What another program keeps in the write-ahead log is not in the copied file yet."""
        with closing(sqlite3.connect(self.old / "studio.sqlite")) as reader:
            reader.execute("BEGIN")
            reader.execute("SELECT * FROM projects").fetchall()
            self.service.create_project("Only in the log")
            with mock.patch.object(data_move, "BUSY_SECONDS", 0.1, create=True), self.assertRaisesRegex(ValueError, "using the projects"):
                self.service.move_data(self.disk)
        self.check_whole(self.service, self.old, projects=2)

    @unittest.skipIf(os.name == "nt", "links need a privilege on Windows")
    def test_links_inside_projects(self) -> None:
        project, outside = self.old / "projects" / self.pid, self.home / "outside"
        outside.mkdir()
        (outside / "clip.png").write_bytes(b"clip")
        (project / "within").symlink_to(self.picture)
        (project / "loop").symlink_to(project, target_is_directory=True)
        (project / "references").symlink_to(outside, target_is_directory=True)
        (project / "gone").symlink_to(self.home / "unplugged")
        self.service.move_data(self.disk)
        moved = self.disk / "projects" / self.pid
        self.assertTrue((moved / "within").samefile(self.disk / self.picture.relative_to(self.old)))
        self.assertTrue((moved / "loop").samefile(moved))
        self.assertTrue((moved / "references").samefile(outside))
        self.assertEqual((moved / "gone").readlink(), self.home / "unplugged")
        self.assertTrue((outside / "clip.png").is_file())

    @unittest.skipIf(os.name == "nt", "links need a privilege on Windows")
    def test_a_choice_through_a_link(self) -> None:
        self.service.move_data(self.disk)
        self.service.close()
        link = self.home / "link"
        link.symlink_to(self.disk, target_is_directory=True)
        (self.old / data_move.CHOICE).write_text(json.dumps({"path": str(link)}), encoding="utf-8")
        data_move._retarget_sqlite(self.disk / "studio.sqlite", str(self.disk), str(link))
        service = self.new_service(backend="fixture")
        service.run_recipe(self.pid, {"mode": "concept", "prompt": "Another mill"})
        for inside in (self.disk / "projects" / "new", link / "projects" / "new", self.disk / "runtime" / "new"):
            with self.assertRaisesRegex(ValueError, "outside"):
                service.move_data(inside)
        self.assertEqual(Path(service.move_data(self.disk)["path"]), link)  # Already there.
        third = self.home / "third"
        service.move_data(third)
        self.check_whole(service, third)
        with closing(sqlite3.connect(third / "studio.sqlite")) as conn:
            dump = "\n".join(conn.iterdump())
        self.assertNotIn(str(link) + os.sep, dump)
        self.assertNotIn(str(self.disk) + os.sep, dump)

    def test_a_mounted_view_of_the_projects(self) -> None:
        unshare = ["unshare", "-rm"]
        self.disk.mkdir()
        if not shutil.which("unshare") or subprocess.run([*unshare, "mount", "--bind", str(self.home), str(self.disk)], capture_output=True).returncode:
            self.skipTest("no mounts here")
        self.service.close()
        code = "import sys, pathlib\nfrom silent_cartographer import data_move\n" \
               "try:\n    data_move.move_data_dir(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))\nexcept ValueError as error:\n    print(error)\n"
        project = self.old / "projects" / self.pid
        for shown, target in ((project / "runs", "new"), (self.old / "projects", "new"), (self.old / "runtime", ""), (self.old, "new")):
            with self.subTest(shown=shown.name, target=target):
                before = sorted(self.old.rglob("*"))
                done = subprocess.run([*unshare, "sh", "-c", 'mount --bind "$1" "$2" && shift 2 && exec "$@"', "sh", str(shown), str(self.disk),
                                       sys.executable, "-c", code, str(self.old), str(self.disk / target)],
                                      env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=60)
                self.assertIn("outside the current one", done.stdout, done.stderr)
                self.assertEqual(sorted(self.old.rglob("*")), before)
        self.check_whole(self.new_service(backend="fixture"), self.old)

    @unittest.skipIf(os.name == "nt", "needs file modes")
    def test_files_that_can_only_be_read(self) -> None:
        recipe = next((self.old / "projects").rglob("recipe.json"))
        recipe.write_text(json.dumps({"source_image": str(self.picture)}), encoding="utf-8")
        recipe.chmod(0o444)
        self.picture.chmod(0o444)
        self.service.move_data(self.disk)
        self.check_whole(self.service, self.disk)
        moved = self.disk / recipe.relative_to(self.old)
        self.assertEqual(json.loads(moved.read_text(encoding="utf-8"))["source_image"], str(self.disk / self.picture.relative_to(self.old)))
        self.assertEqual(moved.stat().st_mode & 0o777, 0o444)

    def test_lock_files_of_somebody_else(self) -> None:
        self.service.close()
        with mock.patch.object(data_lock, "_open", side_effect=PermissionError(13, "Permission denied")):
            service = self.new_service(backend="fixture")
            service.create_project("Still works")
            with self.assertRaisesRegex(DataMoveError, "no lock file"):
                service.move_data(self.disk)
        self.check_whole(service, self.old, projects=2)

    # App and CLI at the same time

    def cli(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", "silent_cartographer", *arguments], env={**os.environ, "PYTHONPATH": SRC},
                              capture_output=True, text=True, encoding="utf-8", timeout=120)

    def test_no_move_while_another_program_uses_the_projects(self) -> None:
        self.assertEqual(self.cli("compile", "--prompt", "x").returncode, 0)  # Side by side is fine.
        other = self.new_service(backend="fixture")
        with self.assertRaisesRegex(DataMoveError, "^Another window or command"):
            self.service.move_data(self.disk)
        self.check_whole(self.service, self.old)
        other.close()
        given = self.new_service(data_dir=self.old, backend="fixture")  # The same folder by another way.
        with self.assertRaises(DataMoveError):
            self.service.move_data(self.disk)
        given.close()
        self.new_service(data_dir=self.home / "elsewhere", backend="fixture")  # Not in the way.
        self.service.move_data(self.disk)
        self.check_whole(self.service, self.disk)

    def test_nobody_starts_during_a_move(self) -> None:
        answers, real = [], shutil.copyfile

        def copyfile(source, target, **kwargs):
            if not answers:
                answers.extend([self.cli("--backend", "fixture", "gen", "--prompt", "x"), self.cli("--data-dir", str(self.old), "--backend", "fixture", "gen", "--prompt", "x")])
            return real(source, target, **kwargs)

        with mock.patch.object(shutil, "copyfile", copyfile):
            self.service.move_data(self.disk)
        for done in answers:
            self.assertEqual(done.returncode, 2, done.stdout)
            self.assertIn("The projects are being moved", done.stderr)
        self.check_whole(self.service, self.disk)
        self.assertFalse((self.old / "studio.sqlite").exists())

    def test_a_request_of_the_http_server_and_a_move_exclude_each_other(self) -> None:
        from silent_cartographer import server

        started: list = []
        real_server = server.ThreadingHTTPServer
        with mock.patch.object(server, "ThreadingHTTPServer", lambda address, handler: started.append(real_server(("127.0.0.1", 0), handler)) or started[0]):
            thread = threading.Thread(target=server.run_http_server, args=(self.service,))
            thread.start()
            while not started:
                pass
        self.addCleanup(thread.join)
        self.addCleanup(started[0].shutdown)

        def ask(method: str, **params) -> dict:
            body = json.dumps({"method": method, "params": params}).encode()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{started[0].server_port}/api/rpc", body, timeout=60) as reply:
                    return json.load(reply)
            except urllib.error.HTTPError as error:
                with error:
                    return json.load(error)

        answers, real = [], shutil.copyfile

        def copyfile(source, target, **kwargs):
            if not answers:
                answers.append(ask("project.new", name="late"))
            return real(source, target, **kwargs)

        with mock.patch.object(shutil, "copyfile", copyfile):
            self.assertEqual(Path(ask("data.move", path=str(self.disk))["result"]["path"]), self.disk)
        self.assertIn("The projects are being moved", answers[0].get("error", ""))
        self.assertTrue(ask("project.new", name="after")["ok"])
        self.check_whole(self.service, self.disk, projects=2)

    def stuck_name(self):
        """The originals cannot get their last name, for example because a program has a file of them open."""
        real = data_move._rename

        def rename(source, target):
            if Path(target).name.startswith(data_move.OLD):
                raise PermissionError(13, "Permission denied")
            real(source, target)

        return mock.patch.object(data_move, "_rename", rename)

    def test_two_starts_after_a_cut_off_move(self) -> None:
        self.killed_at("data_move._choose = lambda *a: os._exit(9)")
        both, real, outcome = threading.Barrier(2), service_module.DataLock, []

        def lock(*args, **kwargs):
            made = real(*args, **kwargs)
            both.wait(30)
            return made

        def start() -> None:
            try:
                outcome.append(self.new_service(backend="fixture"))
            except Exception as error:
                outcome.append(error)

        with mock.patch.object(service_module, "DataLock", lock):
            threads = [threading.Thread(target=start) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        for service in outcome:
            self.assertNotIsInstance(service, Exception)
            self.check_whole(service, self.old)

    def test_a_start_beside_the_app_while_old_files_are_held(self) -> None:
        self.killed_at("real = data_move._choose\ndata_move._choose = lambda *a: (real(*a), os._exit(9))")
        with self.stuck_name():
            app = self.new_service(backend="fixture")
            self.check_whole(app, self.disk)
            self.assertTrue(data_move.unsettled())
            begun = time.monotonic()
            self.check_whole(self.new_service(backend="fixture"), self.disk)
            self.assertLess(time.monotonic() - begun, 5)

    def pull_disk(self):
        """The new disk goes away when the copy is to get its real name."""
        real = data_move._rename

        def rename(source, target):
            if Path(source).parent == self.disk / data_move.UNFINISHED:
                self.disk.rename(self.home / "unplugged")
                raise OSError(errno.EIO, "Input/output error")
            real(source, target)

        return mock.patch.object(data_move, "_rename", rename)

    def test_the_new_disk_goes_away_during_the_switch(self) -> None:
        self.disk.mkdir(exist_ok=True)
        with self.pull_disk(), self.assertRaises(OSError):
            self.service.move_data(self.disk)
        self.check_whole(self.service, self.old)
        self.service.close()
        self.check_whole(self.new_service(backend="fixture"), self.old)

    def test_no_empty_library_where_a_move_cannot_be_taken_back(self) -> None:
        self.disk.mkdir(exist_ok=True)
        with self.pull_disk(), mock.patch.object(data_move, "_restore", side_effect=OSError(errno.EIO, "Input/output error")), self.assertRaisesRegex(Exception, "cut off"):
            self.service.move_data(self.disk)
        for method, params in (("state", {}), ("project.new", {"name": "Late"}), ("data.get", {})):
            with self.subTest(method=method), self.assertRaisesRegex(Exception, "cut off.*again"):
                dispatch(self.service, method, params)
        self.assertFalse((self.old / data_move.DATABASE).exists())
        self.service.close()
        self.check_whole(self.new_service(backend="fixture"), self.old)

    def test_a_chosen_folder_with_originals_set_aside(self) -> None:
        self.killed_at("data_move._choose = lambda *a: os._exit(9)")
        elsewhere = {"HOME": str(self.home / "other user"), "USERPROFILE": str(self.home / "other user")}
        with mock.patch.dict(os.environ, elsewhere):
            self.take_there()
        self.assertFalse((self.old / data_move.ASIDE).exists())

    def take_there(self) -> None:
        other = self.new_service(backend="fixture")
        self.assertEqual(Path(other.move_data(self.old)["path"]), self.old)
        self.check_whole(other, self.old)

    def test_what_is_in_the_way_of_the_originals(self) -> None:
        self.killed_at("data_move._choose = lambda *a: os._exit(9)")
        blocks = self.old / data_move.DATABASE / "mine.txt"
        blocks.parent.mkdir()
        blocks.write_text("mine", encoding="utf-8")
        with self.assertRaises(Exception) as caught:
            self.new_service(backend="fixture")
        self.assertIn(str(blocks.parent), str(caught.exception))
        self.assertIn(str(self.old / data_move.ASIDE), str(caught.exception))
        blocks.unlink()
        self.check_whole(self.new_service(backend="fixture"), self.old)

    def test_what_is_left_after_a_start_is_named(self) -> None:
        for where, now, left in (("data_move._choose = lambda *a: os._exit(9)", self.old, self.disk / data_move.UNFINISHED), ("real = data_move._choose\ndata_move._choose = lambda *a: (real(*a), os._exit(9))", self.disk, self.old / data_move.OLD)):
            with self.subTest(left=left.name):
                self.service.close()
                self.killed_at(where)
                service = self.new_service(backend="fixture")
                self.check_whole(service, now)
                self.assertTrue(left.is_dir())
                self.assertEqual(service.data_location()["left"], str(left))
                service.close()
        service = self.new_service(backend="fixture")  # Also at later starts, until a move deletes it.
        self.assertEqual(service.data_location()["left"], str(left))
        service.move_data(self.old)
        self.assertEqual(service.data_location()["left"], "")
        self.check_whole(service, self.old)

    def test_projects_that_are_a_disk_of_their_own(self) -> None:
        unshare = ["unshare", "-rm"]
        if not shutil.which("unshare") or subprocess.run([*unshare, "true"], capture_output=True).returncode:
            self.skipTest("no mounts here")
        self.service.close()
        code = (
            "import sys, pathlib, shutil\nfrom silent_cartographer import data_move\n"
            "shutil.copyfile = lambda *a, **k: print('copied')\n"
            "try:\n    data_move.move_data_dir(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))\n"
            "except Exception as error:\n    print(error)\n"
        )
        projects = self.old / "projects"
        before = sorted(self.old.rglob("*"))
        done = subprocess.run([*unshare, "sh", "-c", 'mount --bind "$1" "$1" && shift && exec "$@"', "sh", str(projects),
                               sys.executable, "-c", code, str(self.old), str(self.disk)], env={**os.environ, "PYTHONPATH": SRC}, capture_output=True, text=True, timeout=60)
        self.assertIn("cannot be moved, so nothing was changed", done.stdout, done.stderr)
        self.assertNotIn("copied", done.stdout)
        self.assertEqual(sorted(self.old.rglob("*")), before)
        self.check_whole(self.new_service(backend="fixture"), self.old)

    def test_a_folder_of_the_user_with_our_name(self) -> None:
        mine = self.old / data_move.OLD / "mine.txt"
        mine.parent.mkdir()
        mine.write_text("mine", encoding="utf-8")
        self.assertEqual(self.service.move_data(self.disk)["left"], "")
        self.assertFalse(data_move.unsettled())
        self.assertEqual([p.name for p in self.old.iterdir() if p.name.startswith(data_move.OLD)], [data_move.OLD])
        self.assertEqual(mine.read_text(encoding="utf-8"), "mine")
        self.check_whole(self.service, self.disk)

    def killed_moving(self, target: Path, where: str) -> None:
        with mock.patch.object(self, "disk", target):
            self.killed_at(where)

    def test_originals_of_a_move_that_switched_do_not_come_back(self) -> None:
        self.service.close()
        for recorded in (True, False):
            with self.subTest(recorded=recorded):
                one, two = self.home / f"one {recorded}", self.home / f"two {recorded}"
                app = self.new_service(backend="fixture")
                app.move_data(one)
                app.close()
                self.killed_moving(two, "real = data_move._choose\ndata_move._choose = lambda *a: (real(*a), os._exit(9))")
                one.rename(self.home / "unplugged")
                app = self.new_service(backend="fixture")
                self.check_whole(app, two, projects=1 if recorded else 2)
                app.create_project("Late")
                (self.home / "unplugged").rename(one)
                if recorded:
                    app.move_data(one)
                    self.assertEqual(app.data_dir, one)
                    self.assertFalse((one / data_move.ASIDE).exists())
                else:  # Another folder was left since then. Not certain enough to delete them, but they are not used.
                    choice = json.loads((self.old / data_move.CHOICE).read_text(encoding="utf-8"))
                    del choice["left"]
                    (self.old / data_move.CHOICE).write_text(json.dumps(choice), encoding="utf-8")
                    with self.assertRaisesRegex(Exception, data_move.ASIDE):
                        app.move_data(one)
                    self.assertTrue((one / data_move.ASIDE / data_move.DATABASE).exists())
                self.check_whole(app, app.data_dir, projects=2 if recorded else 3)
                app.move_data(self.old)
                app.close()

    def test_a_move_that_begins_and_dies_while_another_program_starts(self) -> None:
        self.killed_moving(self.disk, "data_move._choose = lambda *a: os._exit(9)")
        other, real, looks = data_lock.DataLock(self.old), service_module.unsettled, []

        def unsettled(*args):
            looks.append(real(*args))
            if len(looks) == 2:
                other.close()
                data_move.settle(*args)
                looks[1] = real(*args)
                try:
                    self.killed_moving(self.disk, "data_move._choose = lambda *a: os._exit(9)")
                except AssertionError:
                    pass  # Nobody can move them now, which is right.
            return looks[-1]

        with mock.patch.object(service_module, "unsettled", unsettled):
            self.check_whole(self.new_service(backend="fixture"), self.old)
        self.assertGreater(len(looks), 1)

    def test_a_stopped_copy_leaves_a_folder_usable(self) -> None:
        self.service.close()
        app = self.new_service(backend="fixture")
        app.move_data(self.disk)
        app.close()
        self.killed_moving(self.home / "elsewhere", "shutil.copyfile = lambda *a, **k: os._exit(9)")
        self.assertTrue((self.disk / data_move.ASIDE).is_dir())
        (self.old / data_move.CHOICE).unlink()
        app = self.new_service(backend="fixture")
        app.move_data(self.disk)
        self.check_whole(app, self.disk)
        self.assertFalse((self.disk / data_move.ASIDE).exists())

    def test_the_new_folder_cannot_be_opened_after_the_move(self) -> None:
        with mock.patch.object(self.service, "_use_data_dir", side_effect=OSError(errno.EIO, "Input/output error")), self.assertRaises((OSError, DataMoveError)):
            self.service.move_data(self.disk)
        with self.assertRaisesRegex(DataMoveError, "cut off.*again"):
            dispatch(self.service, "state", {})
        self.assertFalse((self.old / data_move.DATABASE).exists())
        self.service.close()
        self.check_whole(self.new_service(backend="fixture"), self.disk)

    def forgetful_disk(self):
        """`forget` undoes the renames of the finished copy, as after a sync that reported nothing."""
        real, seen = data_move._publish, {}

        def publish(target):
            staged = target / data_move.UNFINISHED
            if (staged / data_move.NOTE).is_file() and not seen:
                seen.update({"note": (staged / data_move.NOTE).read_bytes(), "names": [p.name for p in staged.iterdir() if p.name != data_move.NOTE]})
            real(target)

        def forget() -> None:
            staged = self.disk / data_move.UNFINISHED
            staged.mkdir()
            (staged / data_move.NOTE).write_bytes(seen["note"])
            for name in seen["names"]:
                (self.disk / name).rename(staged / name)

        return mock.patch.object(data_move, "_publish", publish), forget

    def test_the_new_disk_forgets_its_last_step(self) -> None:
        patched, forget = self.forgetful_disk()
        with patched:
            self.service.move_data(self.disk)
        self.service.close()
        forget()
        self.check_whole(self.new_service(backend="fixture"), self.disk)
        self.assertFalse((self.disk / data_move.UNFINISHED).exists())

    def test_the_only_copy_is_not_cleared_away(self) -> None:
        patched, forget = self.forgetful_disk()
        with patched:
            self.service.move_data(self.disk)
        self.service.close()
        forget()
        (self.old / data_move.CHOICE).unlink()  # The disk was away, and the user began with an empty folder.
        with self.assertRaisesRegex(Exception, data_move.UNFINISHED):
            self.new_service(backend="fixture").move_data(self.disk)
        self.assertTrue((self.disk / data_move.UNFINISHED / data_move.DATABASE).exists())

    def test_the_new_disk_goes_away_before_the_originals_are_deleted(self) -> None:
        patched, forget = self.forgetful_disk()
        real, away = data_move._choose, self.disk.with_name("away")

        def choose(*args, **kwargs) -> None:
            real(*args, **kwargs)
            if "from" not in json.loads((self.old / data_move.CHOICE).read_text(encoding="utf-8")) and not away.exists():
                forget()
                self.disk.rename(away)

        with patched, mock.patch.object(data_move, "_choose", choose), self.assertRaisesRegex(Exception, "cut off.*again"):
            self.service.move_data(self.disk)
        self.assertTrue((self.old / data_move.OLD / data_move.DATABASE).exists())
        self.assertFalse(self.disk.exists())
        self.service.close()
        away.rename(self.disk)
        self.check_whole(self.new_service(backend="fixture"), self.disk)

    @unittest.skipIf(os.name == "nt", "Windows has no sync for folders")
    def test_a_sync_error_stops_the_deletion(self) -> None:
        real, real_choose, failing = os.fsync, data_move._choose, []

        def choose(*args, **kwargs) -> None:
            real_choose(*args, **kwargs)
            if "from" not in json.loads((self.old / data_move.CHOICE).read_text(encoding="utf-8")):
                failing.append(True)

        def fsync(fd: int) -> None:
            if failing and os.path.samestat(os.fstat(fd), self.disk.stat()):
                raise OSError(errno.EIO, "Input/output error")
            real(fd)

        with mock.patch.object(data_move, "_choose", choose), mock.patch.object(os, "fsync", fsync):
            self.assertEqual(self.service.move_data(self.disk)["left"], str(self.old / data_move.OLD))
        self.assertTrue((self.old / data_move.OLD / data_move.DATABASE).exists())
        self.check_whole(self.service, self.disk)

    def test_the_only_copy_stays_when_the_old_disk_is_gone_too(self) -> None:
        one, real = self.home / "one", data_move._publish
        self.service.close()
        app = self.new_service(backend="fixture")
        app.move_data(one)

        def publish(target) -> None:
            if target == self.disk:
                one.rename(self.home / "broken")
                raise OSError(errno.EIO, "Input/output error")
            real(target)

        with mock.patch.object(data_move, "_publish", publish), self.assertRaisesRegex(Exception, "cut off.*again"):
            app.move_data(self.disk)
        app.close()
        with self.assertRaisesRegex(Exception, "cannot be found"):
            self.new_service(backend="fixture")
        (self.old / data_move.CHOICE).unlink()  # As the message says.
        with self.assertRaisesRegex(Exception, f"{data_move.UNFINISHED}.*Choose another folder"):
            self.new_service(backend="fixture").move_data(self.disk)
        self.assertTrue((self.disk / data_move.UNFINISHED / data_move.DATABASE).exists())

    def test_outdated_originals_do_not_come_back_after_one_more_move(self) -> None:
        one, two, three = (self.home / name for name in ("one", "two", "three"))
        self.service.close()
        app = self.new_service(backend="fixture")
        app.move_data(one)
        app.close()
        self.killed_moving(two, "real = data_move._choose\ndata_move._choose = lambda *a: (real(*a), os._exit(9))")
        one.rename(self.home / "unplugged")
        app = self.new_service(backend="fixture")
        app.create_project("Late")
        (self.home / "unplugged").rename(one)
        app.move_data(three)
        with self.assertRaisesRegex(Exception, f"{data_move.ASIDE}.*Choose another folder"):
            app.move_data(one)
        self.assertTrue((one / data_move.ASIDE / data_move.DATABASE).exists())
        self.assertEqual(app.data_dir, three)
        self.check_whole(app, three, projects=2)


@unittest.skipUnless(hasattr(os, "fork"), "needs fork")
class CutOff(IsolatedCase):
    """The move ends at each of its steps in turn. Afterwards every project is there, also after more work and moves."""

    STEPS = ((os, "mkdir"), (os, "rename"), (os, "replace"), (os, "unlink"), (os, "rmdir"), (os, "fsync"), (os, "symlink"), (shutil, "copyfile"))

    def library(self, folder: Path) -> None:
        clip = folder / "projects" / "one" / "a.png"
        clip.parent.mkdir(parents=True)
        clip.write_bytes(b"one")
        (folder / "cache.json").write_text(json.dumps({"path": str(clip)}), encoding="utf-8")
        with closing(sqlite3.connect(folder / "studio.sqlite")) as conn:
            conn.execute("CREATE TABLE t (path TEXT)")
            conn.execute("INSERT INTO t VALUES (?)", (str(clip),))
            conn.commit()

    def check(self, places: list[Path], late: list[str]) -> Path:
        """What the next start finds."""
        data_move.settle()
        folder = data_move.default_data_dir()
        self.assertIn(folder, places)
        self.assertFalse(data_move.unsettled())
        clip = folder / "projects" / "one" / "a.png"
        with closing(sqlite3.connect(folder / "studio.sqlite")) as conn:
            self.assertEqual(conn.execute("SELECT path FROM t").fetchone()[0], str(clip))
        self.assertEqual(json.loads((folder / "cache.json").read_text(encoding="utf-8")), {"path": str(clip)})
        self.assertEqual(clip.read_bytes(), b"one")
        self.assertEqual(sorted(p.name for p in clip.parent.glob("late*")), late)
        return folder

    def cut_off(self, start: Path, target: Path, step: int, how: str) -> bool:
        """True when the move had fewer steps."""
        child = os.fork()
        if not child:
            count, unsynced, real_rename = 0, [], os.rename

            def lose(real, args) -> None:
                """What a pulled disk forgets: renames since the last sync of the new folder."""
                if real is real_rename and Path(args[1]).parent == target:
                    unsynced.append(args)
                elif real.__name__ == "fsync" and os.path.samestat(os.fstat(args[0]), target.stat()):
                    unsynced.clear()

            def patched(real):
                def call(*args, **kwargs):
                    nonlocal count
                    count += 1
                    if count == step and how in ("killed", "pulled"):
                        for source, place in reversed(unsynced if how == "pulled" else []):
                            real_rename(place, source)
                        os._exit(9)
                    if count == step or count > step and how == "disk gone":
                        raise OSError(errno.EIO, "Input/output error")
                    done = real(*args, **kwargs)
                    if how == "pulled":
                        lose(real, args)
                    return done
                return call

            for module, name in self.STEPS:
                setattr(module, name, patched(getattr(module, name)))
            data_move.time.sleep = lambda seconds: None
            try:
                data_move.move_data_dir(start, target)
            except BaseException:
                os._exit(8)
            os._exit(0 if count < step else 7)
        return os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]) == 0

    def test_every_step(self) -> None:
        for how in ("killed", "pulled", "one error", "disk gone"):
            for back in (False, True):
                for step in range(1, 1000):
                    with self.subTest(how=how, back=back, step=step), tempfile.TemporaryDirectory(dir=self.home) as tmp, \
                            mock.patch.object(data_move, "share_dir", return_value=Path(tmp) / "share"):
                        usual, disk = Path(tmp) / "share" / data_move.DATA_DIR_NAME, Path(tmp) / "disk"
                        usual.mkdir(parents=True)
                        disk.mkdir()
                        start, target = (disk, usual) if back else (usual, disk)
                        self.library(start)
                        if back:
                            data_move._choose(disk)
                        done = self.cut_off(start, target, step, how)
                        now = self.check([start, target], [])
                        for place in (usual / data_move.OLD, disk / data_move.OLD, usual / data_move.UNFINISHED, disk / data_move.UNFINISHED):
                            if (place / "projects").exists():
                                self.assertEqual(data_move.left_over(), str(place))
                        (now / "projects" / "one" / "late").touch()
                        for to in (target, start):
                            data_move.move_data_dir(now, to)
                            now = self.check([to], ["late"])
                        self.assertFalse([p for p in (*usual.iterdir(), *(disk.iterdir() if disk.exists() else ())) if p.name in data_move.OURS])
                    if done:
                        break
                self.assertGreater(step, 30)


if __name__ == "__main__":
    unittest.main()
