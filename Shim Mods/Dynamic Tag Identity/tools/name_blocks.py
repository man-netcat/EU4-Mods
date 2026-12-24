"""Country names as building blocks.

A title is [qualifier] noun ("Grand Republic"). An EU5 prefix is either a
grade ("Grand": how big) or an identity ("Peasant", "Hafsid": who).
compose_title, repeats_title and fill_template mirror shim/blocks.cpp;
tests/name_blocks.tsv holds the cases both must pass.
"""
import os
import re

import shared_triggers as S

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = os.path.join(HERE, "customizable_localization", "dynamic_names_core.txt")
LOC = os.path.join(HERE, "localisation", "dynamic_names_core_l_english.yml")
# A prefix that asks for nothing else only says how big a country is.
GRADE_CONDITIONS = {"government", "government_rank", "religion_group"}
ROOT = 5  # Theocratic / Theocracy


def _same_root(a, b):
    a, b = a.lower(), b.lower()
    return a == b or (min(len(a), len(b)) >= ROOT and a[:ROOT] == b[:ROOT])


def compose_title(prefix, grade, title):
    """(prefix, title) with one grade, every identity and no word twice."""
    *quals, noun = title.split() or [""]
    words = [w for w in prefix.split() if not _same_root(w, noun)]
    if not quals:
        return " ".join(words), noun
    if grade or not words:
        return "", title
    rest = [q for q in quals if q.lower() not in {w.lower() for w in words}]
    if len(rest) == len(quals):  # the title keeps its own grade
        words = words[-1:]
    return "", " ".join([*rest, *words, noun])


def repeats_title(name, title):
    """A plural name of the title's own noun ("Thirteen Colonies", a Colony)."""
    return bool(name and title) and _same_root(name.split()[-1], title.split()[-1])


def fill_template(text, blocks):
    """Fill $TOKEN$s; a block does not repeat the word just written."""
    out = []
    for piece in text.split():
        m = re.fullmatch(r"\$(\w+)\$", piece)
        if m and m[1] in blocks:
            words = blocks[m[1]].split()
            if words and out and out[-1].lower() == words[0].lower():
                words = words[1:]
            out += words
        else:
            out.append(re.sub(r"\$(\w+)\$", lambda m: blocks.get(m[1], m[0]), piece))
    return " ".join(out)


def _conditions(node, acc):
    if len(node) == 3:
        acc.add(node[0])
    else:
        if node[0] not in ("AND", "OR", "NOT"):
            acc.add(node[0])
        for child in node[1]:
            _conditions(child, acc)


def prefix_conditions():
    """prefix key (without its role ending) -> all conditions it asks for."""
    text = S._read(NAMES)
    defs = S.definitions()
    out = {}
    for _, a, b in S._blocks(text, r"\btext\s*=\s*\{"):
        m = re.search(r"localisation_key\s*=\s*(\w+)_(?:prefix|grade)\b", text[a:b])
        if not m:
            continue
        acc = out.setdefault(m[1], set())
        for _, x, y in S._blocks(text[a:b], r"\btrigger\s*=\s*\{"):
            for node in S.expand(S.parse(text[a:b][x:y]), defs):
                _conditions(node, acc)
    return out


def mark_grades():
    """Name each prefix after its role: *_grade or *_prefix (identity)."""
    conds = prefix_conditions()
    grades = {k for k, c in conds.items() if c and c <= GRADE_CONDITIONS}
    for path, enc in ((NAMES, "latin-1"), (LOC, "utf-8")):
        with open(path, encoding=enc, newline="") as f:
            old = f.read()
        new = re.sub(r"\b(\w+)_(prefix|grade)\b", lambda m: m[0] if m[1] not in conds
                     else m[1] + ("_grade" if m[1] in grades else "_prefix"), old)
        if new != old:
            with open(path, "w", encoding=enc, newline="") as f:
                f.write(new)
    print(f"name blocks: {len(grades)} grades, {len(conds) - len(grades)} identities")


if __name__ == "__main__":
    mark_grades()
