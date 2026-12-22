#!/usr/bin/env python3
"""Write tools/setup_ranks.txt: the rank (0 county .. 3 empire) that the EU5
country of every EU4 tag starts with, or is formed with. The shim uses it to
turn EU4 ranks into EU5's: Strasbourg is a county bishopric, Trier a duchy.

Usage: python3 tools/make_setup_ranks.py
"""
import glob, os

from eu4_data import HERE
from eu5_data import EU5_GAME, EU5_MOD, setup_country_info
from parse_eu5 import parse_file
from tag_bindings import TAG_INDEX

OUT = os.path.join(HERE, "tools", "setup_ranks.txt")
TIERS = {f"country_rank:rank_{name}": i for i, name in enumerate(("county", "duchy", "kingdom", "empire"))}


def _formed_rank(node):
    """The rank that a formable's effects give, or None."""
    for key, values in node.items():
        for value in values:
            if isinstance(value, dict):
                rank = TIERS.get(value["rank"][0]) if key == "set_country_rank_effect" else _formed_rank(value)
                if rank is not None:
                    return rank
    return None

def formable_ranks():
    """EU5 code -> rank it is formed with. The mod replaces formables."""
    out = {}
    for root in (EU5_GAME, EU5_MOD):
        for path in sorted(glob.glob(f"{root}/in_game/common/formable_countries/*.txt")):
            for name, (formable, *_) in parse_file(path).items():
                name = name.removeprefix("REPLACE:")
                if name.endswith("_f") and isinstance(formable, dict):
                    rank = _formed_rank(formable)
                    if rank is not None:
                        out[name[:-2]] = rank
    return out

def setup_rank(tag, code, formed):
    codes = dict.fromkeys((code, code.split("_")[0]))
    setups = [setup_country_info()[c] for c in codes if c in setup_country_info()]
    for setup in setups:
        if "rank" in setup:
            return setup["rank"]
    if not setups:  # never there at the start
        return next((formed[c] for c in (*codes, tag) if c in formed), None)
    # A bishopric without a rank is a county (Trent).
    return 0 if any("bishopric" in i for s in setups for i in s["includes"]) else None

def main():
    formed = formable_ranks()
    ranks = {tag: setup_rank(tag, row["bound"], formed) for tag, row in sorted(TAG_INDEX.items())}
    lines = [f"{tag} {rank}\n" for tag, rank in ranks.items() if rank is not None]
    with open(OUT, "w", newline="\n") as f:
        f.writelines(lines)
    print(f"wrote {OUT}: {len(lines)} tags")

if __name__ == "__main__":
    main()
