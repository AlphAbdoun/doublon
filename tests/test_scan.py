from __future__ import annotations

import os

from PIL import Image

from conftest import scene
from doublon.cache import HashCache
from doublon.grouping import find_groups
from doublon.scan import analyse, iter_image_files, scan


def test_finds_images_and_skips_the_rest(tmp_path, make_photo):
    make_photo("a.jpg", scene(1))
    make_photo("sub/b.PNG", scene(2))
    make_photo(".hidden/c.jpg", scene(3))
    (tmp_path / "notes.txt").write_text("hi")
    names = sorted(p.name for p in iter_image_files([tmp_path, tmp_path / "sub"]))
    assert names == ["a.jpg", "b.PNG"]


def test_orientation_is_read_from_exif(make_photo):
    exif = Image.Exif()
    exif[274] = 6
    path = make_photo("rotated.jpg", scene(4, (400, 300)), exif=exif)
    photo = analyse(path)
    assert (photo.width, photo.height) == (300, 400)


def test_scan_end_to_end(tmp_path, make_photo):
    original = scene(10, (1200, 900))
    make_photo("holiday/IMG_001.jpg", original, quality=95)
    make_photo("whatsapp/IMG-WA0001.jpg", original.resize((800, 600)), quality=60)
    make_photo("backup/IMG_001.jpg", original, quality=95)
    make_photo("other.jpg", scene(99))
    (tmp_path / "broken.jpg").write_bytes(b"not an image")

    seen: list[tuple[int, int]] = []
    result = scan([tmp_path], progress=lambda d, t: seen.append((d, t)))
    assert len(result.photos) == 4
    assert [p.name for p, _ in result.errors] == ["broken.jpg"]
    assert seen[-1] == (5, 5)

    [group] = find_groups(result.photos)
    assert group.kind == "similar"
    assert group.keeper.path.parent.name in {"holiday", "backup"}
    assert {p.path.parent.name for p in group.extras} == {"holiday", "backup", "whatsapp"} - {
        group.keeper.path.parent.name
    }


def test_cache_skips_unchanged_files(tmp_path, make_photo):
    path = make_photo("a.jpg", scene(5))
    cache = HashCache(tmp_path / "cache" / "hashes.sqlite")
    first = scan([tmp_path], cache=cache)
    second = scan([tmp_path], cache=cache)
    assert first.from_cache == 0 and second.from_cache == 1
    assert second.photos == first.photos

    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    assert scan([tmp_path], cache=cache).from_cache == 0
    cache.close()


def test_cache_round_trips_high_bit_hashes(tmp_path):
    from doublon.photo import Photo

    cache = HashCache()
    photo = Photo(tmp_path / "x.jpg", 10, 1.0, 2, 3, "d", 2**64 - 1, 2**63)
    cache.put(photo, 1_000_000_000)
    assert cache.get(photo.path, 10, 1_000_000_000) == photo


def test_scan_can_be_cancelled(tmp_path, make_photo):
    for i in range(6):
        make_photo(f"{i}.jpg", scene(i))
    result = scan([tmp_path], cancelled=lambda: True, workers=1)
    assert result.cancelled
    assert len(result.photos) < 6
