#!/usr/bin/env python3
"""Build the EU4 -> EU5 binding index and verify bindings in batches.

For every EU4 vanilla tag: bound EU5 def key (from gfx/coa_blocks/manifest),
source class (1444-scripted / EU5-scripted / template-1444 / template-EU5 /
template-EU4ctx), identity evidence (name similarity EU4 vs EU5 loc, culture
match/group, religion match/group, setup colour distance), dynamic-entry
status (EU5 flag list for the bound code vs generated flag_<TAG> entry).

Verdict REVIEW rows are printed for manual adjudication; fix by adding
remaps/skips in port_eu5_flags.py and regenerating.

Usage:
  python3 tools/build_tag_index.py              # write tools/tag_index.tsv + summary
  python3 tools/build_tag_index.py --batch 3    # print batch 3 (100/batch) REVIEW rows
"""
import glob, os, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coa_compose as cc
from parse_eu5 import Parser, tokenize

import modpaths
EU4 = modpaths.eu4_game()
EU5ROOT = cc.EU5ROOT
EU5MODROOT = os.path.dirname(cc.EU5MOD)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def norm(s):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())

def load_names(paths):
    out = {}
    for p in paths:
        try: s = open(p, encoding="utf-8-sig", errors="ignore").read()
        except Exception: continue
        for m in re.finditer(r'(?m)^\s*([A-Z]{2,5}):\d*\s+"([^"]*)"', s):
            out[m.group(1)] = m.group(2)
    return out

def parse_setup_entries(roots):
    """tag -> {culture, religion, gov, color_rgb255} from setup country files."""
    out = {}
    for root in roots:
        for path in sorted(glob.glob(f"{root}/*.txt")):
            try: s = open(path, encoding="utf-8-sig").read()
            except FileNotFoundError: continue
            for m in re.finditer(r"(?m)^(?:REPLACE:)?([A-Z]{3})\s*=\s*\{", s):
                body = cc._extract_block(s, s.find("{", m.start()))
                try: blk = Parser(tokenize(cc._fold_color_blocks(body))).parse_block()
                except Exception: continue
                def sc(key):
                    return str(cc.scalar(blk[key][0])).strip('"') if key in blk and blk[key] else None
                def col(key):
                    if key not in blk or not blk[key]: return None
                    raw = blk[key][0]
                    v = cc.scalar(raw)
                    if isinstance(v, dict):
                        nums = cc._num_list(v)
                        return tuple(int(x) for x in nums[:3]) if len(nums) >= 3 else None
                    name = str(v).strip('"')
                    pal = cc.palette().get(name)
                    return tuple(int(round(float(x) * 255)) for x in pal) if pal is not None else None
                out[m.group(1)] = {
                    "culture": sc("culture_definition"),
                    "religion": sc("religion_definition"),
                    "gov": sc("government_type") or "monarchy",
                    "color": col("color"),
                }
    return out

def eu4_data():
    tags = {}
    for f in glob.glob(f"{EU4}/common/country_tags/*.txt"):
        for line in open(f, errors="ignore"):
            m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', line)
            if m: tags[m.group(1)] = m.group(2)
    names = load_names([f"{EU4}/localisation/countries_l_english.yml"])
    data = {}
    for tag, fname in tags.items():
        name = names.get(tag, fname.replace("_", " "))
        color = None
        try:
            s = open(f"{EU4}/common/countries/{fname}.txt", errors="ignore").read()
            cm = re.search(r"(?m)^color\s*=\s*\{([^}]+)\}", s)
            if cm: color = tuple(int(float(x)) for x in cm.group(1).split()[:3])
        except FileNotFoundError:
            pass
        hist = {"culture": None, "religion": None, "gov": None}
        for cand in sorted(glob.glob(f"{EU4}/history/countries/{tag} - *.txt"))[:1]:
            s = open(cand, encoding="utf-8-sig", errors="ignore").read()
            head = re.split(r"(?m)^\d{3,4}\.\d+\.\d+\s*=", s)[0]
            for key, field in (("primary_culture", "culture"), ("religion", "religion"), ("government", "gov")):
                mm = re.search(r"(?m)^\s*" + key + r"\s*=\s*([a-z_]+)", head)
                if mm: hist[field] = mm.group(1)
        data[tag] = {"name": name, "file": fname, "color": color, **hist}
    return data

# Manually verified correct bindings whose automated evidence is weak
# (name variants / EU4-vs-EU5 culture naming). Adjudicated via EU5 setup
# comments + culture/religion/colour comparison, batch by batch.
ACCEPTED = {
    "ACH", "AZT", "BAL", "BRT", "BTI", "CND", "COC", "GEL", "GLH", "GNV",
    "GRM", "HAW", "ING", "KLT", "KRY", "LBV", "LIB", "LVA", "MBZ", "MEN",
    "MUG", "NAV", "OHK", "PAP", "PLC", "RAM", "STE", "TIM", "TIR", "UBV", "USA",
    "WES", "WOL", "XIU", "YOK",
}

def main():
    batch = None
    if "--batch" in sys.argv:
        batch = int(sys.argv[sys.argv.index("--batch") + 1])
    eu4 = eu4_data()
    setup1444 = parse_setup_entries([f"{EU5MODROOT}/in_game/setup/countries"])
    setupEU5 = parse_setup_entries([f"{EU5ROOT}/in_game/setup/countries"])
    setup_all = dict(setupEU5); setup_all.update(setup1444)
    eu5_names = {}
    for p in glob.glob(f"{cc.EU5}/localization/english/*country_names*_l_english.yml") + \
             glob.glob(f"{cc.EU5MOD}/localization/english/*country_names*_l_english.yml"):
        eu5_names.update(load_names([p]))
    manifest = {}
    for line in open(os.path.join(HERE, "gfx", "coa_blocks", "manifest.txt")):
        p = line.split()
        if len(p) == 2: manifest[p[0]] = p[1]
    defs = cc.load_defs()
    _fp = os.path.join(HERE, "tools", "force_template.txt")
    force_template = set(open(_fp).read().split()) if os.path.exists(_fp) else set()
    # EU5 flag lists (vanilla + 1444 REPLACE semantics) for dynamic status
    list_names = set()
    for path in [f"{cc.EU5}/common/flag_definitions/00_flag_definitions.txt",
                 f"{cc.EU5MOD}/common/flag_definitions/000_1444_flag_definitions.txt"]:
        try:
            for n, _, _ in cc.flag_defs_from(cc.parse_file(path)):
                list_names.add(n)
        except Exception:
            pass
    dyn = open(os.path.join(HERE, "customizable_localization", "dynamic_flags_eu5.txt")).read()
    dyn_entries = set(re.findall(r"name = flag_([A-Z0-9_]+)", dyn))
    # bound EU5 code for evidence: defkey stem before '_' (CHI_Ming -> CHI), remaps handled by manifest defkey itself for setup lookup fallbacks
    rows = []
    for tag in sorted(eu4):
        e4 = eu4[tag]
        defkey = manifest.get(tag)
        origin = cc.def_origin(defkey) if defkey else None
        if defkey is None:
            src = "MISSING"
            bound_code = tag
        elif tag in force_template:
            src = "template-EU4ctx"
            bound_code = tag
        elif defkey in defs:
            src = "1444-scripted" if origin == "1444" else "EU5-scripted"
            bound_code = defkey
        elif tag in setup1444:
            src = "template-1444"; bound_code = tag
        elif tag in setupEU5:
            src = "template-EU5"; bound_code = tag
        else:
            src = "template-EU4ctx"; bound_code = tag
        # evidence vs bound code setup (prefer 1444 setup entry for bound code)
        bcode = bound_code if bound_code in setup_all else bound_code.split("_")[0]
        eu5set = setup1444.get(bcode) or setupEU5.get(bcode) or {}
        e5name = eu5_names.get(bcode, "")
        name_sim = ("exact" if norm(e4["name"]) == norm(e5name) and e5name else
                    "substr" if norm(e4["name"]) and norm(e5name) and (norm(e4["name"]) in norm(e5name) or norm(e5name) in norm(e4["name"])) else "diff")
        eg4 = cc._group_of("cultures", e4["culture"]) or cc._map_group("cultures", e4["culture"])
        eg5 = cc._group_of("cultures", eu5set.get("culture"))
        cult = "same" if e4["culture"] and eu5set.get("culture") == e4["culture"] else \
               "group" if eg4 and eg5 and eg4 == eg5 else "diff"
        rel = "same" if e4["religion"] and eu5set.get("religion") == e4["religion"] else \
              "group" if e4["religion"] and eu5set.get("religion") and cc._group_of("religions", e4["religion"]) == cc._group_of("religions", eu5set.get("religion")) else "diff"
        colord = ""
        if e4["color"] and eu5set.get("color"):
            d = sum((int(a) - int(b)) ** 2 for a, b in zip(e4["color"], eu5set["color"]))
            colord = "close" if d < 60 ** 2 else "far"
        dyn_stat = "entry" if tag in dyn_entries else ("list-noentry" if (bound_code in list_names or defkey in list_names) else "none")
        # verdict
        if src == "MISSING":
            verdict = "REVIEW-missing"
        elif src.startswith("template-EU4ctx"):
            verdict = "OK-templateEU4ctx"
        elif src.startswith("template"):
            verdict = "OK" if name_sim in ("exact", "substr") else "REVIEW-template-name"
        else:
            ev = [name_sim == "exact", cult in ("same", "group"), rel in ("same", "group"), colord == "close"]
            if tag in ("GLG", "TRS", "KOR", "MNG"):
                verdict = "OK-remap"  # manually verified bindings (see port_eu5_flags ACCOUNT_REMAP/TAG_REMAP)
            elif tag in ACCEPTED:
                verdict = "OK-accepted"  # manually verified via EU5 setup comments/culture (batch review)
            else:
                verdict = "OK" if name_sim == "exact" or sum(ev) >= 2 else "REVIEW-scripted"
        rows.append([tag, e4["name"], defkey or "-", bound_code, src, name_sim, cult, rel, colord or "-", dyn_stat, verdict])
    hdr = ["tag", "eu4_name", "defkey", "bound", "source", "name_sim", "culture", "religion", "color", "dynamic", "verdict"]
    if batch is not None:
        lo, hi = batch * 100, batch * 100 + 100
        sel = rows[lo:hi]
        print("\t".join(hdr))
        for r in sel: print("\t".join(map(str, r)))
        rev = [r for r in sel if r[-1].startswith("REVIEW")]
        print(f"# batch {batch} tags {lo}-{hi-1}: {len(sel)} rows, {len(rev)} REVIEW")
        for r in rev: print("REVIEW", "\t".join(map(str, r)))
        return
    with open(os.path.join(HERE, "tools", "tag_index.tsv"), "w") as f:
        f.write("\t".join(hdr) + "\n")
        for r in rows: f.write("\t".join(map(str, r)) + "\n")
    from collections import Counter
    print("source counts:", Counter(r[4] for r in rows))
    print("verdict counts:", Counter(r[-1] for r in rows))
    print("tag_index.tsv written:", len(rows), "rows")

if __name__ == "__main__":
    main()
