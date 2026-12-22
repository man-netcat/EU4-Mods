"""Arms of a country that EU5 has no scripted ones for.

EU5 makes them up from weighted template lists, whose triggers look at the
country. So does this, with a random choice that depends only on the tag: the
kind of flag is EU5's, the exact charge differs from game to game there too.
"""
import functools
import random

import eu5_countries
from coa_defs import files, fold_colors, parse_body, variables_of
from parse_eu5 import Parser, blocks, read, tokenize


@functools.cache
def _lists():
    """list name -> its weighted entries ("country" chooses the template)"""
    out = {}
    for path in files("coat_of_arms/template_lists"):
        for group in Parser(tokenize(fold_colors(read(path)))).parse_block().values():
            for named in group:
                out.update({name: found[0] for name, found in named.items()} if isinstance(named, dict) else {})
    return out

@functools.cache
def _templates():
    """template name -> (body, variables of its file)"""
    out = {}
    for path in files("coat_of_arms/coat_of_arms"):
        text = read(path)
        variables = variables_of(text)
        out.update((name, (body, variables)) for name, body in blocks(text, r"template_\w+", r"\s+"))
    return out

# EU5 code -> an addition to the seed, where the first choice does not suit the
# country: two gold lions on red for Brunswick-Göttingen, a lion for Urach.
RESEED = {"GGN": "25", "URA": "383"}

def _seed(text):
    """FNV-1a, the same on every machine."""
    out = 2166136261
    for byte in text.encode():
        out = (out ^ byte) * 16777619 & 0xFFFFFFFF
    return out

def _entries(block, code):
    """[(weight, value)] of a list for this country, with the lists in it."""
    out = []
    for key, values in block.items():
        if key == "special_selection":
            for special in values:
                if eu5_countries.holds(code, special["trigger"][0]):
                    out += _entries({k: v for k, v in special.items() if k != "trigger"}, code)
            continue
        for value in values:
            if isinstance(value, tuple):  # list "name": its entries share the weight
                inner = _entries(_lists()[value[1].strip('"')], code)
                total = sum(weight for weight, _ in inner)
                out += [(float(key) * weight / total, v) for weight, v in inner if weight]
            else:
                out.append((float(key), value))
    return out

def generate(code):
    """The arms, like coa_defs.parse_def."""
    rng = random.Random(_seed(code + RESEED.get(code, "")))

    def pick(name):
        weights, values = zip(*_entries(_lists()[name], code))
        return rng.choices(values, weights)[0]

    def filled(block):
        return {key: [pick(v[1].strip('"')) if isinstance(v, tuple) else v for v in values]
                for key, values in block.items()}

    coa = parse_body(*_templates()[pick("country")])
    layers = coa.pop("layers")
    return {**filled(coa), "layers": [(kind, filled(block)) for kind, block in layers]}
