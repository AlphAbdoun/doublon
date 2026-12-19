from __future__ import annotations

import io

from PIL import Image, ImageEnhance

from conftest import scene
from doublon.hashing import dhash, file_digest, hamming, phash


def recompress(image: Image.Image, quality: int) -> Image.Image:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=quality)
    buffer.seek(0)
    return Image.open(buffer).convert("RGB")


def test_hashes_are_64_bit():
    image = scene(1)
    assert 0 <= dhash(image) < 2**64
    assert 0 <= phash(image) < 2**64


def test_edited_copies_stay_close():
    original = scene(7)
    variants = [
        original.resize((320, 240)),
        recompress(original, 40),
        ImageEnhance.Brightness(original).enhance(1.15),
        original.crop((8, 6, 632, 474)),
    ]
    for variant in variants:
        assert hamming(phash(original), phash(variant)) <= 10
        assert hamming(dhash(original), dhash(variant)) <= 12


def test_different_scenes_are_far_apart():
    hashes = [phash(scene(seed)) for seed in range(20)]
    distances = [hamming(a, b) for i, a in enumerate(hashes) for b in hashes[i + 1 :]]
    assert min(distances) > 12


def test_hamming():
    assert hamming(0b1011, 0b0001) == 2
    assert hamming(2**64 - 1, 0) == 64


def test_file_digest_matches_bytes_not_names(tmp_path):
    a, b, c = tmp_path / "a.bin", tmp_path / "b.bin", tmp_path / "c.bin"
    a.write_bytes(b"x" * 3_000_000)
    b.write_bytes(b"x" * 3_000_000)
    c.write_bytes(b"x" * 2_999_999 + b"y")
    assert file_digest(a, chunk_size=4096) == file_digest(b) != file_digest(c)
