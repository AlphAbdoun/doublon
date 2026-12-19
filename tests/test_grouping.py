from __future__ import annotations

from pathlib import Path

from doublon.grouping import PRESETS, find_groups
from doublon.photo import Photo


def photo(name: str, *, digest: str, phash: int, dhash: int | None = None, w=100, h=100, size=1000, mtime=0.0):
    return Photo(Path(name), size, mtime, w, h, digest, phash if dhash is None else dhash, phash)


def test_exact_copies_keep_the_oldest():
    a = photo("b/copy.jpg", digest="x", phash=1, mtime=20)
    b = photo("a/orig.jpg", digest="x", phash=1, mtime=10)
    c = photo("other.jpg", digest="y", phash=2**63)
    [group] = find_groups([a, b, c], None)
    assert group.kind == "exact"
    assert group.keeper is b
    assert group.extras == [a]
    assert group.reclaimable == 1000


def test_similar_photos_keep_the_largest():
    small = photo("small.jpg", digest="s", phash=0b1111, w=320, h=240, size=40_000)
    big = photo("big.jpg", digest="b", phash=0b0111, w=4000, h=3000, size=3_000_000)
    other = photo("far.jpg", digest="f", phash=2**64 - 1)
    [group] = find_groups([small, big, other], PRESETS["normal"])
    assert group.kind == "similar"
    assert group.keeper is big
    assert group.extras == [small]


def test_both_hashes_must_agree():
    a = photo("a.jpg", digest="a", phash=0, dhash=0)
    b = photo("b.jpg", digest="b", phash=1, dhash=2**64 - 1)
    assert find_groups([a, b], PRESETS["normal"]) == []


def test_exact_copies_join_their_similar_group():
    a = photo("a.jpg", digest="a", phash=0, w=200, h=200)
    a_copy = photo("a copy.jpg", digest="a", phash=0, w=200, h=200)
    b = photo("b.jpg", digest="b", phash=0b11, w=100, h=100)
    [group] = find_groups([a, a_copy, b], PRESETS["normal"])
    assert group.kind == "similar"
    assert {p.path.name for p in group.photos} == {"a.jpg", "a copy.jpg", "b.jpg"}
    assert group.keeper.path.name == "a.jpg"


def test_chains_are_joined():
    a = photo("a.jpg", digest="a", phash=0)
    b = photo("b.jpg", digest="b", phash=(1 << 8) - 1)
    c = photo("c.jpg", digest="c", phash=(1 << 16) - 1)
    [group] = find_groups([a, b, c], PRESETS["normal"])
    assert len(group.photos) == 3


def test_groups_sorted_by_space_to_reclaim():
    groups = find_groups(
        [
            photo("s1", digest="s", phash=0, size=10),
            photo("s2", digest="s", phash=0, size=10),
            photo("l1", digest="l", phash=2**64 - 1, size=900),
            photo("l2", digest="l", phash=2**64 - 1, size=900),
        ],
        PRESETS["strict"],
    )
    assert [g.reclaimable for g in groups] == [900, 10]
