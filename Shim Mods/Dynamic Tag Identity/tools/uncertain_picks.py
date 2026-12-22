#!/usr/bin/env python3
"""Which flags and names depend on something the simulator does not know?

Every condition in trigger_eval.ASSUMED or UNKNOWN is turned around, one
at a time, for every living country at the start and at every bookmark; the
number of states is changed by one. A pick that changes is uncertain: only the
game can confirm it.

Usage: python3 tools/uncertain_picks.py   (writes tools/uncertain_picks.tsv)
"""
import os

import golden
import simulator as sim
import trigger_eval
from eu4_data import HERE
from eu4_state import history_ctx_at

OUT = os.path.join(HERE, "tools", "uncertain_picks.tsv")
_holds = trigger_eval._holds


def _picks(tag, date, turned=None):
    """(flag, name) and the assumed conditions met on the way."""
    met = set()
    def holds(key, value, who, ctx):
        if key == "num_of_states":
            met.add((key, "one less"))
            return _holds(key, value, who, {**ctx, "states": ctx["states"] - (turned == (key, "one less"))})
        unknown = key not in trigger_eval.CONDITIONS and key not in trigger_eval.shared_triggers()
        result = _holds(key, value, who, ctx)
        if unknown or key in trigger_eval.ASSUMED:
            shown = " ".join(str(v[0]) for v in value.values()) if isinstance(value, dict) else str(value)
            met.add((key, shown))
            return result != ((key, shown) == turned)
        return result
    trigger_eval._holds = holds
    try:
        return sim.picks(tag, history_ctx_at(tag, date)), met
    finally:
        trigger_eval._holds = _holds

def uncertain():
    """[(bookmark, tag, condition, value, picks, picks with it turned around)]"""
    out = []
    for mark, date in golden.BOOKMARKS:
        for tag in sorted(history_ctx_at("ENG", date)["existing_tags"]):
            usual, met = _picks(tag, date)
            for atom in sorted(met):
                other, _ = _picks(tag, date, atom)
                if other != usual:
                    out.append((mark, tag, *atom, *usual, *other))
    return out

def main():
    rows = uncertain()
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("bookmark\ttag\tcondition\tvalue\tflag\tname\tother_flag\tother_name\n")
        f.writelines("\t".join(row) + "\n" for row in rows)
    print(f"{len(rows)} uncertain picks -> {OUT}")

if __name__ == "__main__":
    main()
