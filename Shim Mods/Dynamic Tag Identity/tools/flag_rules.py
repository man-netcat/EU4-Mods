"""Reading EU5's flag lists: reviewed exceptions, file names, ruling houses.

flag_exceptions.tsv changes one entry of a country's list; every row says why:
  priority  another place in the list
  trigger   another condition, in EU5's words
A flag with a king's shield (PLC_ruthenia_king_vasa) follows the rows of the
flag without it.
"""
import csv, os, re

from eu4_data import HERE
from eu5_vocabulary import DYNASTY_MAP
from parse_eu5 import Parser, tokenize
from tag_bindings import TAG_INDEX


def _exceptions():
    with open(os.path.join(HERE, "tools", "flag_exceptions.tsv"), encoding="utf-8") as f:
        return {(row["country"], row["coa"], row["change"]): row["value"] for row in csv.DictReader(f, delimiter="\t")}

EXCEPTIONS = _exceptions()
KING = "_king_"  # between the flag of the land and the king's house

def _king_checks(trigger):
    """What a king's flag asks for besides the land: the house, and no absolute monarchy."""
    return {key: value for key, value in trigger.items()
            if key == "NOT" or re.fullmatch(r"coa_def_\w+_(dynasty|houses)_trigger", key)}

def apply(code, coa, priority, trigger):
    """(coa, priority, trigger) of an entry in the list of an EU5 country."""
    land, king, _ = coa.partition(KING)
    change = {key: EXCEPTIONS.get((code, coa, key)) for key in ("priority", "trigger")}
    if king:
        change = {"priority": None, "trigger": EXCEPTIONS.get((code, land, "trigger"))}
    if change["trigger"]:
        checks = _king_checks(trigger) if king else {}
        trigger = {**checks, **Parser(tokenize(change["trigger"])).parse_block()}
    return coa, int(change["priority"] or priority), trigger

def file_name(tag, coa):
    """The flag file of a coa in the tag's list: named after the coa. But
    <TAG>.tga always holds the base arms of that EU4 tag, because the 3D flags
    on the map show nothing else. So arms named like a tag that starts with
    others (ENG is St George's cross, FLO is Florida in EU4) get a longer name."""
    if coa not in TAG_INDEX or base_arms(coa) == coa:
        return coa
    return tag if coa == base_arms(tag) else f"{tag}_{coa}"

def base_arms(tag):
    """The arms on <TAG>.tga, or None where EU4's own flag stays."""
    row = TAG_INDEX[tag]
    return None if row["source"] == "template-EU4ctx" and row["defkey"] == tag else row["defkey"]

def ruling_house(trigger):
    """EU5 asks for the ruler's house, or the heir's while there is no ruler.
    EU4's `dynasty` is the heir's during a regency, so one check does both."""
    houses = set(re.findall(r"dynasty:(\w+)", repr(trigger)))
    if len(houses) == 1:
        house = f"dynasty:{houses.pop()}"
        if house[8:] in DYNASTY_MAP and trigger == {"exists": [house], "OR": [{"AND": [
                {"has_ruler": ["yes"], "ruler.dynasty@OP@?=": [house]},
                {"has_ruler": ["no"], "has_heir": ["yes"], "heir.dynasty@OP@?=": [house]}]}]}:
            return DYNASTY_MAP[house[8:]]
    return None
