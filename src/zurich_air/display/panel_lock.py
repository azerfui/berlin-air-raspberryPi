"""An exclusive lock on the e-paper panel, so that two processes never drive it at once.

The service and ``zurich-air panel-test`` both take it. The file lives in ``/run/lock``
(not ``/tmp``: the service has a private ``/tmp``), and the kernel drops the lock when the
process ends, however it ends.
"""

from __future__ import annotations

import fcntl
import os
import tempfile
from pathlib import Path

LOCK_NAME = "zurich-air-panel.lock"
RUN_LOCK = Path("/run/lock")


class PanelInUseError(RuntimeError):
    """Another process holds the panel."""


def default_lock_path() -> Path:
    """``/run/lock/zurich-air-panel.lock``; the temporary directory where there is none."""
    base = RUN_LOCK if RUN_LOCK.is_dir() and os.access(RUN_LOCK, os.W_OK) else None
    return (base or Path(tempfile.gettempdir())) / LOCK_NAME


class PanelLock:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_lock_path()
        self._fd: int | None = None

    def acquire(self) -> None:
        """Take the lock, or raise :class:`PanelInUseError` saying who may hold it."""
        if self._fd is not None:
            return
        try:
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o666)
        except OSError as exc:
            raise PanelInUseError(
                f"cannot open the panel lock {self.path} ({exc.strerror}); it is "
                f"{_owner(self.path)}: remove it with sudo rm {self.path}, or run as that user"
            ) from exc
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            holder = _holder(fd)
            os.close(fd)
            raise PanelInUseError(
                f"the panel is in use by another process{holder}: stop it first "
                "(for the service: sudo systemctl stop zurich-air)"
            ) from None
        except BaseException:
            os.close(fd)
            raise
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode())
        self._fd = fd

    def release(self) -> None:
        if self._fd is not None:
            os.close(self._fd)  # closing drops the flock
            self._fd = None

    def __enter__(self) -> PanelLock:
        self.acquire()
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()


def _holder(fd: int) -> str:
    try:
        pid = os.pread(fd, 32, 0).decode().strip()
    except OSError:
        return ""
    return f" (pid {pid})" if pid.isdigit() else ""


def _owner(path: Path) -> str:
    try:
        uid = path.stat().st_uid
    except OSError:
        return "not accessible"
    try:
        import pwd

        return f"owned by {pwd.getpwuid(uid).pw_name}"
    except (ImportError, KeyError):
        return f"owned by uid {uid}"
