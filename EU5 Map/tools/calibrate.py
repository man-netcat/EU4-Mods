#!/usr/bin/env python3
"""Refit the EU5 locations.png -> EU4 provinces.bmp calibration used by build_map.py.

Anchors are clean 1:1 name matches (one EU5 location per EU4 province) from the
1337 Start Date mod's loc2prov table, compared by raster centroid. Prints the
X_SCALE / X_OFFSET / Y_COEF constants to paste into build_map.py.

    python3 tools/calibrate.py [--eu5 DIR] [--eu4 DIR] [--loc2prov FILE]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

import build_map as bm

DEFAULT_L2P = Path("/home/rick/Paradox/Documents/Europa Universalis IV/mod/1337 Start Date/tools/data/loc2prov.json")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eu5", type=Path, default=bm.DEFAULT_EU5)
    ap.add_argument("--eu4", type=Path, default=bm.DEFAULT_EU4)
    ap.add_argument("--loc2prov", type=Path, default=DEFAULT_L2P)
    args = ap.parse_args()

    colours = bm.eu5_locations(args.eu5)
    names, grid5 = bm.loc_grid(args.eu5, colours)
    loc_index = {name: i + 1 for i, name in enumerate(names)}
    cx5, cy5, count5 = bm.centroids(grid5, len(names))
    del grid5

    rgb, prov_name, code_to_id = bm.eu4_definition(args.eu4)
    bmp = np.asarray(bm.Image.open(args.eu4 / "map/provinces.bmp").convert("RGB"))
    prov4 = bm.id_grid(bmp, code_to_id, 5000)
    cx4, cy4, count4 = bm.centroids(prov4.astype(np.uint16), prov4.max() + 1)

    l2p = json.loads(args.loc2prov.read_text())
    pools = {}
    for pid, entry in l2p.items():
        pools.setdefault(tuple(sorted(entry["locations"])), []).append(int(pid))

    xs = []
    for pid, entry in l2p.items():
        if len(pools[tuple(sorted(entry["locations"]))]) > 1:
            continue
        ids = [loc_index[n] for n in entry["locations"] if n in loc_index and count5[loc_index[n]] > 0]
        pid = int(pid)
        if len(ids) != 1 or count4[pid] <= 0 or entry["tier"] not in ("key/display", "alias", "node"):
            continue
        xs.append((cx4[pid], cy4[pid], cx5[ids[0]], cy5[ids[0]]))
    a = np.array(xs)
    print(f"anchors: {len(a)}  (eu4 y {a[:, 1].min():.0f}..{a[:, 1].max():.0f}, "
          f"eu5 y {a[:, 3].min():.0f}..{a[:, 3].max():.0f})")

    A = np.vstack([a[:, 0], np.ones(len(a))]).T
    keep = np.ones(len(a), dtype=bool)
    for _ in range(8):
        sol, *_ = np.linalg.lstsq(A[keep], a[keep, 2], rcond=None)
        r = a[:, 2] - A @ sol
        keep = np.abs(r) < 2.2 * np.std(r[keep])
    print(f"X_SCALE = {sol[0]:.8f}\nX_OFFSET = {sol[1]:.8f}  (n={keep.sum()}, x resid std {np.std(r[keep]):.2f} px)")

    keep = np.ones(len(a), dtype=bool)
    for _ in range(8):
        cf = np.polyfit(a[keep, 1], a[keep, 3], 3)
        r = a[:, 3] - np.polyval(cf, a[:, 1])
        keep = np.abs(r) < 2.2 * np.std(r[keep])
    print("Y_COEF =", [float(x) for x in cf])
    print(f"        (n={keep.sum()}, y resid std {np.std(r[keep]):.2f} px)")

    ys = np.arange(2048, dtype=np.float64)
    print(f"check: EU4 equator y=960 -> EU5 y={np.polyval(cf, 960):.1f} (EU5 default.map equator_y = 3340)")
    print(f"       monotonic over 0..2047: {bool(np.all(np.diff(np.polyval(cf, ys)) > 0))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
