#!/usr/bin/env python3
"""Write tools/audit_strings.tsv: how the name of every country comes about at
the start.

Usage: python3 tools/audit_strings.py
"""
import os

import golden
import simulator as sim
from eu4_data import HERE
from name_sources import eu4_names

COLUMNS = ("base", "adjective", "rank_key", "title", "construction", "full")
OUT = os.path.join(HERE, "tools", "audit_strings.tsv")


def main():
    lines = ["\t".join(("tag", *COLUMNS, "situation"))]
    for tag in eu4_names():
        ctx = sim.history_ctx(tag)
        name = sim.name_of(tag, ctx)
        lines.append("\t".join((tag, *(getattr(name, c) for c in COLUMNS), golden.describe(ctx))))
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"wrote {OUT}: {len(lines) - 1} tags")

if __name__ == "__main__":
    main()
