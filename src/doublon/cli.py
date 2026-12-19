"""Command line scan: prints the groups, or writes them as CSV."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from doublon.actions import human_size, write_report
from doublon.cache import HashCache, default_cache_path
from doublon.grouping import PRESETS, find_groups
from doublon.scan import scan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="doublon-scan", description="Find duplicate and similar photos.")
    parser.add_argument("folders", nargs="+", type=Path)
    parser.add_argument("--match", choices=[*PRESETS, "exact"], default="normal", help="how close is a copy")
    parser.add_argument("--csv", type=Path, help="write the groups to this CSV file")
    parser.add_argument("--no-cache", action="store_true", help="hash every file again")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    missing = [f for f in args.folders if not f.exists()]
    if missing:
        print(f"Not found: {', '.join(map(str, missing))}", file=sys.stderr)
        return 2

    cache = None if args.no_cache else HashCache(default_cache_path())
    try:
        result = scan(args.folders, cache=cache)
    finally:
        if cache:
            cache.close()
    groups = find_groups(result.photos, None if args.match == "exact" else PRESETS[args.match])

    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8") as out:
            write_report(groups, out)
    else:
        for number, group in enumerate(groups, start=1):
            print(f"[{number}] {group.kind}, {human_size(group.reclaimable)} to free")
            for photo in group.photos:
                mark = "keep " if photo is group.keeper else "extra"
                print(f"  {mark} {photo.width}x{photo.height} {human_size(photo.size):>9}  {photo.path}")

    extras = sum(len(g.extras) for g in groups)
    freed = human_size(sum(g.reclaimable for g in groups))
    print(f"{len(result.photos)} photos, {len(groups)} groups, {extras} extras, {freed} to free", file=sys.stderr)
    for path, reason in result.errors:
        print(f"skipped {path}: {reason}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
