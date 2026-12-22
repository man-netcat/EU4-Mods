#!/usr/bin/env python3
"""Compare what the game showed with the golden picks of the start.

Usage: DYN_VERIFY_ALL=1 when launching, load the 1444 start, then
       python3 tools/verify_all_tags.py [dynname_core.log]
The offline comparison is tools/golden.py.
"""
import os, re, sys

import golden

NAME = re.compile(r"\] tag (\w+) -> key \S+ \(name '(.*)'\)$")
FLAG = re.compile(r"\] flag tag (\w+) -> (?:(?:custom|atlas) (\S+)|key (\S+) \(fakeIdx)")


def ingame_picks(log):
    """tag -> [flag or None, name or None], the last one logged."""
    picks = {}
    with open(log, errors="ignore") as f:
        for line in f:
            if m := NAME.search(line):
                picks.setdefault(m[1], [None, None])[1] = m[2]
            elif m := FLAG.search(line):
                picks.setdefault(m[1], [None, None])[0] = m[2] or m[3]
    return picks

def main():
    log = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/dynname_core.log")
    seen, expected = ingame_picks(log), golden.start_picks()
    bad = 0
    for tag in sorted(expected):
        got = seen.get(tag)
        if got is None or tuple(got) != expected[tag]:
            bad += got is not None
            print(tag, "expected", expected[tag], "got", tuple(got) if got else "nothing in the log")
    print(f"{len(seen.keys() & expected.keys())}/{len(expected)} tags in the log, {bad} differ")
    return bool(bad or not seen)

if __name__ == "__main__":
    sys.exit(main())
