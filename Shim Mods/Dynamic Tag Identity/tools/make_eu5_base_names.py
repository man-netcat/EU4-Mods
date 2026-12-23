#!/usr/bin/env python3
"""Write localisation/zz_eu5_base_names_l_english.yml: the EU5 name and
adjective of every EU4 tag whose EU5 country (tag_index.tsv) has another name
than EU4 gives it. The dynamic names still come first.

EU5-1444 names come before EU5's. A code can mean another country in the two
(TTI is Tahiti in EU5, Tsutsui in EU4), so an EU5-1444 country that has the EU4
name wins over the bound code when that one's name does not match.

Usage: python3 tools/make_eu5_base_names.py
"""
import glob, os, re

import localisation as L
from eu4_data import HERE, HISTORICAL_BOUND
from eu4_state import history_ctx
from eu5_data import EU5_MOD, eu5_gov_class, setup_country_info
from tag_bindings import TAG_INDEX

OUT = os.path.join(HERE, "localisation", "zz_eu5_base_names_l_english.yml")
SETUP = f"{EU5_MOD}/in_game/setup/countries"


def _scan(pattern, regex):
    """The matches of a regex in every line of the files."""
    out = []
    for path in sorted(glob.glob(f"{SETUP}/{pattern}")):
        with open(path, encoding="utf-8", errors="ignore") as f:
            out += [m.groups() for line in f if (m := re.match(regex, line.strip("\n")))]
    return out

SETUP_NAMES = dict(_scan("*tags.info", r"\s*([A-Z0-9]{3,})\s*-\s*(.*\S)"))
SETUP_CODES = {code for code, in _scan("*.txt", r"(?:REPLACE:)?([A-Z]{3})\s*=\s*\{")}

def usable(text):
    """The text, or None where EU5 fills it from script."""
    scripted = not text or len(text) < 2 or "[" in text or re.fullmatch(r"\$\w+\$", text)
    return None if scripted else text

def mod_name(key):
    return usable(L.mod_loc().get(key))

def eu5_name(key):
    return mod_name(key) or usable(L.eu5_loc_vanilla().get(key))

def same_name_code(tag, bound, eu4_name):
    """The EU5-1444 country with the EU4 name, when it fits better than the
    bound one."""
    def is_eu4(name):
        return L.norm_name(name) == L.norm_name(eu4_name)
    other = next((code for code, name in SETUP_NAMES.items() if code != bound and is_eu4(name)), None)
    ours = mod_name(bound)
    if other and (not ours and bound not in SETUP_CODES
                  or ours and not is_eu4(ours) and is_eu4(mod_name(other) or SETUP_NAMES[other])):
        return other
    return None

def bishopric_code(tag, bound, eu4_name):
    """The tag's own code, when EU5 has the bishopric there and the bound code
    is the secular state of the same place."""
    def government(code):
        return eu5_gov_class(setup_country_info().get(code, {}).get("includes", []))
    if (bound != tag and history_ctx(tag)["gov"] == "theocracy" == government(tag)
            and government(bound) not in (None, "theocracy")
            and L.norm_name(eu5_name(bound)) == L.norm_name(eu4_name)):
        return tag
    return None

def eu5_names(tag, bound):
    """(name, adjective); either may be None."""
    eu4_name = L.eu4_loc().get(tag, "")
    if other := same_name_code(tag, bound, eu4_name):
        code, name = other, mod_name(other) or SETUP_NAMES[other]
    elif code := bishopric_code(tag, bound, eu4_name):
        name = mod_name(code) or SETUP_NAMES.get(code) or eu5_name(code)
    else:
        code, name = bound, eu5_name(bound) or usable(SETUP_NAMES.get(bound))
    adjective = eu5_name(code + "_ADJ")
    return (name if name not in (eu4_name, code) else None,
            adjective if adjective not in (L.eu4_loc().get(tag + "_ADJ"), bound + "_ADJ") else None)

def keeps_its_name(tag):
    """EU5 names the orders after their land or people (Teutons for the
    Teutonic Order). The companion mod names its own tags, unless the index
    accepts the EU5 name (Neumarkt)."""
    return "order" in L.words(L.eu4_loc().get(tag, "").lower()) or (
        tag in HISTORICAL_BOUND and not TAG_INDEX[tag]["verdict"].startswith("OK-accepted"))

# Short names (<tag>_SHORT, used by tight lists) that differ from the EU5 base
# element: PAL's base is the Rhine ("Electoral Palatinate of the Rhine"), but a
# short list must read "Palatinate", not "Rhine"; MAM's base is Egypt
# ("Mamlūk Sultanate of Egypt"), but a short list must read "Mamluks". Likewise
# singular demonym bases read as the collective plural in tight lists: the
# Mongols (KHA "Mongol Horde"), Timurids, Mughals; MGE keeps its EU4 name
# "Mongol Empire" over its "Mongol Khāghānate" full name. COC and DAU likewise
# take their EU4 names in tight lists (Cocomes, Dauphiné).
SHORT_OVERRIDES = {"PAL": "Palatinate", "MAM": "Mamluks", "KHA": "Mongols",
                   "MGE": "Mongol Empire", "TIM": "Timurids", "MUG": "Mughals",
                   "COC": "Cocomes", "DAU": "Dauphiné"}

def main():
    lines = ["l_english:", " # EU5 base names per bound mapping (tools/make_eu5_base_names.py)."]
    for tag, row in sorted(TAG_INDEX.items()):
        if row["bound"] and not keeps_its_name(tag):
            for key, text in zip((tag, tag + "_ADJ"), eu5_names(tag, row["bound"])):
                if text:
                    lines.append(f' {key}:0 "{L.escape(text)}"')
            if tag in SHORT_OVERRIDES:
                lines.append(f' {tag}_SHORT:0 "{L.escape(SHORT_OVERRIDES[tag])}"')
    with open(OUT, "w", encoding="utf-8-sig", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"wrote {OUT}: {len(lines) - 2} texts")

if __name__ == "__main__":
    main()
