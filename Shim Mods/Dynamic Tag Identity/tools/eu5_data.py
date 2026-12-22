"""EU5 sources (the EU5-1444 mod wins over vanilla): setup, scripted triggers,
ages, culture names.
"""
import glob, os, re

import modpaths
from parse_eu5 import Parser, parse_file, tokenize

EU5_GAME = modpaths.eu5_game()
EU5_MOD = modpaths.eu5_1444_mod()

_setup_info_cache = None
def setup_country_info():
    """EU5 setup per-code rank tier + include templates, from
    main_menu/setup/1337/10_countries.txt (EU5-1444 first, then vanilla).
    Returns {code: {"rank": 0-3, "includes": [...]}}."""
    global _setup_info_cache
    if _setup_info_cache is not None:
        return _setup_info_cache
    info = {}
    for path in (f"{EU5_MOD}/main_menu/setup/1337/10_countries.txt",
                 f"{EU5_GAME}/main_menu/setup/1337/10_countries.txt"):
        try:
            lines = open(path, errors="ignore").read().splitlines()
        except OSError:
            continue
        cur = None
        cur_indent = None
        for line in lines:
            m = re.match(r"^(\s*)([A-Z][A-Z0-9_]{1,}) = \{", line)
            if m:
                ind = len(m.group(1).expandtabs(4))
                if cur is None or ind <= cur_indent:
                    cur = m.group(2); cur_indent = ind
                    info.setdefault(cur, {}).setdefault("includes", [])
                    continue
            if cur is None:
                continue
            rm = re.search(r"\bcountry_rank = rank_(county|duchy|kingdom|empire)\b", line) or \
                 re.search(r"(?<![A-Za-z_])rank = rank_(county|duchy|kingdom|empire)\b", line)
            if rm and "rank" not in info[cur]:
                info[cur]["rank"] = {"county": 0, "duchy": 1, "kingdom": 2, "empire": 3}[rm.group(1)]
            im = re.search(r'include = "([^"]+)"', line)
            if im:
                info[cur]["includes"].append(im.group(1))
    _setup_info_cache = info
    return info

def eu5_gov_class(includes):
    """EU5 setup include templates -> EU4 government class (coarse)."""
    j = " ".join(includes).lower()
    if "bishopric" in j:
        return "theocracy"
    if "republic" in j:
        return "republic"
    if "tribe" in j and "monarchy" not in j and "principality" not in j:
        return "tribal"
    if any(k in j for k in ("monarchy", "principality", "clan", "horde", "sultanate", "kingdom", "empire")):
        return "monarchy"
    return None

def load_scripted_triggers():
    """Extract top-level coa_* trigger definitions by brace counting
    (robust against odd syntax elsewhere in the files). Vanilla main_menu
    wins over vanilla in_game (the in_game copies use a different scope
    dialect); the mod overwrites both."""
    from parse_eu5 import Parser, tokenize
    def load_paths(paths, into, overwrite):
        for p in paths:
            try:
                text = open(p, encoding="utf-8-sig", errors="ignore").read()
            except Exception:
                continue
            text = re.sub(r"(?m)^@.*$", "", text)
            for m in re.finditer(r"(?m)^(coa_(?:def_)?[A-Za-z0-9_]+)\s*=\s*\{", text):
                name = m.group(1)
                if name in into and not overwrite:
                    continue
                brace = text.index("{", m.start())
                depth, j = 0, brace
                while j < len(text):
                    if text[j] == "{": depth += 1
                    elif text[j] == "}":
                        depth -= 1
                        if depth == 0: break
                    j += 1
                body = text[brace+1:j]
                try:
                    parsed = Parser(tokenize(body)).parse_block()
                except Exception:
                    continue
                into[name] = [parsed]
        return into

    trig = {}
    load_paths(glob.glob(f"{EU5_GAME}/main_menu/common/scripted_triggers/*.txt"), trig, overwrite=True)
    load_paths(glob.glob(f"{EU5_GAME}/in_game/common/scripted_triggers/*.txt"), trig, overwrite=False)
    load_paths(glob.glob(f"{EU5_MOD}/main_menu/common/scripted_triggers/*.txt"), trig, overwrite=True)
    load_paths(glob.glob(f"{EU5_MOD}/in_game/common/scripted_triggers/*.txt"), trig, overwrite=False)
    return trig

SCRIPTED = load_scripted_triggers()

def _load_age_years():
    """EU5 age start years (mod age file wins over vanilla per age)."""
    years = {}
    for root in (f"{EU5_GAME}/in_game/common/age", f"{EU5_MOD}/in_game/common/age"):
        for path in sorted(glob.glob(f"{root}/*.txt")):
            cur = None
            for line in open(path, errors="ignore"):
                m = re.match(r"^(age_[a-z0-9_]+)\s*=\s*\{", line)
                if m:
                    cur = m.group(1)
                    continue
                if cur:
                    ym = re.search(r"^\s*year\s*=\s*(\d+)", line)
                    if ym:
                        years[cur] = int(ym.group(1))
                        cur = None
    return years

AGE_YEARS = _load_age_years()
# coa_def age-gate scripted triggers -> EU4 is_year threshold (EU4 is_year
# is >= : is_year = Y means current year at least Y)
AGE_TRIGGER_YEARS = {
    "coa_def_renaissance_age_2_trigger": AGE_YEARS.get("age_2_renaissance"),
    "coa_def_discovery_age_3_trigger": AGE_YEARS.get("age_3_discovery"),
    "coa_def_reformation_age_4_trigger": AGE_YEARS.get("age_4_reformation"),
    "coa_def_absolutism_age_5_trigger": AGE_YEARS.get("age_5_absolutism"),
    "coa_def_revolutions_age_6_trigger": AGE_YEARS.get("age_6_revolutions"),
}
