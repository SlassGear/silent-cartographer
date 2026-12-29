"""Who uses the projects. Every worker and command shares this lock while it runs; moving the projects needs it alone.

The system drops the locks when a program ends, also after a crash. The two files stay and mean nothing by themselves.
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from pathlib import Path

LOCK_FILES = ("data.lock", "data-move.lock")

if os.name == "nt":
    import msvcrt

    # Windows' own C library has no shared locks: each user takes one free byte of these, and "alone" is all of them.
    USERS = 200

    def _lock(file, alone: bool) -> tuple[int, int] | None:
        for start, size in [(0, USERS)] if alone else [(i, 1) for i in range(USERS)]:
            os.lseek(file.fileno(), start, os.SEEK_SET)
            try:
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, size)
                return start, size
            except OSError:
                continue
        return None

    def _unlock(file, held: tuple[int, int]) -> None:
        os.lseek(file.fileno(), held[0], os.SEEK_SET)
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, held[1])
else:
    import fcntl

    def _lock(file, alone: bool) -> tuple[int, int] | None:
        try:
            fcntl.flock(file, (fcntl.LOCK_EX if alone else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError:
            return None
        return 0, 0

    def _unlock(file, held: tuple[int, int]) -> None:
        fcntl.flock(file, fcntl.LOCK_UN)


class DataInUse(Exception):
    pass


class DataLockMissing(Exception):
    pass


def _open(path: Path):
    try:
        return open(path, "ab")
    except PermissionError:
        return open(path, "rb")  # Somebody else's, for example of root. That is enough to lock it.


class DataLock:
    """Raises DataInUse while another program moves the projects.

    Where the folder allows no locks (read-only, some network folders), the app works as it always did; only `alone`
    is refused, with DataLockMissing.
    """

    def __init__(self, folder: Path, patience: float = 0):
        self._files, self._held, self.missing = [], None, ""
        try:
            for name in LOCK_FILES:
                self._files.append(_open(folder / name))
            self.share(patience)
        except OSError as error:
            self.close()
            self.missing = str(error)
        except DataInUse:
            self.close()
            raise

    def share(self, patience: float = 0) -> None:
        """Go on after `step_back`. Waits `patience` seconds for a program that has the projects alone."""
        end = time.monotonic() + patience
        while not self._held and not self.missing:
            self._held = _lock(self._files[0], alone=False)
            if not self._held:
                if time.monotonic() >= end:
                    raise DataInUse("The projects are being moved")
                time.sleep(0.05)

    def step_back(self) -> None:
        """Share no longer, so that others can have the projects alone."""
        if self._held:
            _unlock(self._files[0], self._held)  # Windows may take its time when only the file is closed.
            self._held = None

    @contextmanager
    def alone(self):
        """For the move itself. Raises DataInUse, and goes on sharing, while anybody else uses the projects."""
        if self.missing:
            raise DataLockMissing(self.missing)
        use, move = self._files
        moving = _lock(move, alone=True)
        if moving is None:
            raise DataInUse("Another program is about to move the projects")
        try:
            # A shared lock cannot become an exclusive one in one step. The second file keeps other movers out of the
            # gap, so that sharing again afterwards always works.
            self.step_back()
            try:
                alone = _lock(use, alone=True)
                if alone is None:
                    raise DataInUse("Another program uses the projects")
                try:
                    yield
                finally:
                    _unlock(use, alone)
            finally:
                self._held = _lock(use, alone=False)
        finally:
            _unlock(move, moving)

    def close(self) -> None:
        self.step_back()
        while self._files:
            self._files.pop().close()
