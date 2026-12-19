from __future__ import annotations

import random

from doublon.bktree import BKTree
from doublon.hashing import hamming


def test_query_matches_brute_force():
    rng = random.Random(3)
    keys = [rng.getrandbits(64) for _ in range(400)]
    keys += [k ^ (1 << rng.randrange(64)) for k in keys[:100]]
    tree: BKTree[int] = BKTree()
    for i, key in enumerate(keys):
        tree.add(key, i)
    assert len(tree) == len(keys)
    for probe in keys[:50] + [rng.getrandbits(64) for _ in range(20)]:
        for radius in (0, 3, 12, 24):
            expected = sorted(i for i, k in enumerate(keys) if hamming(probe, k) <= radius)
            assert sorted(i for _, i in tree.query(probe, radius)) == expected


def test_equal_keys_share_a_node():
    tree: BKTree[str] = BKTree()
    tree.add(5, "a")
    tree.add(5, "b")
    assert sorted(item for _, item in tree.query(5, 0)) == ["a", "b"]


def test_empty_tree():
    assert list(BKTree().query(0, 64)) == []
