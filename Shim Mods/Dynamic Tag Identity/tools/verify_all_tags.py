#!/usr/bin/env python3
"""Verify flag + name picks for every EU4 tag at game start (1444).

Offline mode (default): evaluates the generated defined_text entries in
the same simulator context as tools/audit_strings.py (EU4 history at
1444 + EU5 setup-rank bishopric adjustment) and prints per-tag:
    tag  flag_key  final_name
Compares against tools/expected_picks.tsv golden file; exits nonzero
listing every mismatching tag immediately.

In-game mode (--ingame [logfile]): parses a dynname_core.log produced by
a launch with DYN_VERIFY_ALL-style resolution (normal frontend/in-game
evaluations) and compares those picks against the same golden file.

Usage:
    python3 tools/verify_all_tags.py [--write-golden] [--ingame LOG]
"""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import port_eu5_flags as pf
import port_eu5_names as pn
import audit_strings as A

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLDEN = os.path.join(HERE, "tools", "expected_picks.tsv")

def load_entries(path):
    gen = pf.parse_file(path)
    entries = {}
    for v in gen.get("defined_text", []):
        if not isinstance(v, dict):
            continue
        nm = v.get("name")
        if nm:
            entries[str(A.scalar(nm[0])).strip('"')] = v
    return entries

def load_manifest():
    man = {}
    with open(os.path.join(HERE, "tools/flag_manifest.txt")) as f:
        for line in f:
            p = line.split()
            if len(p) == 2:
                man[p[0]] = p[1]
    return man

def load_defs_keys():
    # Include shipped aliases of scripted EU5 defs and the plain keys of
    # generated templates, whose manifest keys carry a _template suffix.
    import coa_compose as _cc
    keys = set(_cc.load_defs().keys())
    try:
        for line in open(os.path.join(HERE, "tools/flag_manifest.txt")):
            p = line.split()
            if len(p) == 2:
                stem, v = p
                if v in keys:
                    keys.add(stem)
                keys.add(v[:-9] if v.endswith("_template") else v)
    except OSError:
        pass
    return keys

def offline_picks():
    """tag -> (flag_key, final_name) via simulator evaluation."""
    # Names: reuse audit_strings.main() machinery by running it and
    # reading its TSV (single source of truth for name simulation).
    A.main()
    names = {}
    with open(os.path.join(HERE, "tools", "audit_strings.tsv")) as f:
        hdr = f.readline()
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 7:
                names[p[0]] = p[6]
    flag_entries = load_entries(os.path.join(HERE, "customizable_localization/dynamic_flags_eu5.txt"))
    manifest = load_manifest()
    # all EU4 tags in country_tags order (same set as audit_strings)
    tags = []
    for fpath in sorted(glob.glob(f"{pf.EU4_GAME}/common/country_tags/*.txt")):
        for line in open(fpath, errors="ignore"):
            m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', line)
            if m and m.group(1) not in tags:
                tags.append(m.group(1))
    for _t in getattr(pf, "HISTORICAL_BOUND", []):
        if _t not in tags:
            tags.append(_t)
    picks = {}
    for tag in tags:
        ctx = A.history_ctx(tag)
        entry = flag_entries.get("flag_" + tag)
        fctx = dict(ctx); fctx["rank"] = A.virtual_flag_rank(tag, ctx["rank"], ctx.get("dev", 0))
        dyn = A.entry_key(entry, tag, fctx) if entry else ""
        flag = dyn if dyn and dyn != tag else manifest.get(tag, tag)
        # Golden identity is the plain defkey; the _template suffix is a
        # shipped-file detail (which artwork the stem file holds).
        if flag.endswith("_template"):
            flag = flag[:-9]
        picks[tag] = (flag, names.get(tag, ""))
    return picks

def ingame_picks(logpath):
    """tag -> (flag_key, final_name) parsed from dynname_core.log."""
    picks = {}
    name_re = re.compile(r"\] tag ([A-Z0-9_]+) -> key \S+ \(name '(.*)'\)$")
    flag_re = re.compile(r"\] flag tag ([A-Z0-9_]+) -> (?:custom|atlas) (\S+)")
    fake_re = re.compile(r"\] flag tag ([A-Z0-9_]+) -> key (\S+) \(fakeIdx")
    with open(logpath, errors="ignore") as f:
        for line in f:
            m = name_re.search(line)
            if m:
                picks.setdefault(m.group(1), [None, None])[1] = m.group(2)
            m = flag_re.search(line)
            if m:
                picks.setdefault(m.group(1), [None, None])[0] = m.group(2)
            m = fake_re.search(line)
            if m:
                picks.setdefault(m.group(1), [None, None])[0] = m.group(2)
    return {t: (v[0] or "", v[1] or "") for t, v in picks.items()}

def load_golden():
    golden = {}
    if not os.path.exists(GOLDEN):
        return golden
    with open(GOLDEN) as f:
        f.readline()
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 3:
                golden[p[0]] = (p[1], p[2])
    return golden

def write_golden(picks):
    with open(GOLDEN, "w") as f:
        f.write("tag\tflag_key\tfinal_name\n")
        for tag in sorted(picks):
            f.write(f"{tag}\t{picks[tag][0]}\t{picks[tag][1]}\n")
    print(f"golden written: {GOLDEN} ({len(picks)} tags)")

def compare(picks, golden, label):
    bad = []
    for tag in sorted(golden):
        if tag not in picks:
            bad.append((tag, "MISSING", golden[tag], None))
            continue
        if picks[tag] != golden[tag]:
            bad.append((tag, "MISMATCH", golden[tag], picks[tag]))
    for tag, kind, exp, got in bad:
        print(f"{kind} {tag}: expected flag={exp[0]!r} name={exp[1]!r} got flag={got[0] if got else '-'} name={got[1] if got else '-'}")
    checked = sum(1 for t in golden if t in picks)
    print(f"{label}: {checked}/{len(golden)} tags checked, {len(bad)} mismatches")
    return bad

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--write-golden" in argv:
        write_golden(offline_picks())
        return 0
    golden = load_golden()
    if not golden:
        print(f"no golden file at {GOLDEN}; run with --write-golden first")
        return 2
    if "--ingame" in argv:
        i = argv.index("--ingame")
        logpath = argv[i + 1] if i + 1 < len(argv) else os.path.expanduser("~/dynname_core.log")
        picks = ingame_picks(logpath)
        print(f"in-game picks parsed: {len(picks)} tags from {logpath}")
        bad = compare(picks, golden, "ingame")
        return 1 if bad else 0
    picks = offline_picks()
    for tag in sorted(picks):
        print(f"{tag}\t{picks[tag][0]}\t{picks[tag][1]}")
    bad = compare(picks, golden, "offline")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
