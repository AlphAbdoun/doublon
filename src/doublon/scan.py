"""Walk folders and analyse every photo, in parallel and with a cache."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from doublon.cache import HashCache
from doublon.hashing import dhash, file_digest, phash
from doublon.photo import Photo

IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"})
_ROTATED = {5, 6, 7, 8}
_ORIENTATION_TAG = 274

Image.MAX_IMAGE_PIXELS = 300_000_000


@dataclass
class ScanResult:
    photos: list[Photo] = field(default_factory=list)
    errors: list[tuple[Path, str]] = field(default_factory=list)
    from_cache: int = 0
    cancelled: bool = False


def iter_image_files(roots: Iterable[Path]) -> Iterator[Path]:
    """Image files under the roots, each once, skipping hidden folders and not following links."""
    seen: set[Path] = set()
    for root in roots:
        root = Path(root).expanduser()
        if root.is_file():
            candidates: Iterable[Path] = [root]
        else:
            candidates = _walk(root)
        for path in candidates:
            if path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            resolved = path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                yield resolved


def _walk(root: Path) -> Iterator[Path]:
    for directory, folders, files in os.walk(root):
        folders[:] = sorted(f for f in folders if not f.startswith("."))
        for name in sorted(files):
            if not name.startswith("."):
                yield Path(directory) / name


def analyse(path: Path) -> Photo:
    stat = path.stat()
    with Image.open(path) as image:
        width, height = image.size
        if image.getexif().get(_ORIENTATION_TAG) in _ROTATED:
            width, height = height, width
        # draft() lets JPEG decode at a fraction of full size; the hashes only need 32x32.
        image.draft("RGB", (256, 256))
        upright = ImageOps.exif_transpose(image) or image
        return Photo(
            path=path,
            size=stat.st_size,
            mtime=stat.st_mtime_ns / 1e9,
            width=width,
            height=height,
            digest=file_digest(path),
            dhash=dhash(upright),
            phash=phash(upright),
        )


def scan(
    roots: Iterable[Path],
    *,
    cache: HashCache | None = None,
    workers: int | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> ScanResult:
    files = list(iter_image_files(roots))
    result = ScanResult()
    todo: list[tuple[Path, int]] = []
    for path in files:
        try:
            stat = path.stat()
        except OSError as error:
            result.errors.append((path, error.strerror or str(error)))
            continue
        hit = cache.get(path, stat.st_size, stat.st_mtime_ns) if cache else None
        if hit is not None:
            result.photos.append(hit)
            result.from_cache += 1
        else:
            todo.append((path, stat.st_mtime_ns))

    done = len(files) - len(todo)
    if progress:
        progress(done, len(files))

    with ThreadPoolExecutor(max_workers=workers or min(8, (os.cpu_count() or 2))) as pool:
        futures = [(path, mtime_ns, pool.submit(analyse, path)) for path, mtime_ns in todo]
        for path, mtime_ns, future in futures:
            if cancelled and cancelled():
                result.cancelled = True
                for _, _, pending in futures:
                    pending.cancel()
                break
            try:
                photo = future.result()
            except (OSError, UnidentifiedImageError, ValueError, Image.DecompressionBombError) as error:
                result.errors.append((path, str(error) or type(error).__name__))
            else:
                result.photos.append(photo)
                if cache:
                    cache.put(photo, mtime_ns)
            done += 1
            if progress:
                progress(done, len(files))
    if cache:
        cache.commit()
    return result
