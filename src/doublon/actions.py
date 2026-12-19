"""Moving extras out of the way. Nothing is ever deleted outright."""

from __future__ import annotations

import csv
import shutil
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

from send2trash import send2trash

from doublon.grouping import Group


@dataclass
class MoveResult:
    moved: list[tuple[Path, Path | None]] = field(default_factory=list)
    errors: list[tuple[Path, str]] = field(default_factory=list)


def free_destination(target: Path) -> Path:
    if not target.exists():
        return target
    n = 2
    while True:
        candidate = target.with_name(f"{target.stem} ({n}){target.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def _relative_to_roots(path: Path, roots: Sequence[Path]) -> Path:
    for root in sorted((Path(r).resolve() for r in roots), key=lambda r: len(r.parts), reverse=True):
        if path.is_relative_to(root):
            return Path(root.name) / path.relative_to(root)
    return Path(path.name)


def move_to_folder(paths: Iterable[Path], target_dir: Path, roots: Sequence[Path] = ()) -> MoveResult:
    """Keeps each file's place under its scanned folder, so it is easy to put back."""
    result = MoveResult()
    target_dir = Path(target_dir).resolve()
    for path in paths:
        try:
            if path.resolve().is_relative_to(target_dir):
                raise ValueError("already in the target folder")
            destination = free_destination(target_dir / _relative_to_roots(path, roots))
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(destination))
        except (OSError, ValueError) as error:
            result.errors.append((path, str(error)))
        else:
            result.moved.append((path, destination))
    return result


def move_to_trash(paths: Iterable[Path]) -> MoveResult:
    result = MoveResult()
    for path in paths:
        try:
            send2trash(str(path))
        except OSError as error:
            result.errors.append((path, str(error)))
        else:
            result.moved.append((path, None))
    return result


def write_report(groups: Sequence[Group], out: TextIO) -> None:
    writer = csv.writer(out)
    writer.writerow(["group", "kind", "role", "path", "width", "height", "bytes"])
    for number, group in enumerate(groups, start=1):
        for photo in group.photos:
            role = "keep" if photo is group.keeper else "extra"
            writer.writerow([number, group.kind, role, photo.path, photo.width, photo.height, photo.size])


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("o", "Ko", "Mo", "Go"):
        if value < 1024 or unit == "Go":
            text = f"{value:.0f}" if unit == "o" else f"{value:.1f}"
            return f"{text.replace('.', ',')} {unit}"
        value /= 1024
    raise AssertionError
