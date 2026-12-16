#!/usr/bin/env python3
"""Verify ported dynamic country names end-to-end.

For each EU4 tag:
 1. binding: entry present iff EU5/1444 has a country-name entry for the
    bound EU5 code (same binding logic as the porter), unless every text
    was untranslatable (then absent is correct; checked against porter logic
    via report file existence)
 2. every localisation_key (and _ADJ) in the generated entry resolves in
    the mod loc file or EU4 vanilla loc
Launch error.log is checked by verify_dynamic.py (shared log).

Usage: python3 tools/verify_names.py
"""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import port_eu5_names as pn
import port_eu5_flags as pf

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    entries = pn.load_entries()
    eu4_loc = pn.load_loc(glob.glob(f"{pf.EU4_GAME}/localisation/*_l_english.yml"))
    eu4_names = {}
    for f in glob.glob(f"{pf.EU4_GAME}/common/country_tags/*.txt"):
        for line in open(f, errors="ignore"):
            m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', line)
            if m: eu4_names[m.group(1)] = eu4_loc.get(m.group(1), m.group(2).replace("_", " "))
    eu5_names = {}
    for p in glob.glob(f"{pn.EU5_LOC}/*country_names*_l_english.yml") + glob.glob(f"{pn.MOD_LOC}/*country_names*_l_english.yml"):
        eu5_names.update(pn.load_loc([p]))
    bindings = pn.bind(sorted(eu4_names.keys()), eu4_names, eu5_names, entries)
    # construction-only tags (no per-tag entry but construction texts)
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
    gen = open(os.path.join(HERE, "customizable_localization", "dynamic_names_flags.txt")).read()
    gen_entries = {}
    for tag, body in re.findall(r"name = ([A-Z0-9_]+)\s*(.*?)(?=\ndefined_text|\Z)", gen, re.S):
        if tag.startswith("flag_") or tag in ("country_name_construction", "country_rank_name"): continue
        gen_entries[tag] = re.findall(r"localisation_key = (\S+)", body)
    mod_loc = pn.load_loc([os.path.join(HERE, "localisation", "dynamic_names_flags_l_english.yml")])
    failures = []
    for tag in sorted(eu4_names):
        code, entry = bindings[tag]
        expect = entry is not None or tag in constr_tags
        have = tag in gen_entries
        if expect and not have:
            # acceptable iff every text was untranslatable (porter report mentions tag)
            rep = open(os.path.join(HERE, "tools", "port_names_report.txt")).read()
            if f"{tag}({code})" not in rep and f"{tag}:" not in rep:
                failures.append((tag, f"missing entry bound={code}"))
        if have and not expect:
            failures.append((tag, "unexpected entry"))
        for key in gen_entries.get(tag, []):
            for k in (key, key + "_ADJ"):
                if k not in mod_loc and k not in eu4_loc:
                    failures.append((tag, f"unresolved loc {k}"))
    print(f"generated name entries: {len(gen_entries)}")
    print(f"failures: {len(failures)} {failures[:20]}")
    print("ALL NAMES VERIFIED" if not failures else "FAILURES ABOVE")
    return 0 if not failures else 1

if __name__ == "__main__":
    sys.exit(main())
