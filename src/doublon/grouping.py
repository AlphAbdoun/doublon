"""Turn analysed photos into groups of copies, each with one photo to keep."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

from doublon.bktree import BKTree
from doublon.hashing import hamming
from doublon.photo import Photo

Kind = Literal["exact", "similar"]


@dataclass(frozen=True, slots=True)
class Thresholds:
    phash: int
    dhash: int


PRESETS: dict[str, Thresholds] = {
    "strict": Thresholds(phash=6, dhash=8),
    "normal": Thresholds(phash=10, dhash=12),
    "loose": Thresholds(phash=14, dhash=16),
}


@dataclass(slots=True)
class Group:
    kind: Kind
    photos: list[Photo]

    @property
    def keeper(self) -> Photo:
        return self.photos[0]

    @property
    def extras(self) -> list[Photo]:
        return self.photos[1:]

    @property
    def reclaimable(self) -> int:
        return sum(p.size for p in self.extras)


def keeper_rank(photo: Photo) -> tuple:
    """Best copy first: most pixels, then the larger file (less compressed), then the oldest."""
    return (-photo.pixels, -photo.size, photo.mtime, len(str(photo.path)), str(photo.path))


def _exact_rank(photo: Photo) -> tuple:
    return (photo.mtime, len(str(photo.path)), str(photo.path))


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def find_groups(photos: Iterable[Photo], thresholds: Thresholds | None = PRESETS["normal"]) -> list[Group]:
    """Byte-identical files always group. With thresholds, visually close photos group too:
    a pair must be within both the DCT and the difference hash limits, which keeps false matches
    rare. Matches are joined transitively, so one group can hold a chain of edits."""
    by_digest: dict[str, list[Photo]] = defaultdict(list)
    for photo in photos:
        by_digest[photo.digest].append(photo)
    copies = [sorted(same, key=_exact_rank) for same in by_digest.values()]

    groups: list[Group] = []
    if thresholds is None:
        groups = [Group("exact", same) for same in copies if len(same) > 1]
    else:
        groups = _similar_groups(copies, thresholds)
    groups.sort(key=lambda g: (-g.reclaimable, -len(g.photos), str(g.keeper.path)))
    return groups


def _similar_groups(copies: Sequence[list[Photo]], thresholds: Thresholds) -> list[Group]:
    representatives = [same[0] for same in copies]
    tree: BKTree[int] = BKTree()
    for index, photo in enumerate(representatives):
        tree.add(photo.phash, index)

    links = _UnionFind(len(representatives))
    for index, photo in enumerate(representatives):
        for _, other in tree.query(photo.phash, thresholds.phash):
            if other > index and hamming(photo.dhash, representatives[other].dhash) <= thresholds.dhash:
                links.union(index, other)

    members: dict[int, list[int]] = defaultdict(list)
    for index in range(len(representatives)):
        members[links.find(index)].append(index)

    groups: list[Group] = []
    for indices in members.values():
        if len(indices) == 1:
            same = copies[indices[0]]
            if len(same) > 1:
                groups.append(Group("exact", same))
            continue
        everyone = [photo for i in indices for photo in copies[i]]
        groups.append(Group("similar", sorted(everyone, key=keeper_rank)))
    return groups
