# Doublon

A desktop app that finds duplicate photos, including the copies that are not byte-identical: the WhatsApp version of a holiday photo, a resized export, a slightly cropped or brightened edit. It picks the best copy of each group to keep and moves the rest to the trash or to a folder of your choice. Nothing is deleted outright.

![A group of three near-identical photos with the best one marked to keep](docs/screenshots/similar.png)

## Features

- Scan any number of folders, by button or drag and drop. Hidden folders are skipped and links are not followed.
- Exact copies are found by content hash (BLAKE2b), near copies by perceptual hashes, with three levels of closeness.
- In each group the best copy is kept: most pixels, then the least compressed file, then the oldest.
- Choose another copy to keep in one click, untick anything you want to leave alone.
- Extras go to the system trash, or to a folder that mirrors where they came from.
- CSV report of every group, and a command line scan for scripts.
- Rescans are fast: hashes are cached in SQLite and reused while a file's size and modification time stay the same.
- JPEG files are decoded at reduced size for hashing, and photos are hashed in parallel.

## How matching works

Each photo gets two 64-bit perceptual hashes after its EXIF rotation is applied:

- **dHash**: the photo shrunk to 9×8 grey pixels, one bit per pair of neighbours (is the right one brighter).
- **pHash**: the photo shrunk to 32×32, a 2D DCT, then the 8×8 lowest frequencies compared to their median.

Two photos match when both hashes are within the chosen Hamming distance. Requiring both keeps false matches rare: dHash follows edges, pHash follows overall structure, and unrelated photos seldom fool both at once.

Comparing every pair would be quadratic, so the pHashes go into a BK-tree. Each child sits at its exact distance from its parent, and by the triangle inequality a query only visits branches whose distance is within the radius of the probe's distance. Matches are joined with union-find, and byte-identical files are folded into their group first.

| Closeness | pHash | dHash |
|---|---|---|
| Très proches | ≤ 6 | ≤ 8 |
| Proches (default) | ≤ 10 | ≤ 12 |
| Larges | ≤ 14 | ≤ 16 |

## Install and run

```bash
pip install -e .
doublon
```

Command line:

```bash
doublon-scan ~/Pictures ~/Downloads --match normal --csv doublons.csv
```

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check src tests
```

Tests build their own photo-like images, so no sample files are needed. CI runs them on Linux, Windows and macOS.

## Stack

Python 3.10+, PySide6 (Qt 6), Pillow, NumPy, SQLite, Send2Trash.

## License

MIT
