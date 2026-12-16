#!/usr/bin/env python3
"""Audit packed wide flag atlas against expected EU5 renders.

Reads the shim's registration log (stem -> cell), then for each variant cell
in the engine's atlas cache (flagfiles_<page>.tga) compares pixels with the
expected 192x128 EU5 render. Wide atlas geometry (shim-patched): 4096x2048
POT pages, 21 cols x 16 rows, cell ~195x128 px (fractional x step).
Comparison is tolerant (downscaled mean-abs-diff) because cell x boundaries
fall between texels.

Usage: python3 tools/audit_atlas.py [--log ~/dynamic_names_flags.log]
Atlas cache must come from a run with the current flag set (clear cache and
launch EU4 once so the engine repacks, then run this).
"""
import re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageChops, ImageStat
import modpaths

LOG = os.path.expanduser("~/dynamic_names_flags.log")
CACHE = os.path.expanduser("~/.local/share/Paradox Interactive/Europa Universalis IV/gfx/flags")
SRC = modpaths.optional("eu5flags_dir")
PER = 336
COLS = 21
PAGEW = 4096
CELLW = 195
CELLH = 128
TOL_MEAN = 12.0

def parse_log(path):
    cells = {}
    stem_re = re.compile(r"registerVariants: (\S+)\.tga -> fakeIdx (\d+) \(cell (\d+)")
    for line in open(path, errors="ignore"):
        m = stem_re.search(line)
        if m:
            cells[m.group(1)] = int(m.group(3))
    return cells

def expected(stem):
    p = os.path.join(SRC, stem + ".png")
    if not os.path.exists(p):
        return None
    return Image.open(p).convert("RGB").resize((CELLW, CELLH), Image.LANCZOS)

def main():
    log = sys.argv[sys.argv.index("--log") + 1] if "--log" in sys.argv else LOG
    cells = parse_log(log)
    print(f"registered variants in log: {len(cells)}")
    pages = {}
    def get_page(p):
        if p not in pages:
            path = os.path.join(CACHE, f"flagfiles_{p}.tga")
            if not os.path.exists(path):
                return None
            pages[p] = Image.open(path).convert("RGB")
        return pages[p]
    ok = bad = missing = 0
    bad_list = []
    for stem, cell in sorted(cells.items(), key=lambda kv: kv[1]):
        exp = expected(stem)
        if exp is None:
            missing += 1
            continue
        page = get_page(cell // PER)
        if page is None:
            bad_list.append((stem, cell, "no atlas page"))
            bad += 1
            continue
        rem = cell % PER
        x = int(round((rem % COLS) * PAGEW / COLS))
        y = (rem // COLS) * CELLH
        got = page.crop((x, y, x + CELLW, y + CELLH)).resize((96, 64))
        exp_s = exp.resize((96, 64))
        mad = sum(ImageStat.Stat(ImageChops.difference(got, exp_s)).mean) / 3
        if mad <= TOL_MEAN:
            ok += 1
        else:
            bad += 1
            bad_list.append((stem, cell, f"mad={mad:.1f}"))
    print(f"OK {ok}  BAD {bad}  MISSING-SRC {missing}")
    for stem, cell, why in bad_list[:40]:
        print(f"  BAD {stem} cell {cell} {why}")
    if bad_list:
        print("first bad stems:", [b[0] for b in bad_list[:10]])

if __name__ == "__main__":
    main()
