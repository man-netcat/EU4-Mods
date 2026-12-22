"""Where the flags differ from EU5's own list, and the names of flag files."""
import re

from eu5_vocabulary import DYNASTY_MAP
from tag_bindings import TAG_INDEX

# EU5-1444 raises the Valois arms above their version with three fleurs, which
# then never shows. This is EU5's own order.
PRIORITIES = {"ANJ_valois": 3}

_KIEV_SUBJECT = {"AND": [{"any_subject_or_below": [{"owns": ["location:kyiv"]}]},
                         {"any_subject_or_below": [{"this": ["c:KIE"]}]}]}
# coa -> EU5 trigger that replaces its own.
TRIGGERS = {
    # EU5 gives Bologna's Guelph arms (Angevin chief) to Ghibellines.
    "BLG_guelphs": {"coa_def_guelphs_trigger": ["yes"]},
    # Ruthenia joins the Commonwealth's arms when Kiev is its subject. Owning
    # the land, as EU5 asks, is the normal state of EU4's Commonwealth.
    "PLC_ruthenia": _KIEV_SUBJECT,
    "PLC_lithuania_ruthenia": _KIEV_SUBJECT,
    "PLC_lithuania_ruthenia_novgorod": {**_KIEV_SUBJECT, "coa_def_novgorod_ownership_trigger": ["yes"]},
}

# ---------------- kept for the golden picks (tools/golden.py) ----------------
# EU5's list would give these another flag at the start than the reviewed one:
# Persia a plain red field, the Two Sicilies Anjou's arms, the Yuan the dragon
# of the Qing. They keep the arms of tag_index.tsv.
ONE_FLAG = {"PER", "TTS", "YUA"}
# coa -> coa shown instead. EU5 gives Naples under a French house its French
# arms; the reviewed picks of 1756-1792 (de Bourbon) have the civic ones.
ARMS = {"NAP": "NAP_civic"}

# EU4 tag -> {coa: file name}, where the arms named like the tag are not the
# ones it starts with (EU5's VEN is Venice at war), or where a readable name helps.
FILE_NAMES = {
    "ALS": {"SFC": "ALS", "SFC_bishopric": "ALS_bishopric"},
    "BEL": {"BEL_brabant": "BEL", "BEL": "BEL_tricolor"},
    "BYT": {"KUL": "BYT", "KUL_brandenburg": "BYT_brandenburg"},
    "ITA": {"ITA": "ITA_ghibelline"},
    "VEN": {"VEN": "VEN_war"},
}

def file_name(tag, coa):
    """The flag file of a coa in the tag's list: named after the coa, unless
    that is an EU4 tag for another country (FLO is Florida in EU4)."""
    if coa in FILE_NAMES.get(tag, ()):
        return FILE_NAMES[tag][coa]
    if coa != tag and coa in TAG_INDEX and TAG_INDEX[coa]["bound"] != coa:
        return tag if coa == TAG_INDEX[tag]["defkey"] else f"{tag}_{coa}"
    return coa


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
