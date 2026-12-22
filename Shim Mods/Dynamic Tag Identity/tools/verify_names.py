#!/usr/bin/env python3
"""Check the generated country names against their sources.

Per tag: the name entry exists when its EU5 country has one (or the porter
reported why not), every key has a text, and every text is EU5's own, except
those of conditional_names.py and name_rules.TEXT_OVERRIDES.

Usage: python3 tools/verify_names.py
"""
import functools, os, re, sys

import localisation as L
import simulator as sim
from conditional_names import conditional_names
from eu4_data import HERE
from name_rules import TEXT_OVERRIDES
from name_sources import entry_code, eu4_names


@functools.cache
def _reported():
    with open(os.path.join(HERE, "tools", "port_names_report.txt"), encoding="utf-8") as f:
        return set(re.findall(r"(?m)^([A-Z0-9]+)[(:]", f.read()))

@functools.cache
def _generated():
    return L.load_loc([f"{HERE}/localisation/dynamic_names_core_l_english.yml"])

def keys_of(tag):
    texts = sim.names()[0].get(tag, {}).get("text", [])
    return [sim.text_value(t["localisation_key"]) for t in texts]

def _own_names(tag):
    """The names that conditional_names.py makes."""
    special = conditional_names().get(tag)
    return {special.key, f"{tag}_local"} if special else set()

def name_problems(tag):
    keys, out = keys_of(tag), []
    ours = _own_names(tag) | set(TEXT_OVERRIDES)
    if entry_code(tag) and not keys and tag not in _reported():
        out.append("name entry missing")
    for key in (k + end for k in keys for end in ("", "_ADJ")):
        text = _generated().get(key)
        if text is None:
            if key not in L.eu4_loc():
                out.append(f"no text for {key}")
        elif key.removesuffix("_ADJ") not in ours and text != (
                L.eu5_loc().get(key) or L.eu5_loc().get(key.removesuffix("_ADJ"))):
            out.append(f"{key} is not EU5's text")
    return out

def main():
    problems = [(tag, p) for tag in eu4_names() for p in name_problems(tag)]
    for tag, problem in problems:
        print(tag, problem)
    print(f"{len(problems)} problems in {sum(bool(keys_of(t)) for t in eu4_names())} name entries")
    return bool(problems)

if __name__ == "__main__":
    sys.exit(main())
