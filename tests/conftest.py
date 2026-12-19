from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw


def scene(seed: int, size: tuple[int, int] = (640, 480)) -> Image.Image:
    """A photo-like test image: a sky gradient, a sun and a few hills, all driven by the seed."""
    rng = np.random.default_rng(seed)
    w, h = size
    top, bottom = rng.integers(40, 255, 3), rng.integers(0, 200, 3)
    t = np.linspace(0, 1, h)[:, None, None]
    sky = (top * (1 - t) + bottom * t).repeat(w, axis=1).astype(np.uint8)
    image = Image.fromarray(sky, "RGB")
    draw = ImageDraw.Draw(image)
    cx, cy, r = rng.integers(w // 6, 5 * w // 6), rng.integers(h // 8, h // 2), rng.integers(h // 12, h // 5)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=tuple(int(v) for v in rng.integers(150, 255, 3)))
    for _ in range(3):
        base = rng.integers(h // 2, h)
        points = [(0, h)] + [(x, int(base - rng.integers(0, h // 3))) for x in range(0, w + 80, 80)] + [(w, h)]
        draw.polygon(points, fill=tuple(int(v) for v in rng.integers(0, 160, 3)))
    return image


@pytest.fixture
def make_photo(tmp_path: Path):
    def _make(name: str, image: Image.Image, **save_args) -> Path:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, **save_args)
        return path

    return _make
