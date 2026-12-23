#!/usr/bin/env python3
"""Every name in the generated conditions, and in the hand-kept tables behind
them, exists in EU4. EU4 reports none of these mistakes: a condition on a
culture, area or country it does not know is just never true.

Usage: python3 -m unittest tests.test_vocabulary
"""
import functools, glob, os, re, sys, unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
import eu4_data as D
import eu5_vocabulary as W
import shared_triggers as S

# EU5 houses that vanilla EU4 gives to nobody. Rulers with these names only
# come from events, other mods or custom nations.
HOUSES_WITHOUT_EU4_RULERS = {
    "Artois", "Balliol", "Bjälbo", "Bruce", "Burgundy-Castile", "Capetian", "Cerda", "Dampierre", "Enriquez",
    "Fadrique", "Het'umids", "Jimenez", "Plantagenet", "Ponthieu", "Sanchez", "Savoy", "Savoy-Carignan",
    "Tellez", "Urgell", "Valencia", "Wang", "della Scala"}
SCOPES = {"emperor", "ROOT"}

def _read_all(*patterns):
    return "\n".join(re.sub(r"#[^\n]*", "", open(p, encoding="latin-1").read())
                     for pat in patterns
                     for p in sorted(glob.glob(f"{D.EU4_GAME}/{pat}", recursive=True)))

def _top(folder):
    return set(re.findall(r"(?m)^(\w+)\s*=\s*\{", _read_all(f"common/{folder}/*.txt")))

@functools.cache
def known():
    strings = set(re.findall(r'"([^"\n]*)"', _read_all(
        "history/**/*.txt", "common/cultures/*.txt", "events/*.txt", "decisions/*.txt",
        "missions/*.txt")))
    strings |= set(re.findall(r'"([^"\n]*)"', "\n".join(
        open(p, encoding="latin-1").read()
        for p in glob.glob(f"{D.HET_DIR}/history/countries/*.txt"))))
    return {"primary_culture": D.EU4_CULTURES, "culture_group": D.EU4_GROUPS,
            "religion": D.EU4_RELIGIONS, "religion_group": D.EU4_RELIGION_GROUPS,
            "has_reform": D.EU4_REFORMS, "government": _top("governments"),
            "is_subject_of_type": _top("subject_types") | {"vassal", "personal_union"},
            "area": set(D.EU4_AREAS), "region": set(D.EU4_REGIONS),
            "continent": set(D.EU4_CONTINENTS), "current_age": _top("ages"),
            "dynasty": strings | D.culture_dynasties() | HOUSES_WITHOUT_EU4_RULERS,
            **dict.fromkeys(("tag", "was_tag", "exists", "junior_union_with"), D.EU4_TAGS)}

@functools.cache
def condition_names():
    """Every word vanilla EU4 script uses on the left of an equals sign."""
    return set(re.findall(r"\b(\w+)\s*=", _read_all(
        "common/**/*.txt", "decisions/*.txt", "events/*.txt", "missions/*.txt")))

def unknown(conds):
    """Leaves that EU4 cannot understand."""
    for c in conds:
        if c[0].startswith(S.PREFIX):
            continue
        if c[0] not in ("AND", "OR", "NOT") and c[0] not in condition_names() \
                and c[0] not in D.EU4_TAGS:
            yield f"condition {c[0]}"
        if len(c) == 2:
            yield from unknown(c[1])
        elif c[0] in known():
            value = c[2].strip('"')
            if value not in known()[c[0]] and value not in SCOPES and "$" not in value:
                yield f"{c[0]} = {value}"
            if c[1] != "=":
                yield f"operator {c[0]} {c[1]}"


class TestVocabulary(unittest.TestCase):
    def check(self, conds):
        self.assertEqual(sorted(set(unknown(conds))), [])

    def test_shared_triggers(self):
        for name, conds in S.definitions().items():
            with self.subTest(name):
                self.check(conds)

    def test_entries(self):
        for path in sorted(glob.glob(S.CL_GLOB)):
            text = S._read(path)
            for _, a, b in S._blocks(text, r"\bdefined_text\s*=\s*\{"):
                name = re.search(r"name\s*=\s*(\S+)", text[a:b])[1]
                with self.subTest(name):
                    for _, x, y in S._blocks(text[a:b], r"\btrigger\s*=\s*\{"):
                        self.check(S.parse(text[a:b][x:y]))

    def test_culture_tables(self):
        for table in (W.LANGUAGE_CULTURES, W.GROUP_MAP, W.GFX_FALLBACK_CULTURES):
            for key, names in table.items():
                with self.subTest(key):
                    groups = {n[6:] for n in names if n.startswith("group:")}
                    self.assertLessEqual(groups, D.EU4_GROUPS)
                    self.assertLessEqual({n for n in names if ":" not in n}, D.EU4_CULTURES)
        self.assertLessEqual(set(W.CULTURE_ALIASES.values()), D.EU4_CULTURES)

    def test_condition_tables(self):
        for table in (W.REFORM_APPROX, W.GOV_TYPE_MAP, W.GFX_RELIGION_MAP, W.SUBJECT_TYPE_MAP,
                      W.INTERNATIONAL_ORGANIZATIONS, W.ORGANIZATION_LEADERS,
                      W.ORGANIZATION_STATUSES, W.VARIABLES, W.SCRIPTED_TEXT):
            for key, text in table.items():
                with self.subTest(key):
                    self.check(S.parse(text))
        self.assertLessEqual(set(W.RELIGION_GROUP_MAP.values()), D.EU4_RELIGION_GROUPS)
        self.assertLessEqual(set(filter(None, W.AGE_EXACT.values())), known()["current_age"])
        self.assertLessEqual(set(W.DYNASTY_MAP.values()), known()["dynasty"])


if __name__ == "__main__":
    unittest.main()
