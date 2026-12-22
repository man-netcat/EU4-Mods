"""EU5's country name entries, and which EU4 tag takes which."""
import functools, glob, os, re
from typing import NamedTuple, Optional

import localisation as L
from eu4_data import EU4_GAME, EU4_TAGS, HET_DIR, HISTORICAL_BOUND
from eu5_data import EU5_GAME, EU5_MOD
from parse_eu5 import parse_file
from tag_bindings import ACCOUNT_REMAP, SKIP_TAGS, TAG_INDEX, TAG_REMAP
from trigger_translator import scalar, split_key

FILES = ("countries.txt", "country_name_construction.txt", "country_ranks.txt",
         "1444_localisations.txt", "00_customizable_localization.txt")


class Text(NamedTuple):
    """One text of an entry. trigger is an EU5 block; None always holds."""
    key: str
    trigger: Optional[dict]


@functools.cache
def eu5_entries():
    """entry name -> its texts. The mod replaces entries of the same name."""
    out = {}
    for root in (EU5_GAME, EU5_MOD):
        for name in FILES:
            path = f"{root}/in_game/common/customizable_localization/{name}"
            if not os.path.exists(path):
                continue
            for entry, blocks in parse_file(path).items():
                for block in blocks:
                    if isinstance(block, dict) and not entry.endswith("_ADJ") and (
                            entry == "country_name_construction"
                            or scalar(block.get("type", [None])[0]) == "country"):
                        out[entry] = _texts(block)
    return out

def _texts(block):
    out = []
    for t in block.get("text", []):
        if isinstance(t, dict) and t.get("localization_key"):
            fallback = str(scalar(t.get("fallback", ["no"])[0])) == "yes"
            trigger = None if fallback or not t.get("trigger") else scalar(t["trigger"][0])
            out.append(Text(str(scalar(t["localization_key"][0])).strip('"'), trigger))
    return out

def conditions(node):
    """(name, value) of every condition in an EU5 block, at any depth."""
    for key, vals in node.items() if isinstance(node, dict) else ():
        for v in vals:
            yield split_key(key)[0], v
            yield from conditions(v)

def tags_in(trigger):
    return {v.strip('"') for k, v in conditions(trigger) if k == "tag" and isinstance(v, str)}


@functools.cache
def eu4_names():
    """EU4 tag -> English name, for all tags in tag order."""
    out = {}
    companion = f"{HET_DIR}/common/country_tags/zzz_historical_european_tags.txt"
    for path in sorted(glob.glob(f"{EU4_GAME}/common/country_tags/*.txt")) + [companion]:
        if not os.path.exists(path):
            continue
        with open(path, errors="ignore") as f:
            for tag, name in re.findall(r'(?m)^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', f.read()):
                if path != companion or tag in HISTORICAL_BOUND:
                    out[tag] = L.eu4_loc().get(tag, name.replace("_", " "))
    return dict(sorted(out.items()))

@functools.cache
def _codes_by_name():
    out = {}
    for code, name in L.eu5_country_names().items():
        out.setdefault(L.norm_name(name), code)
    return out

@functools.cache
def entry_code(tag):
    """The EU5 country whose name entry this EU4 tag takes, or None.
    tag_index.tsv decides; an empty `bound` there means that the EU5 country
    with the same code is another one."""
    bound = TAG_INDEX.get(tag, {}).get("bound", tag)
    codes = [ACCOUNT_REMAP[tag].split("_")[0]] if tag in ACCOUNT_REMAP else []
    if bound and bound != tag:
        codes.append(bound.split("_")[0])
    elif bound:
        codes += [tag] * (tag not in SKIP_TAGS)
        codes += [code.split("_")[0] for code, t in TAG_REMAP.items() if t == tag]
    codes.append(_codes_by_name().get(L.norm_name(eu4_names().get(tag))))
    return next((c for c in codes if c in eu5_entries()), None)

def bound_code(tag):
    return TAG_INDEX.get(tag, {}).get("bound", "")
