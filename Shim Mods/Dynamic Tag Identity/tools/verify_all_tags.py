#!/usr/bin/env python3
"""Compare what the game showed with what the simulator says, for every living
country at a bookmark.

Usage: DYN_VERIFY_ALL=1 when launching, start a new game at the bookmark and
       stay paused on the first day, then
       python3 tools/verify_all_tags.py [dynname_core.log] [bookmark]
The offline comparison is tools/golden.py.
"""
import os, re, sys

import golden
import simulator as sim
from eu4_data import HERE

NAME = re.compile(r"tag (\w+) -> key \S+ \(name '(.*)'\)\s*$")
FLAG = re.compile(r"flag tag (\w+) -> (?:(?:custom|atlas)|key) ([^\s:]+)")


def _transliterated(name):
    """The name as the shim gives it to EU4's font (transliterate.cpp)."""
    with open(os.path.join(HERE, "tools", "translit.txt"), encoding="utf-8") as f:
        table = {int(k): v for k, _, v in (line.rstrip("\r\n").partition("\t") for line in f) if k.isdigit()}
    return "".join(c if ord(c) <= 255 else table.get(ord(c), "") for c in name)

def ingame_picks(log):
    """tag -> [flag file or None, name or None], the last one logged."""
    picks = {}
    with open(log, encoding="latin-1") as f:
        for line in f:
            if m := FLAG.search(line):
                picks.setdefault(m[1], [None, None])[0] = m[2]
            elif m := NAME.search(line):
                picks.setdefault(m[1], [None, None])[1] = m[2]
    return picks

def differences(seen, mark):
    """[(tag, "flag" or "name", simulator, game)]; the log leaves out a flag
    or name that the engine itself decides."""
    out, shipped = [], sim.flag_manifest()
    for tag in sorted(set(seen) & sim.history_ctx_at("ENG", golden.DATES[mark])["existing_tags"]):
        flag, name = golden.picks_at(tag, mark)
        got_flag, got_name = seen[tag]
        if got_flag and shipped.get(got_flag, got_flag) != shipped.get(flag, flag):
            out.append((tag, "flag", flag, got_flag))
        if got_name and got_name != _transliterated(name):
            out.append((tag, "name", name, got_name))
    return out

def main():
    args = [a for a in sys.argv[1:] if a not in golden.DATES]
    mark = next((a for a in sys.argv[1:] if a in golden.DATES), golden.BOOKMARKS[0][0])
    seen = ingame_picks(args[0] if args else os.path.expanduser("~/dynname_core.log"))
    living = sim.history_ctx_at("ENG", golden.DATES[mark])["existing_tags"]
    differing = differences(seen, mark)
    for tag, what, simulated, game in differing:
        print(f"{tag} {what}: simulator {simulated!r}, game {game!r}")
    print(f"{mark}: {len(living & set(seen))} of {len(living)} living countries in the log, {len(differing)} differ")
    return bool(differing or not seen)

if __name__ == "__main__":
    sys.exit(main())
