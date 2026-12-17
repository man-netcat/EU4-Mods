#!/usr/bin/env python3
"""Generate tools/eu4ctx_stems.txt: flag stems whose shipped TGA is the
reverted pre-breakage EU4 art (tag_index source=template-EU4ctx and
defkey==stem, mirroring the skip condition in build_flag_tgas.py).
The shim excludes these stems from on-demand composition so their
preserved EU4 art keeps rendering via the atlas path.

Run from mod root: python3 tools/make_eu4ctx_list.py
"""
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    index = {}
    with open(os.path.join(HERE, "tools", "tag_index.tsv")) as f:
        hdr = f.readline().rstrip("\n").split("\t")
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) == len(hdr):
                index[p[0]] = dict(zip(hdr, p))
    stems = []
    for line in open(os.path.join(HERE, "tools/flag_manifest.txt")):
        parts = line.split()
        if len(parts) != 2:
            continue
        stem, defkey = parts
        ix = index.get(stem)
        if ix and ix.get("source") == "template-EU4ctx" and ix.get("defkey") == stem:
            stems.append(stem)
    stems = sorted(set(stems))
    out = os.path.join(HERE, "tools", "eu4ctx_stems.txt")
    with open(out, "w") as f:
        f.write("\n".join(stems) + "\n")
    print(f"wrote {out}: {len(stems)} stems")

if __name__ == "__main__":
    main()
