#!/usr/bin/env python3
"""Generate tools/bookmark_picks.tsv: simulator (flag, name) picks for
every EU4 tag at every vanilla bookmark date, using dated EU4 history
attributes (audit_strings.history_ctx_at). Golden file for
tests/test_bookmarks.py; regenerate only after manually reviewing the
changed-vs-1444 cases printed below against EU5/EU5-1444 sources.
Run from mod root: python3 tools/gen_bookmark_picks.py
"""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_strings as A
import verify_all_tags as V
import port_eu5_flags as pf

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BOOKMARKS = [
    ("rise_of_the_ottomans", (1444, 11, 11)),
    ("fall_of_byzantium", (1453, 5, 29)),
    ("a_new_world", (1492, 1, 1)),
    ("league_of_cambrai", (1508, 12, 10)),
    ("eighty_years_war", (1579, 1, 23)),
    ("thirty_years_war", (1618, 5, 23)),
    ("spanish_succession", (1701, 9, 1)),
    ("quadruple_alliance", (1718, 12, 17)),
    ("seven_years_war", (1756, 5, 15)),
    ("american_independence", (1776, 7, 4)),
    ("french_revolution", (1789, 7, 14)),
    ("revolutionary_france", (1792, 9, 21)),
]

def tag_list():
    tags = []
    for fpath in sorted(glob.glob(f"{pf.EU4_GAME}/common/country_tags/*.txt")):
        for line in open(fpath, errors="ignore"):
            m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', line)
            if m and m.group(1) not in tags:
                tags.append(m.group(1))
    for _t in getattr(pf, "HISTORICAL_BOUND", []):
        if _t not in tags:
            tags.append(_t)
    return tags

def main():
    entries, loc_of, dyn_loc = A.load_name_simulator()
    flag_entries = V.load_entries(os.path.join(HERE, "customizable_localization/dynamic_flags_eu5.txt"))
    manifest = V.load_manifest()
    tags = tag_list()
    rows = ["tag\tbookmark\tflag\tname"]
    changed = []
    base = {}
    for label, ymd in BOOKMARKS:
        for tag in tags:
            ctx = A.history_ctx_at(tag, ymd)
            name = A.simulate_name(tag, ctx, entries, loc_of, dyn_loc)[0]
            entry = flag_entries.get("flag_" + tag)
            fctx = dict(ctx); fctx["rank"] = A.virtual_flag_rank(tag, ctx["rank"], ctx.get("dev", 0))
            dyn = A.entry_key(entry, tag, fctx) if entry else ""
            flag = dyn if dyn and dyn != tag else manifest.get(tag, tag)
            if flag.endswith("_template"):
                flag = flag[:-9]
            rows.append(f"{tag}\t{label}\t{flag}\t{name}")
            if label == "rise_of_the_ottomans":
                base[tag] = (flag, name)
            elif base.get(tag) != (flag, name):
                changed.append((label, tag, base.get(tag), (flag, name)))
    out = os.path.join(HERE, "tools", "bookmark_picks.tsv")
    open(out, "w", encoding="utf-8").write("\n".join(rows) + "\n")
    print(f"wrote {out}: {len(rows) - 1} picks, {len(changed)} changed vs 1444")
    for c in changed:
        print("CHANGED", c)

if __name__ == "__main__":
    main()
