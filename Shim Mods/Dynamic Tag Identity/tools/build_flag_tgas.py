#!/usr/bin/env python3
"""Render the flags that ship, gfx/flags/<file>.tga (192x128).

tools/flag_keys.txt says which coat of arms each file holds. The files in
tools/eu4ctx_stems.txt keep EU4's own flag, converted to the wide format.
A file is made again when its definition, the templates, the renderer or EU4's
flag changed (tools/.flag_cache.json). It does not notice changed textures.

Also writes tools/flag_manifest.txt, the list the shim reads.

Usage: python3 tools/build_flag_tgas.py [--force] [FILE...]   (~4 minutes for all)
"""
import argparse, functools, hashlib, json, os, re, sys
from multiprocessing import Pool

from PIL import Image

import coa_compose, coa_defs
from eu4_data import EU4_GAME, HERE, HET_DIR

FLAGS = os.path.join(HERE, "gfx", "flags")
CACHE = os.path.join(HERE, "tools", ".flag_cache.json")
RENDERER = ("coa_compose.py", "coa_defs.py", "coa_templates.py", "eu5_countries.py", "build_flag_tgas.py")


def tool_file(name):
    return os.path.join(HERE, "tools", name)

def words(name):
    with open(tool_file(name)) as f:
        return [line.split() for line in f]

def eu4_flag(tag):
    """EU4's flag, or the companion mod's for its own tags."""
    paths = [os.path.join(root, "gfx", "flags", tag + ".tga") for root in (EU4_GAME, HET_DIR)]
    return next((p for p in paths if os.path.exists(p)), paths[0])

def digest(*parts):
    out = hashlib.sha256()
    for part in parts:
        out.update(part if isinstance(part, bytes) else str(part).encode())
    return out.hexdigest()

def contents(path):
    with open(path, "rb") as f:
        return f.read()

@functools.cache
def renderer():
    return digest(*(contents(tool_file(name)) for name in RENDERER))

@functools.cache
def template_sources():
    paths = coa_defs.files("coat_of_arms/template_lists") + \
        [p for p in coa_defs.files("coat_of_arms/coat_of_arms") if p.endswith("00_random_countries.txt")]
    return digest(*map(contents, paths))

def sources(coa):
    """The bodies of a definition and of the sub-flags in it."""
    found, todo = {}, [coa]
    while todo:
        name = todo.pop()
        if name not in found and name in coa_defs.load_defs():
            body, variables, _ = coa_defs.load_defs()[name]
            found[name] = body + repr(sorted(variables.items()))
            todo += re.findall(r'\bparent\s*=\s*"?(\w+)', body)
    return repr(sorted(found.items())) if found else template_sources()

def picture(job):
    file, coa, own_art = job
    return file, Image.open(eu4_flag(file)).convert("RGB").resize(coa_compose.SHIPPED, Image.LANCZOS) \
        if own_art else coa_compose.flag(coa)

def write_tga(image, path):
    """24-bit, bottom row first: the layout EU4's loader takes."""
    w, h = image.size
    header = bytes([0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, w & 255, w >> 8, h & 255, h >> 8, 24, 0])
    with open(path, "wb") as f:
        f.write(header + image.transpose(Image.FLIP_TOP_BOTTOM).tobytes("raw", "BGR"))

def main():
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--force", action="store_true", help="ignore the cache")
    args.add_argument("files", nargs="*", help="only these")
    args = args.parse_args()
    keys, own_art = words("flag_keys.txt"), {tag for tag, in words("eu4ctx_stems.txt")}
    cache = json.loads(contents(CACHE)) if os.path.exists(CACHE) else {}
    now = {file: digest(renderer(), contents(eu4_flag(file)) if file in own_art else sources(coa) + coa)
           for file, coa in keys}
    jobs = [(file, coa, file in own_art) for file, coa in keys
            if (not args.files or file in args.files)
            and (args.force or cache.get(file) != now[file] or not os.path.exists(os.path.join(FLAGS, file + ".tga")))]
    os.makedirs(FLAGS, exist_ok=True)
    with Pool() as pool:
        for file, image in pool.imap_unordered(picture, jobs, chunksize=8):
            write_tga(image, os.path.join(FLAGS, file + ".tga"))
            cache[file] = now[file]
    with open(tool_file("flag_manifest.txt"), "w", newline="\n") as f:
        f.writelines(f"{file} {coa}\n" for file, coa in keys)
    with open(CACHE, "w", newline="\n") as f:
        json.dump({file: cache[file] for file in sorted(now) if file in cache}, f, indent=0)
    print(f"rendered {len(jobs)} of {len(keys)} flags -> {FLAGS}")

if __name__ == "__main__":
    sys.exit(main())
