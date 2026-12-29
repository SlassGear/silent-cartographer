"""Every test gets a home of its own: the shared model folder and its settings belong to all SG tools on this computer."""

from __future__ import annotations

import os
import site
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class IsolatedCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        env = {
            "HOME": str(self.home), "USERPROFILE": str(self.home), "SLASSGEAR_HOME": str(self.home / "slassgear"),
            # The tests may run with packages from the user's own folder.
            "PYTHONUSERBASE": site.getuserbase(),
        }
        drop = ("SILENT_CARTOGRAPHER_DATA_DIR", "SILENT_CARTOGRAPHER_MODELS_DIR", "SILENT_CARTOGRAPHER_COMFY_URL", "ASSET_WORKBENCH_HOME")
        patch = mock.patch.dict(os.environ, {**{k: v for k, v in os.environ.items() if k not in drop}, **env}, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def new_service(self, **options):
        from silent_cartographer.service import StudioService

        service = StudioService(**options)
        self.addCleanup(service.close)
        return service
