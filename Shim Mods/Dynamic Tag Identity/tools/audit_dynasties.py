#!/usr/bin/env python3
"""Audit DYNASTY_MAP (tools/eu5_vocabulary.py) against ground truth:

- Referenced EU5 dynasty ids: dynasty:<id> refs in EU5 + EU5-1444
  scripted_triggers, flag_definitions and customizable_localization.
- Evidence votes: for each EU4 tag, EU5 setup ruler (10_countries.txt,
  1444 mod first, vanilla fallback) -> character -> EU5 dynasty id,
  paired with the EU4 tag's 1444 ruler dynasty string (history files).
- EU4 dynasty universe: every dynasty string in EU4 history files
  (later-period rulers count for dynamic flag/name triggers) and in the
  cultures' lists, which new rulers get their dynasty from.

Verdicts per referenced dynasty:
  OK            mapped string seen in 1444 evidence votes
  OK-LATER      mapped string not in 1444 evidence but exists in EU4
                universe (rules EU4 tags only after 1444)
  MISMATCH      evidence exists, mapped string in neither -> BROKEN
  UNMAPPED-EVIDENCE  referenced, unmapped, evidence exists -> fixable
  UNMAPPED-NONE referenced, unmapped, no evidence (dead branch/no EU4 dyn)
  DEAD-STRING   mapped string absent from EU4 universe (never matches;
                harmless only inside ORs with other branches)

Writes tools/audit_dynasties.tsv. Exit 1 if any MISMATCH or
UNMAPPED-EVIDENCE rows remain.
Run from mod root: python3 tools/audit_dynasties.py
"""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ruler_shields
from eu4_data import EU4_GAME, culture_dynasties
from eu5_data import EU5_GAME, EU5_MOD
from eu5_vocabulary import DYNASTY_MAP
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EU5M = f"{EU5_MOD}/main_menu/setup/1337"
EU5V = f"{EU5_GAME}/main_menu/setup/1337"
EU4 = EU4_GAME

def parse_chars(paths):
    chars = {}
    for p in paths:
        try:
            txt = open(p, errors="ignore").read()
        except OSError:
            continue
        for m in re.finditer(r"(?m)^\s+([a-z0-9_]+) = \{\n(.*?)^\s+\}(?=\n)", txt, re.S):
            dm = re.search(r"(?m)^\s+dynasty = ([a-z0-9_]+)", m.group(2))
            if dm:
                chars.setdefault(m.group(1), dm.group(1))
    return chars

def parse_rulers(paths):
    rulers = {}
    for p in paths:
        try:
            lines = open(p, errors="ignore").read().splitlines()
        except OSError:
            continue
        cur = None; curind = None
        for line in lines:
            m = re.match(r"^(\s*)([A-Z][A-Z0-9_]{1,}) = \{", line)
            if m:
                ind = len(m.group(1).expandtabs(4))
                if cur is None or ind <= curind:
                    cur = m.group(2); curind = ind; continue
            if cur and cur not in rulers:
                rm = re.search(r"^\s+ruler = ([a-z0-9_]+)\s*$", line)
                if rm:
                    rulers[cur] = rm.group(1)
    return rulers

def eu4_dynasty_at(tag, when="1444.11.11"):
    cands = sorted(glob.glob(f"{EU4}/history/countries/{tag} - *.txt"))
    if not cands:
        return None
    txt = open(cands[0], encoding="latin-1", errors="ignore").read()
    parts = re.split(r"(?m)^(\d{3,4}\.\d+\.\d+) = \{", txt)
    best = None
    for i in range(1, len(parts) - 1, 2):
        if parts[i] > when:
            continue
        mm = re.search(r'monarch\s*=\s*\{(?:[^{}]|\{[^{}]*\})*?dynasty\s*=\s*"([^"]*)"',
                       parts[i + 1], re.S)
        if mm:
            best = mm.group(1)
    return best

def main():
    chars = parse_chars([f"{EU5M}/05_characters.txt", f"{EU5V}/05_characters.txt"])
    rulers = parse_rulers([f"{EU5M}/10_countries.txt", f"{EU5V}/10_countries.txt"])

    universe = set()
    for p in glob.glob(f"{EU4}/history/countries/*.txt"):
        try:
            t = open(p, encoding="latin-1", errors="ignore").read()
        except OSError:
            continue
        universe.update(re.findall(r'dynasty\s*=\s*"([^"]+)"', t))
        universe.update(re.findall(r'(?m)^\s+dynasty\s*=\s*([A-Za-z0-9_\'\-]+)\s*$', t))

    universe |= culture_dynasties()

    index = {}
    with open(os.path.join(HERE, "tools", "tag_index.tsv")) as f:
        hdr = f.readline().rstrip("\n").split("\t")
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) == len(hdr):
                index[p[0]] = dict(zip(hdr, p))

    votes = defaultdict(Counter)
    examples = defaultdict(list)
    for tag, row in sorted(index.items()):
        code = row.get("bound", "")
        ch = rulers.get(code) or rulers.get(code.split("_")[0])
        if not ch or ch not in chars:
            continue
        eu5dyn = chars[ch]
        eu4dyn = eu4_dynasty_at(tag)
        if eu4dyn:
            votes[eu5dyn][eu4dyn] += 1
            examples[(eu5dyn, eu4dyn)].append(tag)

    ref = set()
    roots = [f"{EU5_GAME}/main_menu/common", f"{EU5_GAME}/in_game/common",
             f"{EU5_MOD}/main_menu/common", f"{EU5_MOD}/in_game/common"]
    for root in roots:
        for p in glob.glob(root + "/**/*.txt", recursive=True):
            if any(k in p for k in ("scripted_triggers", "flag_definitions", "customizable_localization")):
                try:
                    t = open(p, errors="ignore").read()
                except OSError:
                    continue
                ref.update(re.findall(r"dynasty:([a-z0-9_]+)", t))
    ref.update(re.findall(r"dynasty:([a-z0-9_]+)", ruler_shields.scripts()[ruler_shields.TRIGGERS]))

    rows = []
    bad = 0
    for dyn in sorted(ref):
        mapped = DYNASTY_MAP.get(dyn, "")
        ev = votes.get(dyn, {})
        ev_s = ";".join(f"{k}({v})" for k, v in sorted(ev.items(), key=lambda kv: -kv[1]))
        ex = ";".join(t for k in ev for t in examples.get((dyn, k), [])[:3])
        if not mapped:
            verdict = "UNMAPPED-EVIDENCE" if ev else "UNMAPPED-NONE"
        elif mapped in ev:
            verdict = "OK"
        elif mapped in universe:
            verdict = "OK-LATER"
        elif ev:
            verdict = "MISMATCH"
        else:
            verdict = "DEAD-STRING"
        if verdict in ("MISMATCH", "UNMAPPED-EVIDENCE"):
            bad += 1
        rows.append((dyn, mapped, verdict, ev_s, ex))
    out = os.path.join(HERE, "tools", "audit_dynasties.tsv")
    with open(out, "w") as f:
        f.write("eu5_dynasty\tmapped_eu4\tverdict\tevidence_1444\texample_tags\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    from collections import Counter as C
    print(f"referenced dynasties: {len(rows)}  verdicts: {dict(C(r[2] for r in rows))}")
    for r in rows:
        if r[2] in ("MISMATCH", "UNMAPPED-EVIDENCE", "DEAD-STRING"):
            print(f"{r[2]:18s} {r[0]:32s} mapped={r[1]!r} evidence={r[3]} tags={r[4]}")
    print(f"report: {out}")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
