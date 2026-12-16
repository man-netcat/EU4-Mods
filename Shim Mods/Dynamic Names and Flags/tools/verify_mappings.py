#!/usr/bin/env python3
"""Independent audit of every EU4 tag's flag + name mapping.

Flags (per EU4 tag, from tools/tag_index.tsv + manifest + defs.txt):
 F1 manifest entry exists, defkey present in defs.txt, Python render succeeds
 F2 source classification matches index verdict (no REVIEW verdicts)
Names (per EU4 tag):
 N1 generated entry exists iff bound EU5 code has a name entry (index bound col)
 N2 every localisation_key in generated entry resolves (mod loc or EU4 loc)
 N3 every generated loc line value exactly matches the EU5 source loc value
    (mod wins over vanilla); _ADJ fallback lines equal their base key value
Dynamic flag entries are covered by verify_dynamic.py; this script checks
the *binding correctness* layer only.

Usage: python3 tools/verify_mappings.py   (exit 0 iff all pass)
"""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coa_compose as cc
import port_eu5_names as pn
import port_eu5_flags as pf

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    failures = []
    # --- index rows ---
    rows = {}
    with open(os.path.join(HERE, "tools", "tag_index.tsv")) as f:
        hdr = f.readline().rstrip("\n").split("\t")
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == len(hdr):
                rows[parts[0]] = dict(zip(hdr, parts))
    print(f"index rows: {len(rows)}")
    for tag, r in rows.items():
        if r["verdict"].startswith("REVIEW"):
            failures.append((tag, f"index verdict {r['verdict']}"))
    # --- F1: manifest + defs coverage + render ---
    manifest = {}
    for line in open(os.path.join(HERE, "gfx", "coa_blocks", "manifest.txt")):
        p = line.split()
        if len(p) == 2: manifest[p[0]] = p[1]
    defs_txt = open(os.path.join(HERE, "gfx", "coa_blocks", "defs.txt")).read()
    defkeys = set(re.findall(r"(?m)^COA (\S+)$", defs_txt))
    for tag in sorted(rows):
        dk = manifest.get(tag)
        if dk is None:
            failures.append((tag, "no manifest entry")); continue
        if dk not in defkeys:
            failures.append((tag, f"defkey {dk} not in defs.txt")); continue
        try:
            cc.render(dk, 192, 128, force_real=(tag != dk))
        except Exception as e:
            failures.append((tag, f"render {dk}: {e}"))
    print(f"F1 manifest+defs+render checked: {len(rows)} tags")
    # --- N1/N2: name bindings + loc resolution ---
    entries = pn.load_entries()
    gen = open(os.path.join(HERE, "customizable_localization", "dynamic_names_flags.txt")).read()
    gen_entries = {}
    for tag, body in re.findall(r"name = ([A-Z0-9_]+)\s*(.*?)(?=\ndefined_text|\Z)", gen, re.S):
        if tag.startswith("flag_") or tag in ("country_name_construction", "country_rank_name"): continue
        gen_entries[tag] = re.findall(r"localisation_key = (\S+)", body)
    mod_loc = pn.load_loc([os.path.join(HERE, "localisation", "dynamic_names_flags_l_english.yml")])
    eu4_loc = pf.load_loc(glob.glob(f"{pf.EU4_GAME}/localisation/*_l_english.yml")) if hasattr(pf, "load_loc") else pn.load_loc(glob.glob(f"{pf.EU4_GAME}/localisation/*_l_english.yml"))
    # independent rebind via porter logic (same rules, recomputed here)
    eu4_names = {}
    for f in glob.glob(f"{pf.EU4_GAME}/common/country_tags/*.txt"):
        for line in open(f, errors="ignore"):
            m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', line)
            if m: eu4_names[m.group(1)] = eu4_loc.get(m.group(1), m.group(2).replace("_", " "))
    eu5_names = {}
    for p in glob.glob(f"{pn.EU5_LOC}/*country_names*_l_english.yml") + glob.glob(f"{pn.MOD_LOC}/*country_names*_l_english.yml"):
        eu5_names.update(pn.load_loc([p]))
    bindings = pn.bind(sorted(eu4_names.keys()), eu4_names, eu5_names, entries)
    constr_tags = set()
    construction = entries.get("country_name_construction")
    if construction:
        for t in pn.texts_of(construction):
            acc = set()
            trig = t.get("trigger")
            if trig: pn.tags_in_trigger(pn.scalar(trig[0]), acc)
            lk = str(pn.scalar(t.get("localization_key", [None])[0])).strip('"') if t.get("localization_key") else ""
            for tg in acc:
                if lk.startswith(f"country_name_construction_{tg}_"):
                    constr_tags.add(tg)
    for tag in sorted(rows):
        bound = bindings.get(tag, (None, None))[0]
        expect = bound is not None or tag in constr_tags
        if expect and tag not in gen_entries:
            # acceptable iff every text was untranslatable/placeholder (porter report mentions tag)
            rep = open(os.path.join(HERE, "tools", "port_names_report.txt")).read()
            if f"{tag}({bound})" not in rep and f"{tag}:" not in rep:
                failures.append((tag, f"name entry missing (bound={bound})"))
        if tag in gen_entries and not expect:
            failures.append((tag, f"name entry unexpected (bound={bound})"))
        for key in gen_entries.get(tag, []):
            for k in (key, key + "_ADJ"):
                if k not in mod_loc and k not in eu4_loc:
                    failures.append((tag, f"unresolved loc {k}"))
    print(f"N1/N2 name bindings checked: {len(gen_entries)} generated entries")
    # --- N3: generated loc values match EU5 sources exactly ---
    eu5_loc = {}
    for p in sorted(glob.glob(f"{pn.EU5_LOC}/*.yml")):
        eu5_loc.update(pn.load_loc([p]))
    for p in sorted(glob.glob(f"{pn.MOD_LOC}/*.yml")):
        eu5_loc.update(pn.load_loc([p]))
    bad_vals = []
    for k, v in mod_loc.items():
        base = k[:-4] if k.endswith("_ADJ") else k
        if k.endswith("_ADJ") and k not in eu5_loc and eu5_loc.get(base) == v:
            continue  # documented _ADJ fallback (noun form)
        if eu5_loc.get(k) != v:
            bad_vals.append(k)
    print(f"N3 loc values vs EU5 sources: {len(mod_loc)} lines, mismatches: {bad_vals[:10]}")
    if bad_vals: failures.append(("loc", f"value mismatches {bad_vals[:5]}"))
    print(f"failures: {len(failures)}")
    for f in failures[:30]: print("FAIL", f)
    print("ALL MAPPINGS VERIFIED" if not failures else "FAILURES ABOVE")
    return 0 if not failures else 1

if __name__ == "__main__":
    sys.exit(main())
