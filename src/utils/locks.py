"""File locks shared by processes in one checkout."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from portalocker import LockFlags, lock

from src.paths import CHARACTER_LOCK_PATH


@contextmanager
def file_lock(path: Path, *, exclusive: bool = True) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        lock(stream, LockFlags.EXCLUSIVE if exclusive else LockFlags.SHARED)
        yield


def character_activity(*, exclusive: bool = False):
    return file_lock(CHARACTER_LOCK_PATH, exclusive=exclusive)
