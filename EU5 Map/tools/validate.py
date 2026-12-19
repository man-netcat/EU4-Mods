#!/usr/bin/env python3
"""Check the generated map files against EU4's requirements.

    python3 tools/validate.py [--eu4 DIR]

Exit status is non-zero if any check fails.
"""
from __future__ import annotations

import argparse
import csv
import re
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

import build_map as bm

WIDTH, HEIGHT = 5632, 2048
problems: list[str] = []
notes: list[str] = []


def check(cond: bool, message: str) -> None:
    if not cond:
        problems.append(message)


def bmp_info(path: Path):
    with open(path, "rb") as fh:
        head = fh.read(54)
    return struct.unpack("<ii", head[18:26]), struct.unpack("<H", head[28:30])[0]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eu4", type=Path, default=bm.DEFAULT_EU4)
    args = ap.parse_args()
    mod = bm.ROOT
    eu4 = args.eu4

    rgb, prov_name, code_to_id = bm.eu4_definition(eu4)
    sea_ids, lake_ids, random_ids = bm.eu4_water_ids(eu4)
    water_ids = sea_ids | lake_ids

    # --- provinces.bmp
    size, bpp = bmp_info(mod / "map/provinces.bmp")
    check(size == (WIDTH, HEIGHT), f"provinces.bmp is {size}, expected {(WIDTH, HEIGHT)}")
    check(bpp == 24, f"provinces.bmp is {bpp}-bit, expected 24")
    img = np.asarray(Image.open(mod / "map/provinces.bmp").convert("RGB"))
    paint = bm.id_grid(img, code_to_id, 5000)
    have = np.bincount(paint.reshape(-1), minlength=5000)
    vanilla = bm.id_grid(np.asarray(Image.open(eu4 / "map/provinces.bmp").convert("RGB")), code_to_id, 5000)
    vanilla_ids = set(np.unique(vanilla).tolist()) - {0}
    new_ids = set(np.unique(paint).tolist()) - {0}
    check(new_ids == vanilla_ids,
          f"province set differs: missing {sorted(vanilla_ids - new_ids)[:10]}, extra {sorted(new_ids - vanilla_ids)[:10]}")
    thin = [int(p) for p in new_ids if have[p] < bm.MIN_PIXELS]
    check(not thin, f"provinces below {bm.MIN_PIXELS} px: {thin[:10]}")
    notes.append(f"{len(new_ids)} provinces, {int(have[list(new_ids)].sum())} px, min {int(have[list(new_ids)].min())} px")

    # --- land/water sanity
    is_water = np.isin(paint, list(water_ids))
    was_water = np.isin(vanilla, list(water_ids))
    flipped = int((is_water != was_water).sum())
    notes.append(f"pixels whose land/water class differs from vanilla: {flipped} ({flipped / paint.size:.2%})")
    check(not np.any((paint == 0)), "bitmap contains colour 0 (no province)")

    # --- heightmap / terrain
    for name, bit in (("heightmap.bmp", 8), ("terrain.bmp", 8), ("provinces.bmp", 24)):
        size, bpp = bmp_info(mod / "map" / name)
        check(size == (WIDTH, HEIGHT), f"{name} is {size}, expected {(WIDTH, HEIGHT)}")
        check(bpp == bit, f"{name} is {bpp}-bit, expected {bit}")
        check((mod / "map" / name).stat().st_size == (eu4 / "map" / name).stat().st_size,
              f"{name} size differs from the vanilla file")
    height = np.asarray(Image.open(mod / "map/heightmap.bmp"))
    check(height.shape == (HEIGHT, WIDTH), f"heightmap shape {height.shape}")
    lo, hi = int(height[is_water].max()), int(height[~is_water].min())
    check(lo <= bm.WATER_TERRAIN_MAX, f"water pixel has height {lo} > {bm.WATER_TERRAIN_MAX}")
    check(hi >= bm.LAND_TERRAIN_MIN, f"land pixel has height {hi} < {bm.LAND_TERRAIN_MIN}")
    terr = np.asarray(Image.open(mod / "map/terrain.bmp"))
    check(terr.shape == (HEIGHT, WIDTH), f"terrain shape {terr.shape}")
    terr_pal = Image.open(mod / "map/terrain.bmp").getpalette() or []
    check(len(terr_pal) >= 3 * 255, "terrain.bmp palette is truncated")
    check(int(terr.max()) < 255, f"terrain.bmp uses palette index {int(terr.max())}, which vanilla has no colour for")

    # --- positions.txt
    blocks = bm.vanilla_position_blocks(mod / "map/positions.txt")
    check(new_ids <= set(blocks), f"positions.txt misses {len(new_ids - set(blocks))} painted provinces")
    check(all(1 <= i <= max(rgb) for i in blocks), "positions.txt has out-of-range province ids")
    count = 0
    for pid in sorted(new_ids):
        coords = np.array([float(x) for x in re.findall(r"(-?\d+\.\d+)", blocks[pid])])
        check(len(coords) % 2 == 0, f"odd coordinate count for province {pid}")
        xs, ys = coords[0::2], coords[1::2]
        check(0 <= xs.min() and xs.max() <= WIDTH, f"province {pid} positions x out of range: {xs.min()}..{xs.max()}")
        check(0 <= ys.min() and ys.max() <= HEIGHT, f"province {pid} positions y out of range: {ys.min()}..{ys.max()}")
        count += len(xs)
    notes.append(f"positions: {len(blocks)} provinces, {count} generated points")

    # --- adjacencies.csv
    rows = list(csv.reader(open(mod / "map/adjacencies.csv", encoding="latin-1"), delimiter=";"))[1:]
    seen = set()
    for row in rows:
        if len(row) < 4 or not row[0]:
            problems.append(f"malformed adjacency row: {row}")
            continue
        a, b, kind, through = int(row[0]), int(row[1]), row[2], int(row[3])
        check(a in new_ids and b in new_ids, f"adjacency {a}-{b} uses a province without pixels")
        check(a not in water_ids and b not in water_ids, f"adjacency {a}-{b} starts on water")
        check(through in water_ids, f"adjacency {a}-{b} uses non-water through-province {through}")
        check((a, b) not in seen, f"duplicate adjacency {a}-{b}")
        seen.add((a, b))
    notes.append(f"adjacencies: {len(rows)} straits")

    print("\n".join("  " + n for n in notes))
    if problems:
        print("\nFAILED:")
        for p in problems:
            print("  -", p)
        return 1
    print("\nALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
