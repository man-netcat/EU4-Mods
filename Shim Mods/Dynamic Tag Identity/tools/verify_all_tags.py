#!/usr/bin/env python3
"""Compare what the game showed with what the simulator says, for every living
country at a bookmark.

Usage: python3 tools/verify_all_tags.py [--write] [dynname_core.log] [bookmark]

tools/capture_engine_log.sh does all of it: it starts the game at a bookmark
and records the picks in tests/engine_picks/ (--write). By hand: launch with
DYN_VERIFY_ALL=1, start a new game at the bookmark and stay paused.
"""
import os, re, sys

import golden
import simulator as sim
from eu4_data import HERE

NAME = re.compile(r"tag (\w+) -> key \S+ \(name '(.*)'\)\s*$")
FLAG = re.compile(r"flag tag (\w+) -> (?:(?:custom|atlas)|key) ([^\s:]+)")


ENGINE = "(the engine's own)"
ENGINE_PICKS = os.path.join(HERE, "tests", "engine_picks")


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

def recorded(mark):
    """The picks of an earlier capture, as ingame_picks gives them."""
    with open(os.path.join(ENGINE_PICKS, mark + ".tsv"), encoding="utf-8") as f:
        rows = [line.rstrip("\n").split("\t") for line in f][1:]
    return {tag: [flag or None, name or None] for tag, flag, name in rows}

def record(seen, mark):
    living = sim.history_ctx_at("ENG", golden.DATES[mark])["existing_tags"]
    with open(os.path.join(ENGINE_PICKS, mark + ".tsv"), "w", encoding="utf-8") as f:
        f.write("tag\tflag_file\tname\n")  # no name: the engine's own
        f.writelines("\t".join((tag, *(pick or "" for pick in seen[tag]))) + "\n" for tag in sorted(living & set(seen)))

def waivers():
    """(bookmark, tag, "flag" or "name") -> why the game may differ."""
    with open(os.path.join(HERE, "tools", "engine_waivers.tsv"), encoding="utf-8") as f:
        rows = [line.rstrip("\n").split("\t") for line in f][1:]
    return {(mark, tag, what): cause for mark, tag, what, cause in rows}

def _shipped():
    """The tags that the shim has a flag for. It logs nothing for the others:
    the game shows their own <TAG>.tga."""
    with open(os.path.join(HERE, "tools", "flag_manifest.txt"), encoding="utf-8") as f:
        return {line.split()[0] for line in f if line.strip()}

def differences(seen, mark):
    """[(tag, "flag" or "name", simulator, game)] for the countries in the log.
    The shim logs no name when it leaves the engine's own: the plain one."""
    out, shipped = [], _shipped()
    for tag in sorted(set(seen) & sim.history_ctx_at("ENG", golden.DATES[mark])["existing_tags"]):
        ctx = sim.history_ctx_at(tag, golden.DATES[mark])
        flag, name = sim.flag_file(tag, ctx), sim.name_of(tag, ctx)
        got_flag, got_name = seen[tag]
        if got_flag != flag and (got_flag or flag != tag or tag in shipped):
            out.append((tag, "flag", flag, got_flag or ENGINE))
        if got_name != _transliterated(name.full) and (got_name or name.full != name.base):
            out.append((tag, "name", name.full, got_name or ENGINE))
    return out

def main():
    args = [a for a in sys.argv[1:] if a not in golden.DATES and a != "--write"]
    mark = next((a for a in sys.argv[1:] if a in golden.DATES), golden.BOOKMARKS[0][0])
    seen = ingame_picks(args[0] if args else os.path.expanduser("~/dynname_core.log"))
    living, known = sim.history_ctx_at("ENG", golden.DATES[mark])["existing_tags"], waivers()
    if "--write" in sys.argv:
        record(seen, mark)
    differing = differences(seen, mark)
    for tag, what, simulated, game in differing:
        print(f"{mark} {tag} {what}: simulator {simulated!r}, game {game!r}", known.get((mark, tag, what), ""))
    print(f"{mark}: {len(living & set(seen))} of {len(living)} living countries in the log, {len(differing)} differ")
    return bool(differing or not seen)

if __name__ == "__main__":
    sys.exit(main())
