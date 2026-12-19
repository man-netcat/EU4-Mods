#!/usr/bin/env python3
"""Generate tools/test_report.txt: every bookmark test case as
conditions -> outcome, one line per tag per bookmark date:

  TAG gov=.. rank=.. culture=.. religion=.. dynasty=.. reforms=[..]
      flavour=.. rankkey=.. prefix=.. constr=.. flag=.. => FINAL NAME

Conditions come from EU4 dated history (audit_strings.history_ctx_at);
flavour/rank/prefix keys are evaluated on the simulate_name-adjusted
ctx (implicit mechanic reforms, county demotion, rank floors);
final name + flag defkey via the same simulator/manifest logic as
tests/test_bookmarks.py. Spot tests with explicit contexts (1792
theocracy/emperor cases) live in tests/test_bookmarks.py itself.
Run from mod root: python3 tools/gen_test_report.py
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

def adjusted_ctx(tag, ctx):
    """Mirror simulate_name's ctx adjustments (audit_strings.py)."""
    ctx = dict(ctx)
    if ctx.get("gov") == "monarchy":
        ctx["reforms"] = set(ctx.get("reforms", set())) | {"monarchy_mechanic"}
    if tag == "JAP":
        ctx["reforms"] = set(ctx.get("reforms", set())) | {"shogunate"}
    if ctx.get("gov") == "tribal":
        ctx["reforms"] = set(ctx.get("reforms", set())) | {"tribe_mechanic"}
    gnkey = A.eu4_govname_key(tag, ctx)
    if ctx["rank"] == 1 and gnkey == "COUNTY":
        ctx["rank"] = 0
    if tag in A.RANK_FLOORS:
        ctx["rank"] = max(ctx["rank"], A.RANK_FLOORS[tag])
    return ctx

def main():
    entries, loc_of, dyn_loc = A.load_name_simulator()
    flag_entries = V.load_entries(os.path.join(HERE, "customizable_localization/dynamic_flags_eu5.txt"))
    manifest = V.load_manifest()
    tags = tag_list()
    out = []
    out.append("Bookmark test report: conditions -> outcome per tag per bookmark date.")
    out.append("Conditions: EU4 dated history attributes (govform/rank/culture/religion/dynasty/reforms) via audit_strings.history_ctx_at;")
    out.append("province ownership/dev stay at 1444 values. flavour/rank/prefix/constr keys evaluated on the simulate_name-adjusted ctx.")
    out.append("Final name via audit_strings.simulate_name; flag via dynamic flag entry at virtual flag rank, else manifest defkey (_template stripped).")
    out.append("Golden: tools/bookmark_picks.tsv (tests/test_bookmarks.py). 1444 golden: tools/expected_picks.tsv.")
    out.append("")
    for label, ymd in BOOKMARKS:
        out.append(f"=== {label} ({ymd[0]}-{ymd[1]:02d}-{ymd[2]:02d}) ===")
        for tag in tags:
            ctx = A.history_ctx_at(tag, ymd)
            actx = adjusted_ctx(tag, ctx)
            final, base_name, _adj, rkey, _rtext, ckey = A.simulate_name(
                tag, ctx, entries, loc_of, dyn_loc)
            flavour = A.entry_key(entries.get("country_flavor"), tag, actx)
            prefixk = A.entry_key(entries.get("country_flavor_prefix"), tag, actx)
            entry = flag_entries.get("flag_" + tag)
            fctx = dict(ctx)
            fctx["rank"] = A.virtual_flag_rank(tag, ctx["rank"], ctx.get("dev", 0))
            dyn = A.entry_key(entry, tag, fctx) if entry else ""
            flag = dyn if dyn and dyn != tag else manifest.get(tag, tag)
            if flag.endswith("_template"):
                flag = flag[:-9]
            reforms = ",".join(sorted(ctx.get("reforms") or []))
            out.append(
                f"{tag} gov={ctx.get('gov')} rank={ctx.get('rank')} culture={ctx.get('culture')} "
                f"religion={ctx.get('religion')} dynasty={ctx.get('dynasty')} reforms=[{reforms}] "
                f"flavour={flavour or '-'} rankkey={rkey or '-'} prefix={prefixk or '-'} "
                f"constr={ckey or '-'} flag={flag} => {final}")
        out.append("")
    path = os.path.join(HERE, "tools", "test_report.txt")
    open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print(f"wrote {path}: {len(out)} lines")

if __name__ == "__main__":
    main()
