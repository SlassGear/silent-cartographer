"""The one-time move from Krea Image Studio's data folder (zero GPU required)."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from silent_cartographer import data_move
from silent_cartographer.data_move import DataMoveError, default_data_dir, move_old_data
from silent_cartographer.service import StudioService
from silent_cartographer.worker import dispatch


class DataMoveTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        # A non-ASCII folder, as under many user names: JSON stores it escaped.
        base = Path(self._tmp.name).resolve() / "数据"
        self.share = base / "share"
        self.app_data = base / "config"
        self.share.mkdir(parents=True)
        self.app_data.mkdir()
        self.models = base / "models"
        self.old = self.share / "krea-image-studio"
        self.new = self.share / "silent-cartographer"
        for patch in (
            mock.patch.dict(os.environ, {data_move.DATA_ENV: ""}),
            mock.patch.object(data_move, "share_dir", return_value=self.share),
            mock.patch.object(data_move, "app_data_dir", return_value=self.app_data),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def _old_project(self) -> tuple[str, str]:
        svc = StudioService(data_dir=self.old, models_dir=self.models, backend="fixture")
        sample = svc.create_sample_project("concept-dual")
        pid = sample["project"]["id"]
        svc.chain_artifact(pid, sample["artifact"]["id"], "pixel")
        svc.run_recipe(pid, {"mode": "pixel", "pipeline": "krea2_pixel", "prompt": "chibi", "pixel_grid": 64, "max_colors": 24})
        return pid, sample["artifact"]["id"]

    def _stored_text(self, root: Path) -> str:
        with closing(sqlite3.connect(root / "studio.sqlite")) as conn:
            rows = []
            for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"):
                rows += [str(cell) for row in conn.execute(f'SELECT * FROM "{table}"') for cell in row]
        files = [p.read_text(encoding="utf-8") for p in root.rglob("*.json") if "runtime" not in p.relative_to(root).parts[:1]]
        return "\n".join(rows + files)

    @staticmethod
    def _forms(folder: Path) -> set[str]:
        """A folder as it can appear in stored text: plain, or inside JSON (backslashes doubled, non-ASCII maybe escaped)."""
        text = str(folder)
        return {text, json.dumps(text)[1:-1], json.dumps(text, ensure_ascii=False)[1:-1]}

    def test_fresh_install_moves_nothing(self) -> None:
        self.assertEqual(move_old_data(self.share, self.app_data), "none")
        self.assertEqual(default_data_dir(), self.new.resolve())

    def test_old_folder_is_renamed_once_and_paths_follow(self) -> None:
        pid, first = self._old_project()
        old_text = self._stored_text(self.old)
        self.assertTrue(any(form in old_text for form in self._forms(self.old)))

        svc = StudioService(models_dir=self.models, backend="fixture")
        self.assertEqual(svc.data_dir, self.new.resolve())
        self.assertFalse(self.old.exists())
        self.assertFalse((self.new / data_move.MOVE_MARKER).exists())
        self.assertIn("Moved", (self.new / data_move.MOVE_LOG).read_text(encoding="utf-8"))

        stored = self._stored_text(self.new)
        for needle in self._forms(self.old):
            self.assertNotIn(needle, stored)
        state = dispatch(svc, "state", {"project_id": pid})
        self.assertEqual(len(state["artifacts"]), 2)
        for artifact in state["artifacts"]:
            self.assertTrue(Path(artifact["image_path"]).is_file(), artifact["image_path"])
            self.assertTrue(Path(artifact["image_path"]).is_relative_to(self.new))
        # The moved project keeps working: chain the first artifact again.
        svc.chain_artifact(pid, first, "upscale")
        # Later starts find nothing to move.
        self.assertEqual(move_old_data(self.share, self.app_data), "none")

    def test_both_folders_are_left_alone(self) -> None:
        self.old.mkdir()
        self.new.mkdir()
        self.assertEqual(move_old_data(self.share, self.app_data), "both")
        self.assertTrue(self.old.is_dir())
        self.assertIn("left untouched", (self.new / data_move.MOVE_LOG).read_text(encoding="utf-8"))

    def test_running_old_app_or_failed_rename_changes_nothing(self) -> None:
        self.old.mkdir()
        profile = self.app_data / "Krea Image Studio"
        profile.mkdir()
        os.symlink(f"{socket.gethostname()}-{os.getpid()}", profile / "SingletonLock")
        with self.assertRaises(DataMoveError):
            move_old_data(self.share, self.app_data)
        self.assertTrue(self.old.is_dir())
        self.assertFalse(self.new.exists())
        (profile / "SingletonLock").unlink()

        with mock.patch.object(Path, "rename", side_effect=OSError("denied")):
            with self.assertRaises(DataMoveError):
                move_old_data(self.share, self.app_data)
        self.assertTrue(self.old.is_dir())
        self.assertFalse((self.old / data_move.MOVE_MARKER).exists())

    def test_explicit_data_dir_moves_nothing(self) -> None:
        self.old.mkdir()
        os.environ[data_move.DATA_ENV] = str(self.share / "elsewhere")
        self.assertEqual(default_data_dir(), (self.share / "elsewhere").resolve())
        self.assertTrue(self.old.is_dir())

    def test_service_refuses_while_the_old_app_runs(self) -> None:
        self.old.mkdir()
        with mock.patch.object(data_move, "_old_app_running", return_value=True):
            with self.assertRaises(DataMoveError):
                StudioService(models_dir=self.models, backend="fixture")


class OfflineBundleNameTests(unittest.TestCase):
    def test_old_bundles_are_refused_and_new_ones_named(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            svc = StudioService(data_dir=t / "data", models_dir=t / "models", backend="fixture")
            made = svc.models.create_offline_bundle(t / "bundle", groups=[])
            self.assertTrue(Path(made["manifest"]).name.startswith("silent-cartographer-offline-v"))
            self.assertTrue(svc.models.verify_offline_bundle(made["manifest"])["ok"])
            old = t / "bundle" / "krea-image-offline-v0.1.0.json"
            old.write_text(json.dumps({"schema_version": 1, "bundle_type": "krea-image-offline-bundle/1", "models": []}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "silent-cartographer-offline"):
                svc.models.verify_offline_bundle(old)


if __name__ == "__main__":
    unittest.main()
