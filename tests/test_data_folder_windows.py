"""Projects and pictures moving to another folder: what only a real Windows shows."""

from __future__ import annotations

import contextlib
import json
import stat
import sys
import unittest
from pathlib import Path
from unittest import mock

from silent_cartographer import data_move
from support import IsolatedCase


def junction(target: Path, link: Path) -> None:
    import _winapi

    _winapi.CreateJunction(str(target), str(link))


def read_only(path: Path) -> None:
    path.chmod(stat.S_IREAD)


@contextlib.contextmanager
def held(path: Path):
    """Open in a program that lets others read the file, but not write, rename or delete it."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.CreateFileW(str(path), 0x80000000, 1, None, 3, 0, None)  # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        kernel32.CloseHandle(handle)


def contents(folder: Path) -> dict[str, bytes]:
    """Every file, not through junctions."""
    found = {}
    for path in folder.iterdir():
        if path.is_dir() and not path.is_junction():
            found |= {f"{path.name}/{name}": data for name, data in contents(path).items()}
        elif path.is_file():
            found[path.name] = path.read_bytes()
    return found


@unittest.skipUnless(sys.platform == "win32", "junctions, read-only files and open files of Windows")
class TestDataFolderOnWindows(IsolatedCase):
    def setUp(self) -> None:
        super().setUp()
        self.service = self.new_service(backend="fixture")
        self.old, self.disk, self.outside = self.service.data_dir, self.home / "disk", self.home / "outside"
        self.disk.mkdir()
        self.fill(self.outside)
        self.pid = self.service.create_project("Mill")["id"]
        self.service.run_recipe(self.pid, {"mode": "concept", "prompt": "A mill"})
        self.project = self.old / "projects" / self.pid
        self.fill(self.project / "mine")
        self.fill(self.old / "runtime" / "comfyui" / "input")
        self.before, self.behind = self.saved(self.old), contents(self.outside)
        self.assertGreaterEqual(len(self.before), 7)  # With the picture.

    def fill(self, folder: Path) -> None:
        for name in ("one.bin", "two.bin", "deep/er/three.bin"):
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(f"{folder.name} {name}".encode())

    def saved(self, folder: Path, written: Path | None = None) -> dict:
        """What a move takes along, except the database. It rewrites the paths in JSON files, so they count without the folder."""
        found = {}
        for name in ("projects", "runtime/comfyui/input"):
            for file, data in contents(folder / name).items():
                found[f"{name}/{file}"] = data_move._swap_prefix(json.loads(data), str(written or folder), "") if file.endswith(".json") else data
        return found

    def check_in(self, folder: Path) -> None:
        """Everything is there, and the app uses it there."""
        self.assertEqual(self.saved(folder), self.before)
        self.check_used(folder)

    def check_used(self, folder: Path) -> None:
        self.assertEqual(self.service.data_dir, folder)
        pictures = [Path(art["image_path"]) for art in self.service.get_state(self.pid)["artifacts"]]
        self.assertTrue(pictures)
        for picture in pictures:
            self.assertTrue(picture.is_relative_to(folder) and picture.is_file())

    def of_moves(self, folder: Path) -> list[str]:
        return [path.name for path in folder.iterdir() if path.name.startswith("silent-cartographer-")] if folder.exists() else []

    def check_gone(self, folder: Path) -> None:
        """Nothing of the projects or of a move is left."""
        self.assertEqual(self.of_moves(folder), [])
        for name in ("projects", "runtime", data_move.DATABASE):
            self.assertFalse((folder / name).exists(), name)

    def test_a_junction_inside_a_project(self) -> None:
        junction(self.outside, self.project / "references")
        for place, former in ((self.disk, self.old), (self.old, self.disk)):
            self.assertFalse(self.service.move_data(place)["left"])
            self.check_in(place)
            self.check_gone(former)
            link = place / "projects" / self.pid / "references"
            self.assertTrue(link.is_junction() and link.samefile(self.outside))
            self.assertEqual(contents(self.outside), self.behind)

    def test_projects_and_runtime_are_junctions(self) -> None:
        self.service.close()
        names, real = ("projects", "runtime"), self.home / "real"
        real.mkdir()
        for name in names:
            data_move._rename(self.old / name, real / name)
            junction(real / name, self.old / name)
        self.service = self.new_service(backend="fixture")
        behind = contents(real)
        for place, former in ((self.disk, self.old), (self.old, self.disk)):
            self.assertFalse(self.service.move_data(place)["left"])
            self.check_used(place)
            for name in names:
                self.assertTrue((place / name).is_junction() and (place / name).samefile(real / name))
            self.check_gone(former)  # Only the junctions went.
            there = contents(real)
            self.assertEqual({name: there.get(name) for name in behind}, behind)

    def test_a_junction_with_the_name_of_the_old_projects(self) -> None:
        """It is the user's, even when a note like ours is behind it."""
        (self.outside / data_move.NOTE).write_text('{"found": "{}"}', encoding="utf-8")
        self.behind = contents(self.outside)
        link = self.old / data_move.OLD
        junction(self.outside, link)
        # Besides something of the user, the projects get a folder of their own.
        for place, chosen in ((self.disk, self.disk), (self.old / data_move.DATA_DIR_NAME, self.old)):
            self.assertFalse(self.service.move_data(chosen)["left"])
            self.check_in(place)
            self.assertTrue(link.is_junction() and link.samefile(self.outside))
            self.assertEqual(contents(self.outside), self.behind)
            self.assertEqual(self.of_moves(self.old), [data_move.OLD])

    def test_a_junction_that_cannot_be_made_again(self) -> None:
        """Windows makes none to a folder that is missing, or that is not there before the projects have arrived."""
        gone, link = self.home / "gone", self.project / "references"
        gone.mkdir()
        for target in (gone, self.project):
            with self.subTest(target=target.name):
                junction(target, link)
                if target == gone:
                    gone.rmdir()
                with self.assertRaises(ValueError) as caught:
                    self.service.move_data(self.disk)
                self.assertIn(f"The link {link} cannot be made", str(caught.exception))
                self.assertTrue(link.is_junction())
                self.check_in(self.old)
                self.assertEqual((list(self.disk.iterdir()), self.of_moves(self.old)), ([], []))
                link.unlink()
        self.service.move_data(self.disk)
        self.check_in(self.disk)
        self.check_gone(self.old)

    def test_files_that_end_like_an_old_text(self) -> None:
        """Windows takes a last byte 0x1A for the end of a text, and cuts it off when such a file is opened the wrong way."""
        for name in ("picture.png", "only.bin"):
            (self.project / "mine" / name).write_bytes(name.encode() * (name != "only.bin") + b"\x1a")
        self.before = self.saved(self.old)
        for place in (self.disk, self.old):
            self.assertFalse(self.service.move_data(place)["left"])
            self.check_in(place)
        file = self.outside / "after the comparison.sqlite"
        file.write_bytes(b"row\x1a")
        data_move._sync(file)
        self.assertEqual(file.read_bytes(), b"row\x1a")

    def test_read_only_files(self) -> None:
        names = [f"projects/{self.pid}/mine/one.bin", f"projects/{self.pid}/mine/deep/er/three.bin", "runtime/comfyui/input/two.bin"]
        for name in names:
            read_only(self.old / name)
        read_only(self.project / "mine" / "deep")  # Explorer marks folders with an icon of their own.
        for place, former in ((self.disk, self.old), (self.old, self.disk)):
            self.assertFalse(self.service.move_data(place)["left"])
            self.check_in(place)
            self.check_gone(former)
            for name in names:
                self.assertFalse((place / name).stat().st_mode & stat.S_IWRITE)

    def test_a_file_that_is_open_before_the_switch(self) -> None:
        file, copy = self.project / "mine" / "deep" / "er" / "three.bin", data_move._copy
        for stage in ("from the start", "since the copy"):
            with self.subTest(stage), contextlib.ExitStack() as opened:
                def copying(*args) -> None:
                    opened.enter_context(held(file))
                    copy(*args)

                if stage == "from the start":
                    opened.enter_context(held(file))
                    copying = copy
                with mock.patch.object(data_move, "_copy", copying), self.assertRaisesRegex(ValueError, "nothing was changed. Close programs"):
                    self.service.move_data(self.disk)
                self.check_in(self.old)
                self.assertEqual((list(self.disk.iterdir()), self.of_moves(self.old)), ([], []))
        self.assertFalse(self.service.move_data(self.disk)["left"])
        self.check_in(self.disk)
        self.check_gone(self.old)

    def test_an_original_that_is_open_after_the_switch(self) -> None:
        file = Path("projects") / self.pid / "mine" / "deep" / "er" / "three.bin"
        # Before the originals get their last name, and while they are deleted.
        for step, name in (("_publish", data_move.ASIDE), ("_discard", data_move.OLD)):
            with self.subTest(step), contextlib.ExitStack() as opened:
                real, left, opened_once = getattr(data_move, step), self.old / name, []

                def opening(*args):
                    if not opened_once:
                        opened_once.append(True)
                        opened.enter_context(held(left / file))
                    return real(*args)

                with mock.patch.object(data_move, step, opening):
                    place = self.service.move_data(self.disk)
                self.assertTrue(opened_once)
                self.assertEqual((Path(place["left"]), place["left_kind"]), (left, "copied"))
                self.check_in(self.disk)
                kept = contents(left / "projects")
                self.assertEqual(kept[file.relative_to("projects").as_posix()], self.before[file.as_posix()])
                if step == "_publish":
                    self.assertEqual(self.saved(left, self.old), self.before)
            # Closed: the way back tidies up and takes everything along.
            self.assertFalse(self.service.move_data(self.old)["left"])
            self.check_in(self.old)
            self.check_gone(self.disk)
            self.assertEqual(self.of_moves(self.old), [])


if __name__ == "__main__":
    unittest.main()
