"""The names people saved, and how many replies went out in the last hour."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

HOUR_S = 3600.0


def _write(file: Path, content: Any) -> None:
    """Whole or not at all, readable by this user only."""
    new = file.with_name(f"{file.name}.new")
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as out:
        out.write(json.dumps(content, ensure_ascii=False, indent=1).encode())
        out.flush()
        os.fsync(out.fileno())
    os.replace(new, file)


@contextlib.contextmanager
def _locked(folder: Path) -> Iterator[None]:
    """One change at a time: the bot and the command on the system share the file."""
    with open(os.open(folder / "lock", os.O_RDWR | os.O_CREAT, 0o600), "r+b") as lock:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)  # Let go when the file closes.
            yield


class Names:
    """First names by node key. Read afresh each time, as the command may have changed them."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._file = folder / "names.json"

    def all(self) -> dict[str, str]:
        with _locked(self._folder):
            return self._read()

    def save(self, key: str, name: str) -> None:
        with _locked(self._folder):
            names = self._read()
            names[key] = name
            _write(self._file, {"names": names})

    def remove(self, key: str) -> bool:
        """False if there was no such entry."""
        with _locked(self._folder):
            names = self._read()
            if key not in names:
                return False
            del names[key]
            _write(self._file, {"names": names})
            return True

    def _read(self) -> dict[str, str]:
        try:
            raw = self._file.read_bytes()
        except FileNotFoundError:
            return {}
        try:
            names = json.loads(raw)["names"]
            if not isinstance(names, dict) or not all(isinstance(n, str) for n in names.values()):
                raise ValueError("not a list of names")
        except (ValueError, KeyError, TypeError, RecursionError):
            aside = self._file.with_name(f"{self._file.name}.damaged-{time.time_ns()}")
            os.replace(self._file, aside)
            log.error("the names file is damaged; kept as %s, starting with no names", aside.name)
            return {}
        return names


class Replies:
    """When replies went out, not to whom. Kept where a restart of the system clears it."""

    def __init__(self, folder: Path, wall: Callable[[], float] = time.time) -> None:
        self._file = folder / "replies.json"
        self._wall = wall

    def start(self) -> None:
        _write(self._file, [])

    def note(self) -> None:
        _write(self._file, [*self._recent(), self._wall()])

    def last_hour(self) -> int | None:
        """None if the bot is not running."""
        try:
            return len(self._recent())
        except FileNotFoundError:
            return None

    def _recent(self) -> list[float]:
        since = self._wall() - HOUR_S
        return [at for at in json.loads(self._file.read_bytes()) if at > since]
