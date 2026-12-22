#!/usr/bin/env python3
"""Pre-render every shipped flag TGA from EU5/EU5-1444 CoA defs.

Flags ship ONLY as pre-rendered gfx/flags/<stem>.tga files (192x128,
wide atlas). There is no runtime composition and no component blocks
in the mod: this tool renders each manifest stem offline with the
Python composer (tools/coa_compose.py) and writes the TGA.

Manifest pairs (stem -> defkey) come from tools/flag_keys.txt (written
by port_eu5_flags.py). Resolution mirrors the old force-template rule:
a stem equal to its defkey and listed in tools/force_template.txt
renders the EU4-context template def under key "<CODE>_template";
remap stems (stem != defkey, e.g. SZO->SAL, TUS->FLO) render the real
scripted def. EU4ctx stems (tools/eu4ctx_stems.txt) are NOT composed:
their shipped file is the vanilla EU4 art converted 128x128 -> 192x128.

Also writes tools/flag_manifest.txt (stem -> resolution key), the only
manifest the shim reads at runtime.

Usage:
  python3 tools/port_eu5_flags.py && python3 tools/build_flag_tgas.py
  python3 tools/build_flag_tgas.py SAL SZO   # only these stems
  python3 tools/build_flag_tgas.py --force   # ignore the cache

Generation is cached per stem in tools/.flag_cache.json: a stem is
re-rendered only when its cache key changes (def body + transitive sub
def bodies, template lists for template defs, composer/tool sources,
or the vanilla source file for EU4ctx conversions).
"""
import glob, hashlib, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coa_compose as cc
import modpaths
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "gfx", "flags")

def write_tga(rgb192, path):
    small = rgb192.convert("RGB")
    w, h = small.size
    hdr = bytes([0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, w & 255, w >> 8, h & 255, h >> 8, 24, 0])
    px = small.load()
    out = bytearray(hdr)
    for y in range(h - 1, -1, -1):
        for x in range(w):
            r, g, b = px[x, y]
            out += bytes([b, g, r])
    open(path, "wb").write(bytes(out))

def _sha_bytes(b):
    return hashlib.sha256(b).hexdigest()

def _file_sha(path):
    try:
        return _sha_bytes(open(path, "rb").read())
    except OSError:
        return "missing"

def eu4_flag(eu4_game, stem):
    """The EU4 flag of a tag: vanilla, or the companion mod's for its own tags."""
    path = os.path.join(eu4_game, "gfx", "flags", stem + ".tga")
    if os.path.exists(path):
        return path
    return os.path.join(HERE, "..", "..", "Historical European Tags", "gfx", "flags", stem + ".tga")

def stem_cache_key(stem, defkey, rk, force_template, eu4ctx, eu4_game):
    """Cache key for one stem's pre-rendered TGA (see module docstring)."""
    h = hashlib.sha256()
    h.update(rk.encode())
    here = os.path.dirname(os.path.abspath(__file__))
    h.update(_file_sha(os.path.join(here, "coa_compose.py")).encode())
    h.update(_file_sha(os.path.join(here, "build_flag_tgas.py")).encode())
    if stem in eu4ctx:
        h.update(_file_sha(eu4_flag(eu4_game, stem)).encode())
        return h.hexdigest()
    defs = cc.load_defs()
    if rk.endswith("_template") and defkey in force_template:
        # template generation depends on template lists + template defs
        for p in sorted(glob.glob(cc._TL_DIR + "/*.txt") +
                        glob.glob(os.path.join(cc.EU5MOD, "common/coat_of_arms/template_lists/*.txt"))):
            h.update(_file_sha(p).encode())
        for p in (os.path.join(cc.EU5, "common/coat_of_arms/coat_of_arms/00_random_countries.txt"),):
            h.update(_file_sha(p).encode())
    seen = set()
    stack = [defkey]
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        ent = defs.get(name)
        if ent:
            h.update(repr(ent[0]).encode())
            try:
                d = cc.parse_def(name, force_real=True)
                for emb in d.get("sub", []) if isinstance(d, dict) else []:
                    if isinstance(emb, dict) and "parent" in emb:
                        stack.append(str(cc.scalar(emb["parent"][0])).strip('"'))
            except Exception:
                pass
    return h.hexdigest()

def main():
    force_all = "--force" in sys.argv[1:]
    only = {a for a in sys.argv[1:] if not a.startswith("--")}
    pairs = []
    for line in open(os.path.join(HERE, "tools", "flag_keys.txt")):
        p = line.split()
        if len(p) == 2:
            pairs.append((p[0], p[1]))
    force_path = os.path.join(HERE, "tools", "force_template.txt")
    force_template = set(open(force_path).read().split()) if os.path.exists(force_path) else set()
    eu4ctx = set()
    ex_path = os.path.join(HERE, "tools", "eu4ctx_stems.txt")
    if os.path.exists(ex_path):
        eu4ctx = {ln.strip() for ln in open(ex_path) if ln.strip()}
    eu4_game = modpaths.eu4_game()
    os.makedirs(OUT, exist_ok=True)
    cache_path = os.path.join(HERE, "tools", ".flag_cache.json")
    try:
        stem_cache = json.load(open(cache_path))
    except Exception:
        stem_cache = {}
    resolved = []
    cache = {}
    n = 0
    skipped = 0
    for stem, defkey in pairs:
        rk = f"{defkey}_template" if (stem == defkey and defkey in force_template) else defkey
        resolved.append((stem, rk))
        if only and stem not in only:
            continue
        path = os.path.join(OUT, stem + ".tga")
        ckey = stem_cache_key(stem, defkey, rk, force_template, eu4ctx, eu4_game)
        if (not force_all and stem_cache.get(stem) == ckey and os.path.exists(path)
                and os.path.getsize(path) == 18 + 192 * 128 * 3):
            skipped += 1
            continue
        stem_cache[stem] = ckey
        if stem in eu4ctx:
            src = eu4_flag(eu4_game, stem)
            try:
                im = Image.open(src).convert("RGB").resize((192, 128), Image.LANCZOS)
            except Exception as e:
                print(f"SKIP eu4ctx {stem}: cannot read vanilla art ({e})")
                continue
            write_tga(im, path)
            n += 1
            continue
        # force_real semantics: remap stems render the real scripted def;
        # own-stem force-template codes render the EU4-context template.
        force_real = not (stem == defkey and defkey in force_template)
        ckey = (defkey, force_real)
        if ckey not in cache:
            try:
                cache[ckey] = cc.flag_final(cc.render(defkey, 384, 256, force_real=force_real))
            except Exception as e:
                print(f"SKIP {stem}->{defkey}: render failed ({e})")
                continue
        write_tga(cache[ckey], path)
        n += 1
    man_path = os.path.join(HERE, "tools", "flag_manifest.txt")
    with open(man_path, "w") as f:
        for stem, rk in resolved:
            f.write(f"{stem} {rk}\n")
    with open(cache_path, "w") as f:
        json.dump(stem_cache, f, indent=0, sort_keys=True)
    print(f"wrote {n} flag TGAs ({skipped} cached/skipped) -> {OUT}; manifest {len(resolved)} -> {man_path}")

if __name__ == "__main__":
    main()
