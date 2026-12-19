"""SQLite cache of hashes, keyed on path, size and modification time."""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

from doublon.photo import Photo

_SCHEMA = """
CREATE TABLE IF NOT EXISTS photos (
    path TEXT PRIMARY KEY,
    size INTEGER NOT NULL,
    mtime_ns INTEGER NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    digest TEXT NOT NULL,
    dhash BLOB NOT NULL,
    phash BLOB NOT NULL
)
"""


def default_cache_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "doublon" / "hashes.sqlite"


# SQLite integers are signed 64-bit, so the unsigned hashes are stored as 8 raw bytes.
def _to_blob(value: int) -> bytes:
    return value.to_bytes(8, "big")


def _from_blob(blob: bytes) -> int:
    return int.from_bytes(blob, "big")


class HashCache:
    def __init__(self, path: Path | str = ":memory:") -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path))
        self._db.execute(_SCHEMA)

    def get(self, path: Path, size: int, mtime_ns: int) -> Photo | None:
        row = self._db.execute(
            "SELECT width, height, digest, dhash, phash FROM photos WHERE path = ? AND size = ? AND mtime_ns = ?",
            (str(path), size, mtime_ns),
        ).fetchone()
        if row is None:
            return None
        width, height, digest, dh, ph = row
        return Photo(path, size, mtime_ns / 1e9, width, height, digest, _from_blob(dh), _from_blob(ph))

    def put(self, photo: Photo, mtime_ns: int) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO photos VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                str(photo.path),
                photo.size,
                mtime_ns,
                photo.width,
                photo.height,
                photo.digest,
                _to_blob(photo.dhash),
                _to_blob(photo.phash),
            ),
        )

    def forget(self, paths: list[Path]) -> None:
        self._db.executemany("DELETE FROM photos WHERE path = ?", [(str(p),) for p in paths])
        self.commit()

    def commit(self) -> None:
        self._db.commit()

    def close(self) -> None:
        self._db.commit()
        self._db.close()
