"""localisation/dynamic_names_core_l_english.yml: the texts of all picks."""
import re

import localisation as L
from name_sources import bound_code, entry_code, eu4_names


def _portable(key):
    """EU5's text for a key, when EU4 can show it and does not have it."""
    text = L.eu5_loc().get(key)
    return text if text and len(text) > 1 and "[" not in text and text != L.eu4_loc().get(key) else None

def _articles(keys):
    """EU5 marks names that take "the" with <key>_THE (the Palatinate). An EU4
    tag without its own takes that of its EU5 country."""
    out = {}
    codes = {tag: [c for code in (entry_code(tag), bound_code(tag)) if code
                   for c in (code, code.split("_")[0])] for tag in eu4_names()}
    for key in {*keys, *codes, *(c for cs in codes.values() for c in cs)}:
        out[key + "_THE"] = _portable(key + "_THE")
    for tag, own in codes.items():
        if tag + "_THE" not in L.eu5_loc():
            out[tag + "_THE"] = next((L.eu5_loc()[c + "_THE"] for c in own
                                      if c + "_THE" in L.eu5_loc()), None)
    return out

def collect(name_keys, other_keys, own_texts, overrides):
    """key -> text. name_keys are country names, which need an adjective too;
    own_texts are the mod's own and fill what EU5 does not have."""
    out = {}
    for key in {*name_keys, *other_keys}:
        out[key] = _portable(key)
        if key.startswith("country_name_"):  # EU5's shorter label for the map
            out[key + "_map"] = _portable(key + "_map")
    for key in name_keys:
        adjective = key + "_ADJ"
        out[adjective] = _portable(adjective)
        if adjective not in L.eu5_loc() and adjective not in L.eu4_loc():
            out[adjective] = _portable(key)
    out.update(_articles({*name_keys, *other_keys}))
    out = {k: v for k, v in out.items() if v}
    out.update({k: v for k, v in own_texts.items() if k not in out and L.eu4_loc().get(k) != v})
    out.update({k: v for k, v in overrides.items() if k in out})
    waiting = list(out.values())
    while waiting:  # the keys that these texts refer to
        for ref in re.findall(r"\$([A-Za-z0-9_]+)\$", waiting.pop()):
            if ref not in out and _portable(ref):
                out[ref] = _portable(ref)
                waiting.append(out[ref])
    return out

def write(path, texts):
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("l_english:\n")
        f.writelines(f' {k}:0 "{texts[k]}"\n' for k in sorted(texts))
