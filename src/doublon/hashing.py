"""Perceptual and content hashes for photos."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

HASH_BITS = 64
_RESAMPLE = Image.Resampling.LANCZOS


def _pack(bits: np.ndarray) -> int:
    return int.from_bytes(np.packbits(bits.ravel().astype(np.uint8)).tobytes(), "big")


def dhash(image: Image.Image) -> int:
    """Difference hash: does brightness rise from one column to the next on a 9x8 thumbnail."""
    small = np.asarray(image.convert("L").resize((9, 8), _RESAMPLE), dtype=np.int16)
    return _pack(small[:, 1:] > small[:, :-1])


@lru_cache(maxsize=4)
def _dct_matrix(n: int) -> np.ndarray:
    k = np.arange(n)[:, None]
    i = np.arange(n)[None, :]
    matrix = np.cos(np.pi * (2 * i + 1) * k / (2 * n)) * np.sqrt(2 / n)
    matrix[0] /= np.sqrt(2)
    return matrix


def phash(image: Image.Image) -> int:
    """DCT hash: the 8x8 lowest frequencies of a 32x32 thumbnail compared to their median.

    The DC term is left out of the median because it only carries overall brightness.
    """
    small = np.asarray(image.convert("L").resize((32, 32), _RESAMPLE), dtype=np.float64)
    dct = _dct_matrix(32)
    low = (dct @ small @ dct.T)[:8, :8]
    return _pack(low > np.median(low.ravel()[1:]))


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def file_digest(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.blake2b(digest_size=16)
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()
