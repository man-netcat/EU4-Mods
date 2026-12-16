#!/usr/bin/env python3
"""Generate tools/setup_ranks.txt: EU4 tag -> EU5 setup rank tier (0-3)
of its bound code (tools/tag_index.tsv), from EU5-1444 setup
10_countries.txt country_rank fields (vanilla setup as fallback), plus
formable-established ranks (set_country_rank_effect in formable
definitions, e.g. MUG_f -> empire) for codes with no setup entry.

The shim uses this as the effective-rank floor for name/flag evaluation
(EU5 tier at game start when EU4's government_rank field is lower:
SWE/NOR kingdom, MUG empire) and to re-evaluate bishopric rank texts
(EU4's rank field does not distinguish EU5 county bishoprics
(Strasbourg, Bamberg) from duchy bishoprics (Trier, Mainz)).

Run from mod root: python3 tools/make_setup_ranks.py
"""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import port_eu5_flags as pf

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _brace_body(s, start):
    d = 0; in_str = False
    for k in range(start, len(s)):
        c = s[k]
        if c == '"': in_str = not in_str
        elif not in_str:
            if c == "{": d += 1
            elif c == "}":
                d -= 1
                if d == 0: return s[start+1:k]
    return ""

def formable_ranks():
    """EU5 code -> rank tier established by its formable definition
    (set_country_rank_effect), EU5-1444 overriding vanilla."""
    out = {}
    tier = {"county": 0, "duchy": 1, "kingdom": 2, "empire": 3}
    for root in (f"{pf.EU5_GAME}/in_game/common/formable_countries",
                 f"{pf.EU5_MOD}/in_game/common/formable_countries"):
        for p in sorted(glob.glob(root + "/*.txt")):
            try: s = open(p, encoding="utf-8-sig", errors="ignore").read()
            except OSError: continue
            s = re.sub(r"(?m)#.*$", "", s)
            for m in re.finditer(r"(?m)^(?:REPLACE:)?([A-Z]{2,4})_f\s*=\s*\{", s):
                body = _brace_body(s, s.find("{", m.start()))
                rm = re.search(r"set_country_rank_effect\s*=\s*\{\s*rank\s*=\s*country_rank:rank_(county|duchy|kingdom|empire)", body)
                if rm:
                    out[m.group(1)] = tier[rm.group(1)]
    return out

def main():
    info = pf.setup_country_info()
    index = {}
    with open(os.path.join(HERE, "tools", "tag_index.tsv")) as f:
        hdr = f.readline().rstrip("\n").split("\t")
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) == len(hdr):
                index[p[0]] = dict(zip(hdr, p))
    frank = formable_ranks()
    lines = []
    for tag in sorted(index):
        code = index[tag].get("bound", tag)
        rank = info.get(code, {}).get("rank")
        if rank is None:
            rank = info.get(code.split("_")[0], {}).get("rank")
        if rank is None and code not in info and code.split("_")[0] not in info:
            # Formable-established rank only for codes with no setup entry
            # at all (e.g. MUG); starting countries with a rankless setup
            # entry (e.g. CHS) must not inherit their formable's tier.
            rank = frank.get(code) or frank.get(code.split("_")[0]) or frank.get(tag)
        if rank is None:
            # Bishopric setup countries with no explicit country_rank
            # (e.g. TNT Trent: catholic_bishopric include, tiny 3-location
            # core) default to county tier in EU5 -> Prince-Bishopric, not
            # duchy-tier Prince-Archbishopric. Known duchy/kingdom
            # bishoprics carry explicit rank lines and never reach here.
            _inc = " ".join(info.get(code, {}).get("includes", []) +
                            info.get(code.split("_")[0], {}).get("includes", [])).lower()
            if "bishopric" in _inc:
                rank = 0
        if rank is not None:
            lines.append(f"{tag} {rank}")
    out = os.path.join(HERE, "tools", "setup_ranks.txt")
    with open(out, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"wrote {out}: {len(lines)} tags")

if __name__ == "__main__":
    main()
