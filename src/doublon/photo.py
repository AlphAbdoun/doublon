from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Photo:
    path: Path
    size: int
    mtime: float
    width: int
    height: int
    digest: str
    dhash: int
    phash: int

    @property
    def pixels(self) -> int:
        return self.width * self.height
