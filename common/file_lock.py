"""A lock that also holds between processes: the app and the m03 endpoint write the same files.
The operating system releases it when a process ends, so a crash leaves nothing to clean up."""
import sys
import time
from contextlib import contextmanager
from pathlib import Path

if sys.platform == "win32":
    import msvcrt

    def _try_lock(fh) -> None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock(fh) -> None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _try_lock(fh) -> None:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(fh) -> None:
        fcntl.flock(fh, fcntl.LOCK_UN)

WAIT_SECONDS = 10.0


class QueueBusyError(ValueError):
    """Another process or thread held the lock for too long. Nothing was written."""


@contextmanager
def locked(path: Path):
    """Hold the lock file `path`. Not reentrant: do not nest."""
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + WAIT_SECONDS
    with path.open("a+b") as fh:
        while True:
            try:
                _try_lock(fh)
                break
            except OSError as e:
                if time.monotonic() >= deadline:
                    raise QueueBusyError("The approval queue is busy. Nothing was saved: try again.") from e
                time.sleep(0.02)
        try:
            yield
        finally:
            _unlock(fh)
