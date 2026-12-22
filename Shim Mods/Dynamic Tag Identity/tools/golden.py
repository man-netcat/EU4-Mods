#!/usr/bin/env python3
"""The golden picks: the reviewed flag and name of every country at the start
(expected_picks.tsv) and at every vanilla bookmark (bookmark_picks.tsv).

Usage: python3 tools/golden.py           compare
       python3 tools/golden.py --write   record again, after reviewing the changes
"""
import os, sys

import simulator as sim
from eu4_data import HERE
from name_sources import eu4_names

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
DATES = dict(BOOKMARKS)
START_PICKS = os.path.join(HERE, "tools", "expected_picks.tsv")
BOOKMARK_PICKS = os.path.join(HERE, "tools", "bookmark_picks.tsv")


def _rows(path):
    with open(path, encoding="utf-8") as f:
        return [line.rstrip("\n").split("\t") for line in f][1:]

def start_picks():
    """tag -> (flag, name)"""
    return {tag: (flag, name) for tag, flag, name in _rows(START_PICKS)}

def bookmark_picks():
    """(tag, bookmark) -> (flag, name)"""
    return {(tag, mark): (flag, name) for tag, mark, flag, name in _rows(BOOKMARK_PICKS)}

def picks_at(tag, mark):
    return sim.picks(tag, sim.history_ctx_at(tag, DATES[mark]))

def start_now():
    """tag -> its (flag, name) at the start."""
    return {tag: picks_at(tag, BOOKMARKS[0][0]) for tag in eu4_names()}

def describe(ctx):
    facts = " ".join(f"{k}={ctx.get(k)}" for k in ("gov", "rank", "culture", "religion", "dynasty"))
    return f"{facts} reforms=[{','.join(sorted(ctx['reforms']))}]"

def changes():
    """[(where, golden pick, pick now)] that differ."""
    golden = [((tag, "start"), tag, BOOKMARKS[0][0], pick) for tag, pick in start_picks().items()]
    golden += [((tag, mark), tag, mark, pick) for (tag, mark), pick in bookmark_picks().items()]
    now = {(tag, mark): picks_at(tag, mark) for tag, mark in {(t, m) for _, t, m, _ in golden}}
    return [(where, pick, now[tag, mark]) for where, tag, mark, pick in golden if now[tag, mark] != pick]

def _in_order(old, now):
    """The keys of now; those of the old file keep their place."""
    return [k for k in old if k in now] + [k for k in now if k not in old]

def write():
    first, tags = BOOKMARKS[0][0], eu4_names()
    start, marks = ["tag\tflag_key\tfinal_name"], ["tag\tbookmark\tflag\tname"]
    for tag in _in_order(start_picks(), tags):
        start.append("\t".join((tag, *picks_at(tag, first))))
    for tag, mark in _in_order(bookmark_picks(), {(tag, mark): 0 for mark, _ in BOOKMARKS for tag in tags}):
        marks.append("\t".join((tag, mark, *picks_at(tag, mark))))
    for path, lines in ((START_PICKS, start), (BOOKMARK_PICKS, marks)):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")

def main():
    differing = changes()
    for where, old, new in differing:
        print(*where, old, "->", new)
    print(f"{len(differing)} of {len(start_picks()) + len(bookmark_picks())} golden picks differ")
    if "--write" in sys.argv:
        write()
        return 0
    return bool(differing)

if __name__ == "__main__":
    sys.exit(main())
