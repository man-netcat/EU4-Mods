#!/usr/bin/env python3
"""Build the "EU5 Map" mod: redraw EU4's map with Europa Universalis V's geography.

EU4 provinces keep their IDs, names, colours and history, but each province's
shape becomes the set of EU5 locations that fall inside it. That keeps every
EU4 start-date setup (owners, capitals, cores, development, trade goods) valid
while the map itself - coastlines, islands, lakes, province borders and straits -
comes from EU5.

Usage:
    python3 tools/build_map.py [--eu5 DIR] [--eu4 DIR] [--out DIR]
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

# EU5 locations.png -> EU4 provinces.bmp calibration. Fitted by tools/calibrate.py
# against ~1400 clean 1:1 name matches from the 1337 Start Date loc2prov table;
# residual ~16 px in x, ~18 px in y, and it reproduces EU5's equator_y=3340 at
# EU4 y=960, which is an independent check (see tools/calibrate.py).
X_SCALE = 2.91387254     # EU5 x = X_SCALE * EU4 x + X_OFFSET
X_OFFSET = -483.30511062
# EU5 y = polyval(Y_COEF, EU4 y), degree 3, monotonic over EU4's full height.
Y_COEF = [-2.106780873768137e-08, 0.00018757355683317323, 3.0794819023629367, 230.70722726654125]

WATER_TERRAIN_MAX = 90   # heightmap value at/below which EU4 renders water
LAND_TERRAIN_MIN = 96    # heightmap value at/above which EU4 renders land
MIN_PIXELS = 4           # provinces thinner than this fall back to their vanilla shape

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EU4 = Path("/mnt/data/SteamLibrary/steamapps/common/Europa Universalis IV")
DEFAULT_EU5 = Path("/mnt/data/SteamLibrary/steamapps/common/Europa Universalis V/game")


def strip_comments(text: str) -> str:
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


def script_block(text: str, key: str) -> str:
    """Return the body of `key = { ... }` from Paradox script (no nesting assumed)."""
    m = re.search(r"\b" + re.escape(key) + r"\s*=\s*\{([^}]*)\}", text)
    return m.group(1) if m else ""


def eu5_locations(eu5: Path):
    """name -> (r, g, b) for every painted EU5 location."""
    path = eu5 / "in_game/map_data/named_locations/00_default.txt"
    cols = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.split("#", 1)[0].strip()
        if "=" not in line:
            continue
        name, value = (x.strip() for x in line.split("=", 1))
        n = int(value, 16)
        cols[name] = ((n >> 16) & 255, (n >> 8) & 255, n & 255)
    return cols


def eu5_classes(eu5: Path):
    text = strip_comments((eu5 / "in_game/map_data/default.map").read_text(encoding="utf-8-sig"))
    sea = set(re.findall(r"[a-z0-9_]+", script_block(text, "sea_zones")))
    lakes = set(re.findall(r"[a-z0-9_]+", script_block(text, "lakes")))
    return sea, lakes


def save_bmp_like(path: Path, pixels: np.ndarray, template: Path) -> None:
    """Write a BMP using the vanilla file's header/palette bytes.

    The game's own files use a BITMAPV4 header; reusing it byte-for-byte avoids
    depending on how tolerant EU4's loader is of other BMP variants.
    """
    tpl = template.read_bytes()
    offset = int.from_bytes(tpl[10:14], "little")
    if pixels.ndim == 3:
        data = pixels[::-1, :, ::-1].tobytes()          # top-down RGB -> bottom-up BGR
    else:
        data = pixels[::-1].tobytes()
    body = tpl[:offset] + data
    if len(body) < len(tpl):
        body += tpl[len(body):]                          # trailing padding, if any
    path.write_bytes(body)


def rgb_codes(arr: np.ndarray) -> np.ndarray:
    return (arr[:, :, 0].astype(np.uint32) << 16) | (arr[:, :, 1].astype(np.uint32) << 8) | arr[:, :, 2]


def loc_grid(eu5: Path, colours: dict[str, tuple[int, int, int]]):
    """uint16 grid of EU5 location ids at EU5 resolution (0 = unpainted)."""
    names = sorted(colours)
    index = {name: i + 1 for i, name in enumerate(names)}
    lut = np.zeros(1 << 24, dtype=np.uint16)
    for name, (r, g, b) in colours.items():
        lut[(r << 16) | (g << 8) | b] = index[name]
    img = np.asarray(Image.open(eu5 / "in_game/map_data/locations.png").convert("RGB"))
    h, w = img.shape[:2]
    grid = np.empty((h, w), dtype=np.uint16)
    for y0 in range(0, h, 256):
        grid[y0:y0 + 256] = lut[rgb_codes(img[y0:y0 + 256])]
    return names, grid


def centroids(grid: np.ndarray, n: int):
    """Pixel-count weighted centroid per id (id 0 unused)."""
    h, w = grid.shape
    count = np.zeros(n + 1, dtype=np.float64)
    sumx = np.zeros(n + 1, dtype=np.float64)
    sumy = np.zeros(n + 1, dtype=np.float64)
    xs = np.arange(w, dtype=np.float64)
    for y in range(h):
        row = grid[y]
        row_counts = np.bincount(row, minlength=n + 1)
        count += row_counts
        sumx += np.bincount(row, weights=xs, minlength=n + 1)
        sumy += row_counts * y
    safe = np.maximum(count, 1)
    return sumx / safe, sumy / safe, count


def eu4_definition(eu4: Path):
    rgb = {}
    name = {}
    code_to_id = {}
    rows = csv.reader(open(eu4 / "map/definition.csv", encoding="latin-1"), delimiter=";")
    next(rows, None)
    for row in rows:
        if not row or not row[0].isdigit():
            continue
        pid = int(row[0])
        colour = (int(row[1]), int(row[2]), int(row[3]))
        rgb[pid] = colour
        name[pid] = row[4]
        code_to_id[(colour[0] << 16) | (colour[1] << 8) | colour[2]] = pid
    return rgb, name, code_to_id


def id_grid(img: np.ndarray, code_to_id: dict[int, int], max_id: int) -> np.ndarray:
    lut = np.zeros(1 << 24, dtype=np.uint16)
    for code, pid in code_to_id.items():
        lut[code] = pid
    flat = rgb_codes(img)
    grid = lut[flat]
    del flat
    assert grid.max() < max_id
    return grid


def eu4_water_ids(eu4: Path):
    text = strip_comments((eu4 / "map/default.map").read_text(encoding="latin-1"))

    def ids(key):
        return {int(x) for x in re.findall(r"\b(\d+)\b", script_block(text, key))}

    sea = ids("sea_starts")
    lakes = ids("lakes")
    random = ids("only_used_for_random")
    return sea, lakes, random


def warp_to_eu4(loc5: np.ndarray, shape=(2048, 5632)) -> np.ndarray:
    """Inverse-sample the EU5 location grid on EU4's pixel grid."""
    h, w = shape
    out = np.empty((h, w), dtype=np.uint16)
    x5 = np.clip(np.rint(X_SCALE * np.arange(w) + X_OFFSET), 0, loc5.shape[1] - 1).astype(np.int32)
    y5 = np.clip(np.rint(np.polyval(Y_COEF, np.arange(h))), 0, loc5.shape[0] - 1).astype(np.int32)
    for y in range(h):
        out[y] = loc5[y5[y], x5]
    return out


def assign_locations(loc4, prov4, loc_class, loc_names, prov_water, prov_lake):
    """Map every EU5 location to the EU4 province that contains most of it."""
    nloc = len(loc_names)
    valid = loc4 > 0
    key = (loc4.astype(np.uint32) << 16) | prov4.astype(np.uint32)
    keys, counts = np.unique(key[valid], return_counts=True)
    loc = (keys >> 16).astype(np.int32)
    prov = (keys & 0xFFFF).astype(np.int32)
    del keys

    prov_class = np.zeros(5000, dtype=np.int8)          # 0 land, 1 sea, 2 lake
    prov_class[sorted(prov_water)] = 1
    prov_class[sorted(prov_lake)] = 2

    allowed = np.zeros((3, 3), dtype=bool)              # [loc class][prov class]
    allowed[0, 0] = True                                # land -> land
    allowed[1, 1] = True                                # sea  -> sea
    allowed[2, 2] = True                                # lake -> lake
    allowed[2, 0] = True                                # lake may fill a land province
    ok = allowed[loc_class[loc], prov_class[prov]]

    counts = counts.astype(np.int64)
    order = np.lexsort((-counts, ~ok, loc))             # allowed first, then biggest
    loc_sorted = loc[order]
    first = np.ones(len(loc_sorted), dtype=bool)
    first[1:] = loc_sorted[1:] != loc_sorted[:-1]
    best = order[first]

    assign = np.zeros(nloc + 1, dtype=np.uint16)
    assign[loc[best]] = prov[best]

    # Locations with no pixel overlap of an allowed class: fall back to their best
    # overlap of any class, then to the province under their centroid.
    missing = np.nonzero(assign == 0)[0]
    if len(missing):
        anyorder = np.lexsort((-counts, loc))
        anyloc = loc[anyorder]
        anyfirst = np.ones(len(anyloc), dtype=bool)
        anyfirst[1:] = anyloc[1:] != anyloc[:-1]
        anybest = anyorder[anyfirst]
        any_assign = np.zeros(nloc + 1, dtype=np.uint16)
        any_assign[loc[anybest]] = prov[anybest]
        assign[missing] = any_assign[missing]
    stats = dict(pairs=len(loc), missing=int((assign == 0).sum()), loc=loc, prov=prov, counts=counts)
    return assign, stats


def repair_empty_provinces(assign, loc, prov, counts, painted_ids, loc_class, sea_ids, lake_ids, passes=8):
    """Give provinces that claimed no location one from a neighbour with spares."""
    prov_class = np.zeros(5000, dtype=np.int8)
    prov_class[sorted(sea_ids)] = 1
    prov_class[sorted(lake_ids)] = 2
    allowed = np.zeros((3, 3), dtype=bool)
    allowed[0, 0] = True
    allowed[1, 1] = True
    allowed[2, 2] = True
    allowed[2, 0] = True
    painted = np.array(sorted(painted_ids), dtype=np.int32)
    order = np.lexsort((-counts.astype(np.int64), prov))
    loc_o, prov_o = loc[order], prov[order]
    starts = np.searchsorted(prov_o, np.arange(5001))
    locs_per_prov = np.bincount(assign[1:], minlength=5000)
    for _ in range(passes):
        empty = [int(p) for p in painted if locs_per_prov[p] == 0]
        if not empty:
            break
        moved = 0
        for p in empty:
            for i in range(starts[p], starts[p + 1]):
                candidate = int(loc_o[i])
                if not allowed[loc_class[candidate], prov_class[p]]:
                    continue
                donor = int(assign[candidate])
                if donor and locs_per_prov[donor] >= 2:
                    assign[candidate] = p
                    locs_per_prov[donor] -= 1
                    locs_per_prov[p] += 1
                    moved += 1
                    break
        if not moved:
            break
    return assign, int((locs_per_prov[painted] > 0).sum())


def carve_empty_provinces(paint, prov4, painted_ids, passes=8):
    """Any province left without pixels keeps its vanilla shape (carved out)."""
    painted_ids = np.array(sorted(painted_ids), dtype=np.int32)
    flat_paint = paint.reshape(-1)
    flat_old = prov4.reshape(-1)
    order = np.argsort(flat_old, kind="stable")
    sorted_old = flat_old[order]
    starts = np.searchsorted(sorted_old, np.arange(5001))
    carved = set()
    for _ in range(passes):
        have = np.bincount(flat_paint, minlength=5000)
        empty = [p for p in painted_ids if have[p] < MIN_PIXELS]
        if not empty:
            break
        for p in empty:
            idx = order[starts[p]:starts[p + 1]]
            flat_paint[idx] = p
            carved.add(int(p))
    have = np.bincount(flat_paint, minlength=5000)
    stuck = [int(p) for p in painted_ids if have[p] < MIN_PIXELS]
    return stuck, carved


def dominant_terrain(terrain, prov, ids):
    """Most common terrain palette index per province, split land/water."""
    land = np.zeros(5000, dtype=np.uint8)
    water = np.zeros(5000, dtype=np.uint8)
    key = (prov.astype(np.uint32) << 8) | terrain.astype(np.uint32)
    keys, counts = np.unique(key.reshape(-1), return_counts=True)
    p = (keys >> 8).astype(np.int32)
    t = (keys & 255).astype(np.uint8)
    order = np.lexsort((-counts.astype(np.int64), p))
    p, t = p[order], t[order]
    first = np.ones(len(p), dtype=bool)
    first[1:] = p[1:] != p[:-1]
    for pid, tidx in zip(p[first], t[first]):
        if 0 < pid < len(land):
            (water if pid in ids else land)[pid] = tidx
    return land, water


def vanilla_position_blocks(path: Path):
    """Split vanilla positions.txt into {province id: block text}."""
    blocks = {}
    current, depth, pid = [], 0, None
    for line in path.read_text(encoding="latin-1").splitlines(keepends=True):
        m = re.match(r"(\d+)=\{", line)
        if m and depth == 0:
            pid, depth = int(m.group(1)), 1
            current = [line]
            continue
        if pid is None:
            continue
        depth += line.count("{") - line.count("}")
        current.append(line)
        if depth == 0:
            blocks[pid] = "".join(current)
            pid = None
    return blocks


def write_positions(path: Path, paint, painted_ids, vanilla_positions: Path):
    """positions.txt uses map pixel coordinates with Y measured upwards."""
    flat = paint.reshape(-1)
    order = np.argsort(flat, kind="stable")
    sorted_ids = flat[order]
    starts = np.searchsorted(sorted_ids, np.arange(5001))
    lines = []
    w, height = paint.shape[1], paint.shape[0]
    for p in sorted(painted_ids):
        idx = order[starts[p]:starts[p + 1]]
        ys, xs = np.divmod(idx, w)
        cx, cy = float(xs.mean()) + 0.5, height - (float(ys.mean()) + 0.5)
        step = max(1, len(idx) // 400)
        cand = idx[::step][:400]
        cy_, cx_ = np.divmod(cand, w)
        chosen = [(cx, cy)]
        pts = np.stack([cx_ + 0.5, height - (cy_ + 0.5)], axis=1).astype(np.float64)
        for _ in range(6):
            d = ((pts[:, None, :] - np.array(chosen)[None, :, :]) ** 2).sum(axis=2).min(axis=1)
            best = int(np.argmax(d))
            chosen.append((float(pts[best, 0]), float(pts[best, 1])))
        pos = " ".join(f"{x:.3f} {y:.3f}" for x, y in chosen)
        zeros = " ".join(["0.000"] * 7)
        lines.append(f"{p}={{\n\tposition={{\n\t\t{pos} \n\t}}\n\trotation={{\n\t\t{zeros} \n\t}}\n\theight={{\n\t\t{zeros} \n\t}}\n}}\n")

    generated = {p: text for p, text in zip(sorted(painted_ids), lines)}
    if vanilla_positions.exists():
        # keep entries for provinces that are not on this map (random new world)
        for pid, text in vanilla_position_blocks(vanilla_positions).items():
            generated.setdefault(pid, text)
    path.write_text("".join(generated[p] for p in sorted(generated)), encoding="latin-1")


def write_adjacencies(path: Path, eu5: Path, eu4: Path, loc_index, assign, water_ids, painted_ids):
    def province(name):
        i = loc_index.get(name)
        if not i:
            return 0
        return int(assign[i])

    painted = set(int(p) for p in painted_ids)
    rows = []
    seen = set()

    # Vanilla's straits still connect the same province IDs, so keep the ones
    # that survive on the new map (Dover, Gibraltar, ...).
    with open(eu4 / "map/adjacencies.csv", encoding="latin-1", newline="") as fh:
        for row in csv.reader(fh, delimiter=";"):
            if len(row) < 4 or row[0] == "From" or not row[0].isdigit():
                continue
            a, b, kind, through = int(row[0]), int(row[1]), row[2], int(row[3])
            if kind not in ("sea", "lake", "canal"):
                continue
            if a not in painted or b not in painted or through not in painted:
                continue
            if a in water_ids or b in water_ids or through not in water_ids:
                continue
            if (a, b) in seen:
                continue
            seen.add((a, b))
            rows.append(f"{a};{b};{kind};{through};-1;-1;-1;-1;{row[8] if len(row) > 8 else 'vanilla'}")

    with open(eu5 / "in_game/map_data/adjacencies.csv", encoding="utf-8-sig", newline="") as fh:
        for row in csv.reader(fh, delimiter=";"):
            if len(row) < 4 or row[0] == "From" or not row[0]:
                continue
            a, b = province(row[0]), province(row[1])
            if not a or not b or a == b or (a, b) in seen:
                continue
            if a in water_ids or b in water_ids:
                continue
            through = province(row[3]) if len(row) > 3 else 0
            if not through or through not in water_ids:
                continue
            seen.add((a, b))
            # EU5 stores mesh-space coordinates here, not map pixels; let EU4
            # work the strait out itself (vanilla rows use -1 the same way).
            rows.append(f"{a};{b};sea;{through};-1;-1;-1;-1;EU5 {row[0]}-{row[1]}")
    path.write_text("From;To;Type;Through;start_x;start_y;stop_x;stop_y;Comment\n" + "\n".join(rows) + "\n",
                    encoding="latin-1")
    return len(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eu5", type=Path, default=DEFAULT_EU5)
    ap.add_argument("--eu4", type=Path, default=DEFAULT_EU4)
    ap.add_argument("--out", type=Path, default=ROOT)
    args = ap.parse_args()

    print("EU5:", args.eu5)
    colours = eu5_locations(args.eu5)
    sea_names, lake_names = eu5_classes(args.eu5)
    names, grid5 = loc_grid(args.eu5, colours)
    loc_index = {name: i + 1 for i, name in enumerate(names)}
    print(f"EU5: {len(names)} painted locations ({len(sea_names)} sea, {len(lake_names)} lake names)")
    cx5, cy5, count5 = centroids(grid5, len(names))

    loc_class = np.zeros(len(names) + 1, dtype=np.int8)
    for name, i in loc_index.items():
        if name in sea_names:
            loc_class[i] = 1
        elif name in lake_names:
            loc_class[i] = 2

    eu4 = args.eu4
    rgb, prov_name, code_to_id = eu4_definition(eu4)
    sea_ids, lake_ids, random_ids = eu4_water_ids(eu4)
    water_ids = sea_ids | lake_ids
    bmp = np.asarray(Image.open(eu4 / "map/provinces.bmp").convert("RGB"))
    h, w = bmp.shape[:2]
    prov4 = id_grid(bmp, code_to_id, 5000)
    del bmp
    old_counts = np.bincount(prov4.reshape(-1), minlength=5000)
    painted_ids = np.nonzero(old_counts)[0]
    print(f"EU4: {len(rgb)} defined provinces, {len(painted_ids)} painted, bitmap {w}x{h}")

    loc4 = warp_to_eu4(grid5, (h, w))
    print("warped EU5 locations onto EU4 grid")

    assign, pairs = assign_locations(loc4, prov4, loc_class, names, sea_ids, lake_ids)
    print(f"assignment: {pairs['pairs']} location/province overlaps, "
          f"{int((assign[1:] > 0).sum())}/{len(names)} locations placed, {pairs['missing']} unplaced")
    assign, covered = repair_empty_provinces(assign, pairs['loc'], pairs['prov'], pairs['counts'],
                                             painted_ids, loc_class, sea_ids, lake_ids)
    print(f"repair: {covered}/{len(painted_ids)} provinces hold at least one EU5 location")

    paint = assign[loc4]
    paint[(paint == 0) | (loc4 == 0)] = prov4[(paint == 0) | (loc4 == 0)]
    stuck, carved = carve_empty_provinces(paint, prov4, painted_ids)
    have = np.bincount(paint.reshape(-1), minlength=5000)
    if stuck:
        print("WARNING: province(s) still without pixels:", stuck[:20], file=sys.stderr)
    if carved:
        ranked = sorted(((int(old_counts[p]), int(p)) for p in carved), reverse=True)
        print("vanilla-shaped provinces (largest first):",
              [(p, prov_name[p], n) for n, p in ranked[:8]])
    print(f"painted province pixels: {int((have[painted_ids] > 0).sum())}/{len(painted_ids)}; "
          f"min {int(have[painted_ids][have[painted_ids] > 0].min())} px; "
          f"{len(carved)} province(s) kept their vanilla shape")

    water = np.isin(paint, list(water_ids))
    tiny = sorted((int(have[p]), int(p)) for p in painted_ids if have[p] and have[p] < 20)
    print("smallest provinces:", [(p, prov_name[p], n) for n, p in tiny[:8]])
    print(f"land on water pixels: {int((~water & np.isin(prov4, list(water_ids))).sum())}, "
          f"water on land pixels: {int((water & ~np.isin(prov4, list(water_ids))).sum())}")

    out = args.out / "map"
    out.mkdir(parents=True, exist_ok=True)

    # provinces.bmp - EU4 province colours, EU5 shapes
    lut = np.zeros((5000, 3), dtype=np.uint8)
    for pid, colour in rgb.items():
        if pid < 5000:
            lut[pid] = colour
    save_bmp_like(out / "provinces.bmp", lut[paint], eu4 / "map/provinces.bmp")
    print("wrote map/provinces.bmp")

    # heightmap: keep EU4's relief, but make the render follow EU5's coastline
    height = np.asarray(Image.open(eu4 / "map/heightmap.bmp")).astype(np.uint8)
    is_water = np.isin(paint, list(water_ids))
    height2 = np.where(is_water, np.minimum(height, WATER_TERRAIN_MAX),
                       np.maximum(height, LAND_TERRAIN_MIN)).astype(np.uint8)
    save_bmp_like(out / "heightmap.bmp", height2, eu4 / "map/heightmap.bmp")
    print("wrote map/heightmap.bmp")

    # terrain: keep vanilla paint, fix pixels where land/water flipped
    terr = np.asarray(Image.open(eu4 / "map/terrain.bmp")).astype(np.uint8)
    land_t, water_t = dominant_terrain(terr, prov4, water_ids)
    old_water = np.isin(prov4, list(water_ids))
    terr2 = terr.copy()
    terr2[~is_water & old_water] = land_t[paint[~is_water & old_water]]
    terr2[is_water & ~old_water] = water_t[paint[is_water & ~old_water]]
    save_bmp_like(out / "terrain.bmp", terr2, eu4 / "map/terrain.bmp")
    print(f"wrote map/terrain.bmp (max terrain index {int(terr2.max())})")

    write_positions(out / "positions.txt", paint, painted_ids, eu4 / "map/positions.txt")
    print("wrote map/positions.txt")

    n_adj = write_adjacencies(out / "adjacencies.csv", args.eu5, eu4, loc_index, assign, water_ids, painted_ids)
    print(f"wrote map/adjacencies.csv ({n_adj} straits)")

    descriptor = (
        'version="1"\n'
        'tags={\n\t"Map"\n}\n'
        'name="EU5 Map"\n'
        'supported_version="v1.37.5.0"\n'
    )
    (args.out / "descriptor.mod").write_text(descriptor, encoding="latin-1")
    (args.out.parent / f"{args.out.name}.mod").write_text(
        descriptor + f'path="mod/{args.out.name}"\n', encoding="latin-1")
    print("wrote descriptor.mod and", args.out.parent / f"{args.out.name}.mod")

    # preview for inspection only (not read by the game)
    prev = Image.fromarray(lut[paint][::8, ::8])
    prev.save(ROOT / "tools/preview.png")
    print("wrote tools/preview.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
