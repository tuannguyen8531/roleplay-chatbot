"""File and per-thread locks shared by chat turns and deletion workflows."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from portalocker import LockFlags, lock

from src.paths import CHARACTER_LOCK_PATH

_thread_locks_guard = threading.Lock()
_thread_locks: dict[str, tuple[threading.RLock, int]] = {}


@contextmanager
def file_lock(path: Path, *, exclusive: bool = True) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        lock(stream, LockFlags.EXCLUSIVE if exclusive else LockFlags.SHARED)
        yield


def character_activity(*, exclusive: bool = False):
    return file_lock(CHARACTER_LOCK_PATH, exclusive=exclusive)


@contextmanager
def thread_turn_lock(thread_id: str) -> Iterator[None]:
    """Serialize chat turns, streaming, and checkpoint rollbacks for a single thread."""
    with _thread_locks_guard:
        thread_lock, ref_count = _thread_locks.get(thread_id, (threading.RLock(), 0))
        _thread_locks[thread_id] = (thread_lock, ref_count + 1)
    thread_lock.acquire()
    try:
        yield
    finally:
        thread_lock.release()
        with _thread_locks_guard:
            current_lock, current_count = _thread_locks[thread_id]
            if current_count <= 1:
                del _thread_locks[thread_id]
            else:
                _thread_locks[thread_id] = (current_lock, current_count - 1)
