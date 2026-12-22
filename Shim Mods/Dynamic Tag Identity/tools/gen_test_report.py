#!/usr/bin/env python3
"""Write tools/test_report.txt: the situation of every country at every vanilla
bookmark, the entries that apply to it, and its flag and name.

Usage: python3 tools/gen_test_report.py
"""
import os

import golden
import simulator as sim
from eu4_data import HERE
from name_sources import eu4_names

OUT = os.path.join(HERE, "tools", "test_report.txt")
HEADER = """\
Bookmark report: situation -> flag and name per tag per bookmark.
Situations come from EU4's dated history files; provinces and development stay as in 1444.
Expected results: tools/bookmark_picks.tsv and tools/expected_picks.tsv (tools/golden.py).
"""


def main():
    lines = [HEADER]
    for mark, date in golden.BOOKMARKS:
        lines.append("=== {} ({}-{:02d}-{:02d}) ===".format(mark, *date))
        for tag in eu4_names():
            ctx = sim.history_ctx_at(tag, date)
            name = sim.name_of(tag, ctx)
            lines.append(f"{tag} {golden.describe(ctx)} flavour={name.flavour_key or '-'}"
                         f" rankkey={name.rank_key or '-'} prefix={name.prefix_key or '-'}"
                         f" constr={name.construction or '-'} flag={sim.flag_of(tag, ctx)} => {name.full}")
        lines.append("")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"wrote {OUT}: {len(lines)} lines")

if __name__ == "__main__":
    main()
