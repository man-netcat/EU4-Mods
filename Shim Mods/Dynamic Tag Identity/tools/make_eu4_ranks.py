#!/usr/bin/env python3
"""Write tools/eu4_ranks.txt: the rank that every country starts the game with
(0 county .. 3 empire), which the shim compares the live rank with.

The ranks come from the game: launch with DYN_VERIFY_ALL=1 DYN_RANK_DUMP=1,
load the 1444 start, and give the log. Without a log the ranks from the last
one are kept. Tags that the game did not list, such as those of a companion
mod added since, get the rank of their history file.

Usage: python3 tools/make_eu4_ranks.py [dynname_core.log]
"""
import os, re, sys

from eu4_data import HERE
from eu4_state import EU4_RANKS, history_ctx
from tag_bindings import TAG_INDEX

OUT = os.path.join(HERE, "tools", "eu4_ranks.txt")


def main():
    ranks = dict(EU4_RANKS)
    if len(sys.argv) > 1:
        with open(sys.argv[1], errors="ignore") as f:
            ranks = {tag: int(rank) for tag, rank in re.findall(r"rank-dump: (\S+) (\d+)", f.read())}
    missing = [t for t in TAG_INDEX if t not in ranks]
    ranks.update({t: history_ctx(t)["rank"] for t in missing})
    with open(OUT, "w", newline="\n") as f:
        f.writelines(f"{tag} {rank}\n" for tag, rank in sorted(ranks.items()))
    print(f"wrote {OUT}: {len(ranks)} tags, {len(missing)} from history files")

if __name__ == "__main__":
    main()
