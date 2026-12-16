#!/usr/bin/env python3
"""Verify every dynamic flag case end-to-end.

Static (all 141 EU5-derived entries, every text):
 1. priority order: generated key sequence is non-increasing in EU5
    source priority (tag list + DEFAULT list interleaved, per EU5 doc:
    "valid flag definition with the highest priority applies")
 2. unconditional audit: exactly locate unconditional texts; texts after
    the first unconditional are dead (reported; EU5 prio-0 "commented out"
    emperor variants are expected-dead)
 3. trigger vocabulary: no known-bad keys (has_variable / exists scope:)
    that EU4 would ignore; EU4 error.log checked for unknown-trigger parse
    errors mentioning this mod's file
 4. every localisation_key: file exists in mod, is packed in the atlas
    (variant registry log cell or base flagfiles index), and its atlas
    cell pixel-matches the mod file (tolerant MAD)
Runtime:
 5. shim resolution log: tags resolved at runtime map to existing keys

Usage: python3 tools/verify_dynamic.py   (needs current atlas cache + shim log)
Exit 0 iff no hard failures.
"""
import glob, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image, ImageChops, ImageStat
from parse_eu5 import parse_file, flag_defs_from

def scalar(v):
    return v[0] if isinstance(v, list) and v else v

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modpaths
EU4 = modpaths.eu4_game()
EU5 = modpaths.eu5_game()
EU5MOD = modpaths.eu5_1444_mod()
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.expanduser("~/.local/share/Paradox Interactive/Europa Universalis IV/gfx/flags")
LOG = os.path.expanduser("~/dynamic_names_flags.log")
ERRLOG = os.path.expanduser("~/.local/share/Paradox Interactive/Europa Universalis IV/logs/error.log")
PER, COLS, PAGEW, CELLW, CELLH, TOL = 336, 21, 4096, 195, 128, 12.0
TAG_REMAP = {"CHI_Ming": "MNG", "JOE": "KOR"}

def eu4_tags():
    tags = set()
    for f in glob.glob(f"{EU4}/common/country_tags/*.txt"):
        for line in open(f, errors="ignore"):
            m = re.match(r"^\s*([A-Z]{3,})\s*=", line)
            if m: tags.add(m.group(1))
    return tags

def templates_map():
    templates = {}
    for p in glob.glob(f"{EU5}/main_menu/common/coat_of_arms/template_lists/coa_templates.txt") + \
             glob.glob(f"{EU5MOD}/main_menu/common/coat_of_arms/template_lists/coa_templates.txt"):
        try: tp = parse_file(p)
        except Exception: continue
        def walk(node):
            if isinstance(node, dict):
                for k, vals in node.items():
                    if k.startswith("template_"):
                        best, bestw = None, -1
                        for v in vals:
                            if isinstance(v, dict):
                                for kk, vv in v.items():
                                    try: w = int(kk)
                                    except Exception: continue
                                    for x in (vv if isinstance(vv, list) else [vv]):
                                        if isinstance(x, str) and x and w > bestw:
                                            best, bestw = x.strip('"'), w
                        if best: templates[k] = best
                    for v in vals if isinstance(vals, list) else []:
                        walk(v)
            elif isinstance(node, list):
                for x in node: walk(x)
        walk(tp)
    return templates

def source_priorities(templates):
    """eu5 list name -> {resolved coa key: priority} (max wins), plus DEFAULT."""
    lists = {}
    replaced = set()
    for path in [f"{EU5}/main_menu/common/flag_definitions/00_flag_definitions.txt",
                 f"{EU5MOD}/main_menu/common/flag_definitions/000_1444_flag_definitions.txt"]:
        for name, is_rep, fd in flag_defs_from(parse_file(path)):
            if is_rep and name not in replaced:
                lists[name] = []
                replaced.add(name)
            lists.setdefault(name, []).append(fd)
    def get_scalar(fd, key, default=None):
        v = fd.get(key)
        if not v: return default
        x = scalar(v)
        return x[1].strip('"') if isinstance(x, tuple) else x
    prio = {}
    for lname, fds in lists.items():
        m = prio.setdefault(lname, {})
        for fd in fds:
            coa_raw = get_scalar(fd, "coa")
            if coa_raw is None: continue
            if isinstance(fd.get("coa"), list) and isinstance(scalar(fd["coa"]), tuple):
                coa = templates.get(scalar(fd["coa"])[1].strip('"'))
                if not coa: continue
            else:
                coa = str(coa_raw).strip('"')
            try: p = int(str(get_scalar(fd, "priority", "0")))
            except Exception: p = 0
            if coa not in m or p > m[coa]: m[coa] = p
    return prio

def parse_generated():
    s = open(os.path.join(HERE, "customizable_localization", "dynamic_flags_eu5.txt")).read()
    entries = {}
    for tag, body in re.findall(r"name = flag_([A-Z0-9_]+)\s*(.*?)(?=\ndefined_text|\Z)", s, re.S):
        texts = re.findall(r"localisation_key = (\S+)(.*?)(?=\n\ttext = |\n\})", body, re.S)
        entries[tag] = [(k, "trigger" not in t) for k, t in texts]
    return entries, s

def main():
    failures = []
    templates = templates_map()
    prio = source_priorities(templates)
    entries, raw = parse_generated()
    etags = eu4_tags()
    print(f"dynamic entries: {len(entries)}, texts: {sum(len(v) for v in entries.values())}")

    # 1. priority order (adjacent inversion = hard failure)
    inversions = []
    for tag, texts in entries.items():
        eu5tag = tag
        for k, v in TAG_REMAP.items():
            if v == tag: eu5tag = k
        cand = {}
        for src in (eu5tag, "DEFAULT"):
            for coa, p in prio.get(src, {}).items():
                if coa not in cand or p > cand[coa]: cand[coa] = p
        seq = [k for k, _ in texts]
        # drop trailing appended fallback duplicate (unconditional repeat)
        if len(seq) > 1 and texts[-1][1] and seq[-1] in seq[:-1]:
            seq_core = seq[:-1]
        else:
            seq_core = seq
        last = None
        for k in seq_core:
            p = cand.get(k)
            if p is None: continue
            if last is not None and p > last:
                inversions.append((tag, k, p, last))
            last = p
    print(f"priority inversions: {len(inversions)} {inversions[:10]}")
    if inversions: failures.append("priority inversions")

    # 2. unconditional audit (dead texts after first unconditional)
    dead = []
    for tag, texts in entries.items():
        for i, (k, unc) in enumerate(texts):
            if unc:
                if i < len(texts) - 1:
                    dead.append((tag, k, len(texts) - 1 - i))
                break
    print(f"entries with dead texts after first unconditional: {len(dead)} {dead[:10]}")

    # 3. trigger vocabulary: known-bad keys must be absent
    bad_vocab = [w for w in ("has_variable", "exists = scope:", "exists = dynasty:") if w in raw]
    print(f"known-bad trigger tokens present: {bad_vocab}")
    if bad_vocab: failures.append(f"bad vocab {bad_vocab}")
    err_hits = []
    semantic_hits = []
    if os.path.exists(ERRLOG):
        for line in open(ERRLOG, errors="ignore"):
            if "Unknown trigger type" in line or "Unknown value" in line:
                err_hits.append(line.strip()[:160])
            elif "Unknown country" in line or "Unknown region" in line or "Unknown continent" in line or "Unknown area" in line:
                semantic_hits.append(line.strip()[:160])
    print(f"error.log syntax-unknown lines (hard fail): {len(err_hits)} {err_hits[:5]}")
    print(f"error.log semantic-unknown lines (dead EU5-only refs, warning): {len(semantic_hits)} {semantic_hits[:3]}")
    if err_hits: failures.append("error.log unknown triggers")

    # 4. keys: file exists + atlas cell matches
    names = [t for t in open(os.path.join(CACHE, "flagfiles.txt")).read().split() if t.endswith(".tga")]
    base_idx = {n[:-4]: i for i, n in enumerate(names)}
    reg = {}
    if os.path.exists(LOG):
        for line in open(LOG, errors="ignore"):
            m = re.search(r"registerVariants: (\S+)\.tga -> fakeIdx \d+ \(cell (\d+)", line)
            if m: reg[m.group(1)] = int(m.group(2))
    pages = {}
    def page(p):
        if p not in pages:
            path = os.path.join(CACHE, f"flagfiles_{p}.tga")
            pages[p] = Image.open(path).convert("RGB") if os.path.exists(path) else None
        return pages[p]
    keys = sorted({k for texts in entries.values() for k, _ in texts})
    defs_txt = open(os.path.join(HERE, "gfx", "coa_blocks", "defs.txt")).read()
    defkeys = set(re.findall(r"(?m)^COA (\S+)$", defs_txt))
    missing_file, no_cell, bad_cell = [], [], []
    manifest_map = {}
    _mp = os.path.join(HERE, "gfx", "coa_blocks", "manifest.txt")
    if os.path.exists(_mp):
        for _ln in open(_mp):
            _p = _ln.split()
            if len(_p) == 2: manifest_map[_p[0]] = _p[1]
    for k in keys:
        if k in defkeys or (k in manifest_map and manifest_map[k] in defkeys): continue  # runtime-composed (def or alias)
        f = os.path.join(HERE, "gfx", "flags", k + ".tga")
        if not os.path.exists(f):
            missing_file.append(k); continue
        if k in reg: seq = reg[k]
        elif k in base_idx: seq = base_idx[k]
        else: no_cell.append(k); continue
        pg = page(seq // PER)
        if pg is None: bad_cell.append((k, "no page")); continue
        rem = seq % PER
        x = int(round((rem % COLS) * PAGEW / COLS)); y = (rem // COLS) * CELLH
        got = pg.crop((x, y, x + CELLW, y + CELLH)).resize((96, 64))
        exp = Image.open(f).convert("RGB").resize((CELLW, CELLH)).resize((96, 64))
        mad = sum(ImageStat.Stat(ImageChops.difference(got, exp)).mean) / 3
        if mad > TOL: bad_cell.append((k, f"mad={mad:.1f} seq={seq}"))
    print(f"unique keys: {len(keys)}, missing file: {len(missing_file)} {missing_file[:10]}")
    print(f"no atlas cell: {len(no_cell)} {no_cell[:10]}")
    print(f"atlas mismatch: {len(bad_cell)} {bad_cell[:10]}")
    if missing_file or no_cell or bad_cell: failures.append("key/atlas failures")

    # 5. runtime resolutions in shim log
    resolved = {}
    if os.path.exists(LOG):
        for line in open(LOG, errors="ignore"):
            m = re.search(r"flag tag (\S+) -> key (\S+)", line)
            if m: resolved[m.group(1)] = m.group(2)
    bad_res = [(t, k) for t, k in resolved.items() if k not in keys]
    print(f"runtime-resolved tags in log: {len(resolved)} {sorted(resolved.items())[:10]}")
    print(f"resolutions to unknown keys: {bad_res}")
    if bad_res: failures.append("bad runtime resolutions")

    print("ALL DYNAMIC CASES VERIFIED" if not failures else f"FAILURES: {failures}")
    return 0 if not failures else 1

if __name__ == "__main__":
    sys.exit(main())
