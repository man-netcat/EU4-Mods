"""English texts of EU4, EU5 and EU5-1444 (the mod wins over EU5)."""
import functools, glob, re, unicodedata

from eu4_data import EU4_GAME, HERE, HET_DIR, HISTORICAL_BOUND
from eu5_data import EU5_GAME, EU5_MOD

EU5_LOC = f"{EU5_GAME}/main_menu/localization/english"
MOD_LOC = f"{EU5_MOD}/main_menu/localization/english"


def load_loc(paths):
    """key -> text of the given files, the later file winning."""
    out = {}
    for path in paths:
        with open(path, encoding="utf-8-sig", errors="ignore") as f:
            out.update(re.findall(r'(?m)^\s*([A-Za-z0-9_]+):\d*\s+"((?:[^"\\]|\\.)*)"', f.read()))
    return out

@functools.cache
def eu5_loc():
    return {**eu5_loc_vanilla(), **mod_loc()}

@functools.cache
def eu5_loc_vanilla():
    return load_loc(sorted(glob.glob(f"{EU5_LOC}/*.yml")))

@functools.cache
def mod_loc():
    return load_loc(sorted(glob.glob(f"{MOD_LOC}/*.yml")))

@functools.cache
def eu4_loc():
    """Vanilla texts, plus the companion mod's for its own tags. Its new names
    for vanilla tags (Ingolstadt -> Bavaria-Ingolstadt) stay out: they would
    hide the EU4 names that the conditional names vary."""
    vanilla = load_loc(sorted(glob.glob(f"{EU4_GAME}/localisation/*_l_english.yml")))
    own = load_loc(sorted(glob.glob(f"{HET_DIR}/localisation/**/*.yml", recursive=True)))
    return {**{k: v for k, v in own.items() if k.split("_")[0] in set(HISTORICAL_BOUND)}, **vanilla}

@functools.cache
def base_names():
    """The names and adjectives that make_eu5_base_names.py wrote."""
    return load_loc([f"{HERE}/localisation/zz_eu5_base_names_l_english.yml"])

@functools.cache
def eu5_country_names():
    return load_loc(sorted(glob.glob(f"{EU5_LOC}/*country_names*_l_english.yml")) +
                    sorted(glob.glob(f"{MOD_LOC}/*country_names*_l_english.yml")))

@functools.cache
def eu5_place_names():
    """Normalised names of all EU5 locations."""
    return {norm_name(name) for folder in (EU5_LOC, MOD_LOC)
            for key, name in load_loc(sorted(glob.glob(f"{folder}/location_names/*.yml"))).items()
            if key == key.lower()}

def norm_name(text):
    """Letters and digits only, without accents: "Möng Pai" -> "mongpai"."""
    plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", plain.lower())

def words(text):
    return re.findall(r"[A-Za-zÀ-ÿ']+", text or "")

def is_placeholder(text):
    """EU5 fills this text from script ("$MONARCH$"), or left it empty."""
    return len(text or "") < 2 or bool(re.fullmatch(r"\$[A-Z_]+\$", text))

def resolved(key):
    """The text of a key, following `$other_key$`; "" when there is none."""
    for _ in range(5):
        text = eu5_loc().get(key) or eu4_loc().get(key, "")
        ref = re.fullmatch(r"\$(\w+)\$", text.strip())
        if not ref:
            return text
        key = ref[1]
    return ""

def escape(text):
    return text.replace("\\", "\\\\").replace('"', '\\"')
