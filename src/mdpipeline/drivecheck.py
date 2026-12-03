"""MD-227: ask the file system about a path without ever waiting on a drive that has no disk.

On Windows a call such as ``exists`` on an empty DVD or card-reader drive can block for minutes. ``bounded`` runs the call on a helper thread
and gives up after ``TIMEOUT_SECONDS``: the caller then says "the drive isn't ready" instead of freezing the screen. The helper thread is a
daemon, so a call that never returns cannot keep the app from exiting. Nothing here writes anything.
"""
from __future__ import annotations

import errno
import re
import threading
from typing import Callable, TypeVar

T = TypeVar("T")
TIMEOUT_SECONDS = 3.0
NOT_READY_ERRNOS = (errno.ENODEV, errno.ENXIO)
WINDOWS_NOT_READY = 21                      # ERROR_NOT_READY: "The device is not ready"


class DriveNotReady(Exception):
    """The drive behind a path did not answer in time, or said it has no disk."""

    def __init__(self, path: str) -> None:
        super().__init__(path)
        self.path = path

    @property
    def message(self) -> str:
        return f"The drive {drive_label(self.path)} isn't ready. Connect or insert it, or choose another folder."


def drive_label(path: str) -> str:
    """``D:`` for ``D:\\x`` or ``/mnt/d/x``; the path itself when it names no drive."""
    found = re.match(r"^([A-Za-z]):", str(path)) or re.match(r"^/mnt/([A-Za-z])(?:/|$)", str(path))
    return f"{found.group(1).upper()}:" if found else str(path)


def _not_ready(exc: OSError) -> bool:
    return exc.errno in NOT_READY_ERRNOS or getattr(exc, "winerror", None) == WINDOWS_NOT_READY


def bounded(path: str, fn: Callable[..., T], *args) -> T:
    """``fn(*args)`` or ``DriveNotReady(path)`` when it does not return within ``TIMEOUT_SECONDS`` or the drive reports it has no disk."""
    box: dict = {}

    def run() -> None:
        try:
            box["value"] = fn(*args)
        except BaseException as exc:                     # handed to the caller's thread
            box["error"] = exc

    worker = threading.Thread(target=run, name="drive-check", daemon=True)
    worker.start()
    worker.join(TIMEOUT_SECONDS)
    if worker.is_alive():
        raise DriveNotReady(path)
    error = box.get("error")
    if isinstance(error, OSError) and _not_ready(error):
        raise DriveNotReady(path) from None
    if error is not None:
        raise error
    return box["value"]
