#!/usr/bin/env python3
"""Write tools/eu4ctx_stems.txt: flag files that keep EU4's own art, because
the arms are not in EU5 (tag_index.tsv: template-EU4ctx).

Usage: python3 tools/make_eu4ctx_list.py
"""
import os

from eu4_data import HERE
from tag_bindings import TAG_INDEX

OUT = os.path.join(HERE, "tools", "eu4ctx_stems.txt")

def main():
    stems = sorted(tag for tag, row in TAG_INDEX.items()
                   if row["source"] == "template-EU4ctx" and row["defkey"] == tag)
    with open(OUT, "w", newline="\n") as f:
        f.writelines(stem + "\n" for stem in stems)
    print(f"wrote {OUT}: {len(stems)} files")

if __name__ == "__main__":
    main()
