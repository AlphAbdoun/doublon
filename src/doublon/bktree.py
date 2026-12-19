"""BK-tree over 64-bit hashes, for radius queries in Hamming space."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Generic, TypeVar

from doublon.hashing import hamming

T = TypeVar("T")


@dataclass
class _Node(Generic[T]):
    key: int
    items: list[T]
    children: dict[int, _Node[T]] = field(default_factory=dict)


class BKTree(Generic[T]):
    """Each child sits at its exact distance from the parent, so a query can skip every branch
    whose distance falls outside [d - radius, d + radius] by the triangle inequality."""

    def __init__(self) -> None:
        self._root: _Node[T] | None = None
        self._size = 0

    def __len__(self) -> int:
        return self._size

    def add(self, key: int, item: T) -> None:
        self._size += 1
        if self._root is None:
            self._root = _Node(key, [item])
            return
        node = self._root
        while True:
            distance = hamming(key, node.key)
            if distance == 0:
                node.items.append(item)
                return
            child = node.children.get(distance)
            if child is None:
                node.children[distance] = _Node(key, [item])
                return
            node = child

    def query(self, key: int, radius: int) -> Iterator[tuple[int, T]]:
        if self._root is None:
            return
        stack = [self._root]
        while stack:
            node = stack.pop()
            distance = hamming(key, node.key)
            if distance <= radius:
                for item in node.items:
                    yield distance, item
            low, high = distance - radius, distance + radius
            stack.extend(child for d, child in node.children.items() if low <= d <= high)
