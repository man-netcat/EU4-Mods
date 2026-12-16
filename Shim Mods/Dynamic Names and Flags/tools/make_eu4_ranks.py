#!/usr/bin/env python3
"""Generate tools/eu4_ranks.txt: EU4 tag -> EU4 in-engine country rank
(0 county, 1 duchy, 2 kingdom, 3 empire) at game start, extracted from a
dynamic_names_flags.log produced by a launch with DYN_RANK_DUMP=1 (shim logs the
raw country+0x2838 rank field per tag on first resolve). This is the
EU4-native rank the simulator must mirror -- NOT EU5 setup ranks.

Usage: DYN_VERIFY_ALL=1 DYN_RANK_DUMP=1 run-eu4.sh ... (save load),
then: python3 tools/make_eu4_ranks.py [logfile]
"""
import os, re, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    logpath = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/dynamic_names_flags.log")
    ranks = {}
    for line in open(logpath, errors="ignore"):
        m = re.search(r"rank-dump: (\S+) (\d+)", line)
        if m:
            ranks[m.group(1)] = int(m.group(2))
    out = os.path.join(HERE, "tools", "eu4_ranks.txt")
    with open(out, "w") as f:
        for tag in sorted(ranks):
            f.write(f"{tag} {ranks[tag]}\n")
    print(f"wrote {out}: {len(ranks)} tags from {logpath}")

if __name__ == "__main__":
    main()
