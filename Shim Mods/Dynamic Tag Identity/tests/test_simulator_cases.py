#!/usr/bin/env python3
"""Conditional simulator cases.

Each test pins one EU4 tag under specific conditions (rank, dynasty,
culture, religion, reform, subject/PU overlord, regency, Emperor of
China, owned provinces, ...) to its expected flag + final name.

Expectations come from the EU5/EU5-1444 source rules as ported into
customizable_localization/dynamic_names_core.txt (names) and
dynamic_flags_eu5.txt (flags); the offline simulator
(tools/simulator.py) evaluates the
generated entries against a ctx built from the tag's EU4 1444 history
with the case's overrides applied. The shim evaluates the same
generated entries in-engine against live country state.

Provide existing_tags to simulate country existence and year to override
the default 1444 date.

Run: python3 -m unittest discover -s tests -p test_simulator_cases.py -v
"""
import glob, os, re, sys, unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import eu4_state
import name_blocks as NB
import shared_triggers as S
import simulator as sim
from eu4_data import EU4_GAME


class TestConditionalPicks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.flag_entries = sim.flag_entries()
        cls.manifest = sim.flag_manifest()

    def pick(self, tag, **ov):
        # These cases name every other country that matters: nobody else exists.
        ctx = dict(sim.history_ctx(tag), existing_tags=set())
        for k, v in ov.items():
            if k == "add_reform":
                ctx["reforms"] = set(ctx["reforms"]) | {v}
            elif k == "set_reforms":
                ctx["reforms"] = set(v)
            else:
                ctx[k] = v
        return sim.picks(tag, ctx)

    def test_ANJ_anjou_appanage(self):
        ctx = sim.history_ctx("ANJ")
        self.assertEqual(ctx["owns"], {178})
        self.assertEqual(sim.SUBJECT_OF["ANJ"], "FRA")
        self.assertIn("appanage_reform", ctx["reforms"])
        self.assertEqual(ctx["dynasty"], "de Valois-Anjou")
        self.assertEqual(ctx["rank"], 1)
        self.assertEqual(self.pick("ANJ"), ("ANJ_valois", "Appanage of Anjou"))

    def test_elected_kings_of_poland(self):
        """The land decides the quarters, the king's house the shield."""
        bohemia, pomerania = {266}, {47, 48, 1858, 2994, 2995, 4745, 4746}
        kings = {"Vasa": "vasa", "Báthory": "bathory", "von Wettin": "wettin", "de Valois": "valois",
                 "Potocki": "potocki", "Czartoryski": "czartoryski", "Chartoryski": "czartoryski",
                 "Premyslovci": "premyslid"}
        for dynasty, king in kings.items():
            with self.subTest(dynasty=dynasty):
                self.assertEqual(self.pick("POL", dynasty=dynasty)[0], f"POL_king_{king}")
                self.assertEqual(self.pick("PLC", dynasty=dynasty, owns=set())[0], f"PLC_king_{king}")
                self.assertEqual(self.pick("PLC", dynasty=dynasty, owns=bohemia)[0], f"PLC_bohemia_king_{king}")
                self.assertEqual(self.pick("PLC", dynasty=dynasty, owns=bohemia | pomerania)[0],
                                 f"PLC_bohemia_pomerania_king_{king}")
                self.assertEqual(self.pick("PLC", dynasty=dynasty, owns=set(), culture="lithuanian")[0],
                                 f"PLC_lithuania_king_{king}")
        # The native houses, and families without arms in EU5
        for dynasty in ("Jagiellon", "Piast", "Oginski", None):
            with self.subTest(dynasty=dynasty):
                self.assertEqual(self.pick("POL", dynasty=dynasty)[0], "POL")
                self.assertEqual(self.pick("PLC", dynasty=dynasty, owns=bohemia)[0], "PLC_bohemia")
        # An absolute monarchy has its own flag, whoever is king.
        self.assertEqual(self.pick("PLC", dynasty="Vasa", owns=bohemia, year=1700, gov="monarchy",
                                   add_reform="absolutist_france_reform")[0], "PLC_bohemia_coa")

    def test_late_commonwealth(self):
        """The flags of later ages: a king keeps his arms, a republic has none."""
        bohemia, ruthenia = {266}, {280, 279, 258}
        late = {"year": 1700, "gov": "monarchy"}
        self.assertEqual(self.pick("PLC", dynasty="Jagiellon", owns=set(), **late)[0], "PLC_coa")
        self.assertEqual(self.pick("PLC", dynasty="Jagiellon", owns=bohemia, **late)[0], "PLC_bohemia_coa")
        self.assertEqual(self.pick("PLC", dynasty="von Wettin", owns=bohemia, **late)[0], "PLC_bohemia_king_wettin")
        self.assertEqual(self.pick("PLC", dynasty="von Wettin", owns=bohemia, year=1700, gov="republic")[0],
                         "PLC_R_bohemia_coa")
        # Owning Kiev is normal in EU4; as a subject it joins the arms.
        self.assertEqual(self.pick("PLC", dynasty="Jagiellon", owns=ruthenia, **late)[0], "PLC_coa")
        self.assertEqual(self.pick("PLC", dynasty="Jagiellon", owns=set(), subject_tag="KIE", subject_owns={280},
                                   **late)[0], "PLC_ruthenia_coa_early")
        self.assertEqual(self.pick("PLC", dynasty="Jagiellon", owns=set(), subject_tag="KIE", subject_owns={280},
                                   year=1700, gov="republic")[0], "PLC_R_ruthenia_coa_early")

    def test_commonwealth_puts_first_what_it_was(self):
        kiev = {"subject_tag": "KIE", "subject_owns": {280}}
        lithuania = ({"former_tags": {"LIT"}}, {"former_tags": {"LIT", "POL"}}, {"culture": "lithuanian"})
        poland = ({}, {"former_tags": {"POL"}}, {"former_tags": {"POL"}, "culture": "lithuanian"})
        for land, version in (({}, ""), (kiev, "_ruthenia")):
            for dynasty, king in (("Jagiellon", ""), ("Vasa", "_king_vasa")):
                with self.subTest(land=version, king=king):
                    for was in poland:
                        self.assertEqual(self.pick("PLC", dynasty=dynasty, owns=set(), **land, **was)[0],
                                         f"PLC{version}{king}")
                    for was in lithuania:
                        self.assertEqual(self.pick("PLC", dynasty=dynasty, owns=set(), **land, **was)[0],
                                         f"PLC_lithuania{version}{king}")

    def test_every_elected_king_can_be_shown(self):
        """The list only has dynasties that EU4 can write, each with its picture."""
        texts = self.flag_entries["flag_POL"]["text"]
        keys = [eu4_state.text_value(text["localisation_key"]) for text in texts]
        self.assertEqual(len(keys), len(set(keys)))
        for key in keys[:-1]:
            self.assertIn(key, self.manifest)
            self.assertIn(key.replace("POL_", "PLC_", 1), self.manifest)
        self.assertEqual(keys[-1], "POL")

    def test_kings_of_great_britain(self):
        """Nassau and Hanover put a shield on the royal arms, also after 1600."""
        france = {183}
        houses = {"van Oranje": "nassau", "von Nassau": "nassau", "von Hannover": "hanover"}
        for owns, arms in ((set(), "GBR_no_fleurs"), (france, "GBR_fleurs_no_ireland")):
            for dynasty, king in houses.items():
                for year in (1500, 1750):
                    with self.subTest(arms=arms, dynasty=dynasty, year=year):
                        self.assertEqual(self.pick("GBR", dynasty=dynasty, owns=owns, year=year, gov="monarchy")[0],
                                         f"{arms}_king_{king}")
        # Everyone else keeps the usual flag, and a republic has no king.
        self.assertEqual(self.pick("GBR", dynasty="Stuart", owns=set(), year=1500, gov="monarchy")[0], "GBR_no_fleurs")
        self.assertEqual(self.pick("GBR", dynasty="Stuart", owns=set(), year=1750, gov="monarchy")[0], "GBR")
        self.assertEqual(self.pick("GBR", dynasty="von Hannover", owns=set(), year=1750, gov="republic")[0],
                         "GBR_republic")
        # The shield is for Great Britain alone.
        self.assertNotIn("_king_", self.pick("HAN", dynasty="von Hannover")[0])

    def test_AVE_formation_uses_default_english_arms(self):
        self.assertFalse(sim.history_ctx("AVE")["owns"])
        self.assertNotIn("AVE", sim.SUBJECT_OF)
        self.assertNotIn("flag_AVE", self.flag_entries)
        self.assertEqual(self.pick("AVE"), ("ENG_quarterly_france_ancient", "Angevin Kingdom"))
        flags = os.path.join(HERE, "gfx", "flags")
        with open(os.path.join(flags, "AVE.tga"), "rb") as ave, open(
                os.path.join(flags, "ENG_quarterly_france_ancient.tga"), "rb") as eng:
            self.assertEqual(ave.read(), eng.read())

    def test_ANJ_anjou_flags(self):
        # Both the renderer and runtime bypass scripted art for EU4ctx tags.
        with open(os.path.join(HERE, "tools", "eu4ctx_stems.txt")) as stems:
            self.assertNotIn("ANJ", stems.read().split())
        self.assertEqual(self.manifest["ANJ"], "ANJ")
        flags = os.path.join(HERE, "gfx", "flags")
        self.assertFalse(any(name.startswith("AVE_") for name in os.listdir(flags)))
        self.assertFalse(any(key.startswith("AVE_") for key in self.manifest))
        # EU5 gives Anjou the arms of Valois where that country does not exist.
        # EU4 never has it: Anjou keeps its own Valois arms (flag_exceptions.tsv).
        for dynasty in (None, "de Valois", "de Valois-Anjou"):
            for existing in (set(), {"VLS"}):
                base = "ANJ_valois" if dynasty else "ANJ"
                for year, suffix in ((1452, ""), (1453, "_three_fleurs")):
                    with self.subTest(dynasty=dynasty, existing=existing, year=year):
                        key = sim.entry_key(self.flag_entries["flag_ANJ"], "ANJ", {
                            "dynasty": dynasty, "existing_tags": existing, "year": year})
                        self.assertEqual(key, base + suffix)
                        self.assertTrue(os.path.isfile(os.path.join(flags, key + ".tga")))

    def test_arms_are_not_borrowed_from_countries_eu4_lacks(self):
        """EU5 lends Anjou and Champagne the arms of Valois and Sancerre while
        those do not exist. In EU4 they never do, so it would always be so."""
        used = {eu4_state.text_value(text["localisation_key"]) for tag in ("ANJ", "CHP")
                for text in self.flag_entries["flag_" + tag]["text"]}
        self.assertFalse(used & {"VLS", "VLS_three_fleurs", "SAN"})
        self.assertEqual(self.pick("CHP")[0], "CHP")

    def test_selection_screen_shows_the_flag_of_the_union(self):
        """Before the game starts EU4 reads the junior partner's own history."""
        for tag, dynasty, flag in (("HOL", "de Bourgogne", "HOL"), ("LOR", "de Valois", "LOR_capetian"),
                                   ("NAP", "de Trastámara", "NAP_aragonese_quarterly")):
            with self.subTest(tag=tag):
                rulers = [(when, block["monarch"][0]) for when, block in eu4_state._dated(eu4_state._country_history(tag))
                          if when <= (1444, 11, 11) and "monarch" in block]
                self.assertEqual(eu4_state.text_value(rulers[-1][1]["dynasty"]), dynasty)
                self.assertEqual(self.pick(tag, dynasty=dynasty)[0], flag)

    def test_ENG_commonwealth(self):
        ireland = {375}
        own = sim.history_ctx("ENG")["owns"]
        self.assertEqual(self.pick("ENG", gov="republic", owns=own | ireland)[0], "ENG_commonwealth")
        self.assertNotEqual(self.pick("ENG", owns=own | ireland)[0], "ENG_commonwealth")

    def test_ENG_is_a_kingdom_again_after_1660(self):
        """EU4's own history leaves England a republic after the Restoration."""
        self.assertEqual(sim.history_ctx_at("ENG", (1659, 6, 1))["gov"], "republic")
        ctx = sim.history_ctx_at("ENG", (1701, 9, 1))
        self.assertEqual(ctx["gov"], "monarchy")
        self.assertEqual(sim.picks("ENG", ctx)[0], "ENG")

    def test_SCA_formed_by_scania(self):
        self.assertEqual(self.pick("SCA", former_tags={"SKN"})[0], "SCA_skane")
        self.assertEqual(self.pick("SCA", culture="danish")[0], "SCA_denmark")

    def test_NAV_evreux(self):
        """The House of Evreux quartered Navarre with Evreux, in EU4 part of Caux (167)."""
        self.assertEqual(self.pick("NAV")[0], "NAV_aragon")
        self.assertEqual(self.pick("NAV", owns=sim.history_ctx("NAV")["owns"] | {167})[0], "NAV_evreux")
        king = sim.history_ctx_at("NAV", (1400, 1, 1))["dynasty"]  # as EU4 spells it
        self.assertEqual(self.pick("NAV", dynasty=king)[0], "NAV_evreux")

    # --- rank tiers -------------------------------------------------
    def test_ANH_ascanian_flag_after_1458(self):
        self.assertEqual(self.pick("ANH", year=1458)[0], "ANH")
        self.assertEqual(self.pick("ANH", year=1459)[0], "ANH_ascanian")

    def test_TIR_gorz_quartering_tracks_gorz_ownership(self):
        for holdings, expected in (
            ({"owns": set(), "existing_tags": {"GOR"}}, "TIR"),
            ({"owns": {1769}, "existing_tags": set()}, "TIR_gorz"),
            ({"owns": {1769}, "existing_tags": {"GOR"}}, "TIR"),
            ({"owns": set(), "subject_tag": "GOR", "subject_owns": {1769},
              "existing_tags": {"GOR"}}, "TIR_gorz"),
        ):
            with self.subTest(holdings=holdings):
                self.assertEqual(self.pick("TIR", rank=0, **holdings)[0], expected)

    def test_ELS_alsace_name_follows_culture(self):
        # EU5-1444 ELS court-language names translated to EU4 cultures.
        for culture, expected in (("swabian", "Elsass"), ("swiss", "Elsass"),
                                  ("cosmopolitan_french", "Alsace"),
                                  ("wallonian", "Alsace"),
                                  ("occitain", "Alsace")):
            with self.subTest(culture=culture):
                name = self.pick("ELS", culture=culture,
                                 culture_group={"swabian": "germanic", "swiss": "germanic"}.get(culture, "french"))[1]
                self.assertIn(expected, name)
                if expected == "Alsace":
                    self.assertNotIn("Elsass", name)

    def test_wittelsbach_flags_follow_the_effective_dynasty(self):
        for tag in ("HAI", "HOL", "PAL"):
            for regency in (False, True):
                with self.subTest(tag=tag, regency=regency):
                    wittelsbach = self.pick(tag, dynasty="von Wittelsbach",
                                            has_regency=regency, has_heir=False)
                    other = self.pick(tag, dynasty="de Valois",
                                      has_regency=regency, has_heir=True)
                    self.assertEqual(wittelsbach[0], tag + "_wittelsbach")
                    self.assertEqual(other[0], tag)

    def test_BYT_hohenzollern_dynasty_flag(self):
        # Both EU4 flag picks use BYT stems. The manifest supplies the
        # matching Kulmbach arms from EU5-1444.
        self.assertEqual(self.pick("BYT", dynasty="von Hohenzollern")[0],
                         "KUL_brandenburg")
        ctx = dict(sim.history_ctx("BYT"), dynasty="von Wettin")
        self.assertEqual(sim.entry_key(self.flag_entries["flag_BYT"], "BYT", ctx), "BYT")
        self.assertEqual(self.manifest["BYT"], "KUL")
        self.assertEqual(self.manifest["KUL"], "KUL")

    # Ties that vanilla's Shadow Kingdom counts as loyalty to the emperor.
    GHIBELLINE = {
        "ally": {"allies": {"HAB"}},
        "subject": {"is_subject": True, "subject_of": "HAB"},
        "opinion": {"opinions": {"HAB": 150}},
        "reined in": {"in_hre": True,
                      "country_flags": {"reined_in_for_shadow_kingdom"}},
        "emperor": {"is_emperor": True},
    }
    GUELPH = {
        "ally": {"allies": {"PAP"}},
        "subject": {"is_subject": True, "subject_of": "PAP"},
        "opinion": {"opinions": {"PAP": 150}},
        "controller": {"is_papal_controller": True},
    }

    def party_flag(self, tag, **ov):
        """The stem itself. pick() replaces a stem named after its tag."""
        unknown = len(sim.UNKNOWN)
        ctx = dict(sim.history_ctx(tag), existing_tags={tag, "PAP", "HAB"})
        key = sim.entry_key(self.flag_entries["flag_" + tag], tag, dict(ctx, **ov))
        self.assertEqual(sim.UNKNOWN[unknown:], [], "simulator skipped a trigger")
        return key

    def test_ghibelline_flags_follow_ties_to_the_emperor(self):
        for tag, plain, ghibelline in (("LAN", "LAN", "FLO_red"),
                                       ("PDV", "PDV", "PAD_ghibellines"),
                                       ("VEN", "VEN_peace", "VEN_eagle"),
                                       ("VRN", "VRN", "VER_scaglieri")):
            for in_hre in (True, False):
                with self.subTest(tag=tag, in_hre=in_hre):
                    # Neither HRE membership nor the Pope makes a Ghibelline.
                    self.assertEqual(self.party_flag(tag, in_hre=in_hre), plain)
                    self.assertEqual(self.party_flag(tag, in_hre=in_hre,
                                                     allies={"PAP"}), plain)
            for tie, ctx in self.GHIBELLINE.items():
                with self.subTest(tag=tag, tie=tie):
                    self.assertEqual(self.party_flag(tag, **ctx), ghibelline)

    def test_VEN_sword_when_at_war(self):
        self.assertEqual(self.party_flag("VEN", is_at_war=True), "VEN_VEN")
        self.assertEqual(self.party_flag("VEN", is_at_war=True, allies={"HAB"}),
                         "VEN_eagle_sword")
        # The base stem VEN holds the peacetime arms.
        self.assertEqual(self.manifest["VEN_VEN"], "VEN")

    def test_ghibelline_limits(self):
        for case, ctx in {
            "low opinion": {"opinions": {"HAB": 149}},
            "reined in, then left the HRE": {
                "in_hre": False, "country_flags": {"reined_in_for_shadow_kingdom"}},
            "not Christian": {"allies": {"HAB"}, "religion": "sunni"},
            "capital outside Italy": {"allies": {"HAB"}, "capital": 183},
            "HRE dismantled": {"allies": {"HAB"}, "emperor": None},
            "former emperor": {"allies": {"HAB"}, "emperor": "BOH"},
        }.items():
            with self.subTest(case):
                self.assertEqual(self.party_flag("LAN", **ctx), "LAN")

    def test_BLG_guelph_flag_follows_ties_to_the_pope(self):
        for tie, ctx in self.GUELPH.items():
            with self.subTest(tie):
                self.assertEqual(self.party_flag("BLG", **ctx), "BLG_guelphs")
        for case, ctx in {
            "no tie": {},
            "in the HRE": {"in_hre": True},
            "Ghibelline": {"allies": {"HAB"}},
            "allied to both": {"allies": {"HAB", "PAP"}},
            "no Papal State": {"allies": {"PAP"}, "existing_tags": {"BLG", "HAB"}},
        }.items():
            with self.subTest(case):
                self.assertEqual(self.party_flag("BLG", **ctx), "BLG")

    def test_ITA_party_flags(self):
        ctx = {"capital": 118, "religion": "catholic", "year": 1600}
        self.assertEqual(self.party_flag("ITA", **ctx), "ITA_guelph")
        for tie, tied in self.GHIBELLINE.items():
            with self.subTest(tie):
                self.assertEqual(self.party_flag("ITA", **ctx, **tied), "ITA_ITA")
        for founder, arms in (("LAN", "florence"), ("VRN", "verona"), ("MLO", "milano"),
                              ("VEN", "venice"), ("GEN", "genoa"), ("PIS", "pisa")):
            with self.subTest(founder=founder):
                was = dict(ctx, former_tags={founder})
                self.assertEqual(self.party_flag("ITA", **was), f"ITA_{arms}")
                self.assertEqual(self.party_flag("ITA", **was, allies={"HAB"}),
                                 f"ITA_{arms}_ghibelline")
        # The base stem ITA holds the Guelph arms.
        self.assertEqual(self.manifest["ITA_ITA"], "ITA")

    def test_flag_conditions_use_eu4_country_codes(self):
        """EU5 codes that are another country, or none, in EU4."""
        text = S._read(os.path.join(HERE, "customizable_localization", "dynamic_flags_eu5.txt"))
        defs = S.definitions()
        used = {code for _, a, b in S._blocks(text, r"\btrigger\s*=\s*\{")
                for cond in S.expand(S.parse(text[a:b]), defs)
                for code in re.findall(r"\b(?:exists|tag|was_tag) = ([A-Z]{3})\b", S.fmt(cond))}
        # EU5 Florence, Verona, Galicia, Majorca, Mann, Ryukyu, Zeeland, ...
        self.assertEqual(used & {"FLO", "VER", "GLC", "MLL", "MNN", "NSL", "TIS", "ZEE",
                                 "ARB", "HSC", "KAS", "KLN", "PRK"}, set())
        self.assertLessEqual({"LAN", "VRN", "GAL", "MJO"}, used)

    def _conditions(self):
        for path in glob.glob(S.CL_GLOB):
            text = S._read(path)
            for _, a, b in S._blocks(text, r"\btrigger\s*=\s*\{"):
                yield S.parse(text[a:b])

    def test_shared_triggers_are_defined_and_shared(self):
        """A misspelled or missing scripted trigger is a silent error in EU4."""
        defs = S.definitions()
        used = re.findall(r"\bdti_\w+(?= = (?:yes|no|\{ \w+ = ))",
                          "".join(map(S._read, glob.glob(S.CL_GLOB) + [S.OUT])))
        self.assertEqual(set(used), set(defs))
        self.assertEqual([n for n in defs if used.count(n) < S.MIN_USES], [])
        seen = set()  # defined before use, so never circular
        for name, conds in defs.items():
            self.assertLessEqual(set(S.refs(conds, defs)), seen, name)
            seen.add(name)

    def test_triggers_with_arguments(self):
        """Calls name every $argument$ of the trigger, and expand to it."""
        defs = S.definitions()
        shapes = {n: set(re.findall(r"\$(\w+)\$", " ".join(map(S.fmt, c)))) for n, c in defs.items()}
        def calls(conds):
            for c in conds:
                if c[0] in shapes:
                    self.assertEqual({a[0] for a in c[1]} if len(c) == 2 else set(), shapes[c[0]], c)
                elif len(c) == 2:
                    calls(c[1])
        for conds in [*self._conditions(), *defs.values()]:
            calls(conds)
        self.assertEqual(
            S.ident(("AND", S.simplify_list(S.expand(defs["dti_aragon_ownership_trigger"], defs)))),
            S.ident(("AND", S.parse("OR = { owns = 213 any_subject_country = { owns = 213 } }"
                                    " OR = { NOT = { exists = ARA } any_subject_country = { tag = ARA } }"))))

    def test_later_theocracies_and_free_cities_need_no_tag_list(self):
        """Titles follow the government, not who holds it in 1444."""
        def name(tag, **over):
            return sim.name_of(tag, dict(sim.history_ctx(tag), rank=1, **over)).full
        clergy = dict(gov="theocracy", reforms={"leading_clergy_reform"})
        self.assertEqual(name("BAV", **clergy), "Prince-Bishopric of Bavaria")
        self.assertEqual(name("MAG", **clergy), "Prince-Archbishopric of Magdeburg")
        city = dict(gov="republic", reforms={"free_city"})
        for tag in ("ULM", "HES", "WBG"):
            self.assertRegex(name(tag, **city), "^Free City of ")

    def test_every_name_is_used(self):
        names = {f"dti_{n}_trigger" for n in (*S.NAMED, *S.LANGUAGES, *S.COMBINED, *S.PARAMS)}
        self.assertEqual(names - set(S.definitions()), set())

    def test_names_of_other_countries_are_left_to_them(self):
        """Bharat (BHA) and Eranshahr (ERS) are countries of their own in EU4."""
        self.assertEqual(self.pick("HIN", religion="hinduism"), ("HIN_bharat", "Hindustani Empire"))
        self.assertEqual(self.pick("PER", religion="zoroastrian")[1], "Persian Empire")

    def test_culture_lists_follow_eu5(self):
        import trigger_translator as T
        self.assertEqual(T.group_expr("japanese_group"), "culture_group = japanese_g")
        self.assertIn("aragonese", T.group_expr("iberian_group"))
        self.assertNotIn("finnish", T.language_expr("scandinavian_language"))
        self.assertEqual(T.language_expr("latin_language"), "culture_group = latin")

    def test_eu4_only_cultures_take_the_arms_of_their_group(self):
        for culture in ("mongol", "chahar", "altaic_new"):
            self.assertEqual(self.pick("YUA", culture=culture)[0], "CHI_Yuan")
        self.assertEqual(self.pick("YUA", culture="manchu")[0], "CHI")

    def test_starting_reforms_come_from_the_setup(self):
        import trigger_translator as T
        margraves = T.translate_cond("has_reform", None, "government_reform:margraviate")[0]
        for tag in ("BAD", "BRA", "MEI", "SZO"):
            self.assertIn(f"tag = {tag} ", margraves)
        self.assertNotIn("tag = HES ", margraves)

    def test_eu5_titles_by_language(self):
        titles = {s: self.pick("ITZ", rank=s)[1] for s in (0, 1)}
        self.assertEqual(titles, {0: "Kuchkabal of Itza", 1: "Cah of Itza"})

    def test_eyalets(self):
        """Eyalet-i X, whatever the title and dynasty of the country are."""
        want = {"TUN": "Tunus", "HUN": "Macaristan", "PER": "Pers", "MAM": "Misir", "SER": "Semendire",
                "KAR": "Karaman", "CND": "Kastamonu", "BYZ": "Kostantiniyye", "AFG": "Kabul", "FRN": "Frankfurt"}
        for tag, land in want.items():
            for state in ({"subject_type": "eyalet"}, {"subject_type": "core_eyalet"},
                          {"subject_type": "vassal", "reforms": {"eyalet_government"}}):
                with self.subTest(tag=tag, **state):
                    ctx = {**sim.history_ctx(tag), "is_subject": True, "subject_of": "TUR", **state}
                    self.assertEqual(sim.name_of(tag, ctx).full, f"Eyalet-i {land}")
                    self.assertEqual(sim.name_of(tag, ctx).map, land)
        per = {**sim.history_ctx("PER"), "is_subject": True, "subject_of": "TUR", "subject_type": "eyalet"}
        self.assertEqual(sim.name_of("PER", per).adjective, "Persian")

    def test_party_conditions_live_in_one_place(self):
        defs = S.definitions()
        self.assertIn(("NOT", (("dti_ghibellines_trigger", "=", "yes"),)), defs["dti_guelphs_trigger"])
        for path in glob.glob(S.CL_GLOB):
            self.assertNotIn("reined_in_for_shadow_kingdom", S._read(path))

    def test_repeated_dynasties_and_dates_are_shared(self):
        """Only a list of several houses may spell out a shared dynasty."""
        found = []
        def walk(conds, listed=False):
            for c in conds:
                if len(c) == 2:
                    walk(c[1], c[0] == "OR" and sum(x[0] == "dynasty" for x in c[1]) > 1)
                elif c[0] in ("dynasty", "is_year") and not listed and c != S.NEVER:
                    found.append(c)
        for conds in self._conditions():
            walk(conds)
        self.assertEqual({S.fmt(c) for c in found if found.count(c) > 1}, set())

    def test_entries_and_triggers_are_fully_folded(self):
        """Refolding the committed conditions must not change them."""
        defs = S.definitions()
        folder = S.Folder({n: S.simplify_list(S.expand(c, defs)) for n, c in defs.items()})
        for conds in self._conditions():
            self.assertEqual(folder.conds(S.simplify_list(S.expand(conds, defs))), conds)

    def test_BRA_ruling_house_flags(self):
        # EU5-1444 REPLACE:BRA: the ruling house picks the arms, the rank and
        # the year their version. Every EU4 country has at least duchy rank.
        for house, dynasty in (("hohenzollern", "von Hohenzollern"), ("luxembourg", "von Luxemburg"),
                               ("wittelsbach", "von Wittelsbach")):
            with self.subTest(house=house):
                self.assertEqual(self.pick("BRA", dynasty=dynasty, rank=1, year=1599)[0], f"BRA_{house}_duchy")
                self.assertEqual(self.pick("BRA", dynasty=dynasty, rank=1, year=1600)[0], f"BRA_{house}_kingdom")
                self.assertEqual(self.pick("BRA", dynasty=dynasty, rank=2, year=1444)[0], f"BRA_{house}_kingdom")
        # Any other dynasty keeps the plain crowned arms.
        self.assertEqual(self.pick("BRA", dynasty="von Wettin", rank=1)[0], "BRA_crown")
        self.assertEqual(self.pick("BRA", dynasty="von Wettin", rank=1, year=1600)[0], "BRA_crown_scepter_sword")

    def test_BEL_flag_follows_government(self):
        self.assertEqual(self.pick("BEL", gov="republic")[0], "BEL")
        self.assertEqual(self.manifest["BEL_BEL"], "BEL")
        for government in ("monarchy", "theocracy"):
            with self.subTest(government=government):
                self.assertEqual(self.pick("BEL", gov=government)[0], "BEL_brabant")

    def test_WUR_early_kingdom_banner_requires_all_three_provinces(self):
        holdings = {70, 4713, 1872}
        self.assertEqual(self.pick("WUR", owns=holdings)[0], "WUR_kingdom_early")
        for missing in holdings:
            with self.subTest(missing=missing):
                self.assertEqual(self.pick("WUR", owns=holdings - {missing})[0], "WUR")
        self.assertEqual(self.pick("WUR", year=1700, rank=3, dev=0,
                                   owns={70, 4713})[0], "WUR_late_kingdom")
        self.assertEqual(self.pick("WUR", gov="republic", owns=holdings)[0], "WUR_lozengy")
        self.assertEqual(self.pick("WUR", gov="republic", owns=holdings,
                                   add_reform="revolutionary_republic")[0], "WUR_tricolor")

    def test_BEL_revolutionary_republic_uses_tricolor(self):
        entry = sim.load_entries("dynamic_flags_revolutionary.txt")["flag_revolutionary_BEL"]
        ctx = dict(sim.history_ctx("BEL"), gov="republic", reforms={"revolutionary_republic_reform"})
        self.assertEqual(sim.entry_key(entry, "BEL", ctx), "BEL_revolutionary_tricolor")

    def test_NSA_ducal_arms_require_all_three_territories(self):
        holdings = {77, 80, 85, 1761, 4767}
        self.assertEqual(self.pick("NSA", owns=holdings)[0], "NSA_ducal_arms")
        for missing in holdings:
            with self.subTest(missing=missing):
                self.assertEqual(self.pick("NSA", owns=holdings - {missing})[0], "NSA")
        self.assertEqual(self.pick("NSA", owns=holdings,
                                   add_reform="revolutionary_republic")[0], "NSA_duchy")

    def test_NSA_ducal_arms_accept_the_matching_vassal(self):
        territories = {"TRI": {80}, "KOL": {85}, "PAL": {77, 1761, 4767}}
        holdings = set().union(*territories.values())
        for subject, provinces in territories.items():
            with self.subTest(subject=subject):
                direct = holdings - provinces
                self.assertEqual(self.pick("NSA", owns=direct, subject_tag=subject,
                                           subject_country_type="vassal")[0], "NSA_ducal_arms")
                self.assertEqual(self.pick("NSA", owns=direct, subject_tag=subject,
                                           subject_country_type="personal_union")[0], "NSA")

    def test_BRA_house_flags_as_subject(self):
        # A subject of Bavaria or Luxembourg bears its overlord's version.
        for overlord, house in (("BAV", "wittelsbach"), ("LUX", "luxembourg")):
            self.assertEqual(self.pick("BRA", dynasty="von Wettin", subject_of=overlord,
                                       existing_tags={"BRA", overlord})[0], f"BRA_{house}_duchy")

    def test_LUX_brandenburg_flag_requires_brandenburg_as_vassal(self):
        for subject, subject_type, expected in (
            ("BRA", "vassal", "LUX_brandenburg"),
            ("BRA", "personal_union", "LUX"),
            ("BRA", "march", "LUX"),
            ("BOH", "vassal", "LUX"),
            (None, None, "LUX"),
        ):
            with self.subTest(subject=subject, subject_type=subject_type):
                self.assertEqual(self.pick("LUX", subject_tag=subject,
                                           subject_country_type=subject_type)[0], expected)

    def test_FRI_monarchy_west_frisia_flag(self):
        # User-directed: monarchy Friesland takes the EU5-1444 WFR
        # (West Frisia) flag; republic keeps plain FRI.
        self.assertEqual(self.pick("FRI", gov="monarchy")[0], "FRI_monarchy")
        self.assertEqual(self.pick("FRI")[0], "FRI")

    def test_TUR_empire_rank_ottoman_empire(self):
        # rank_empire (Ottoman) replaces Sublime at empire rank.
        self.assertEqual(self.pick("TUR", rank=3), ('TUR', 'Ottoman Empire'))

    def test_TUR_duchy_rank_sublime_state(self):
        # Sublime Ottoman State is the below-empire Ottoman title.
        self.assertEqual(self.pick("TUR", rank=1), ('TUR', 'Sublime Ottoman Beylik'))

    def test_FRA_empire_rank_french_empire(self):
        self.assertEqual(self.pick("FRA", rank=3), ('FRA_renaissance', 'French Empire'))

    def test_FRA_duchy_rank_duchy_of_france(self):
        self.assertEqual(self.pick("FRA", rank=1), ('FRA_renaissance', 'Duchy of France'))

    def test_ENG_empire_rank_english_empire(self):
        self.assertEqual(self.pick("ENG", rank=3), ('ENG_quarterly_france', 'English Empire'))

    def test_MAM_duchy_rank_kingdom_floor_sultanate(self):
        # Mamluk kingdom floor: no duchy-tier Mamluk text exists.
        self.assertEqual(self.pick("MAM", rank=1), ('MAM', 'Mamlūk Emirate of Egypt'))

    def test_MAM_empire_rank_caliphate(self):
        self.assertEqual(self.pick("MAM", rank=3), ('MAM', 'Mamlūk Caliphate of Egypt'))

    def test_HAB_empire_rank_stays_archduchy(self):
        # HRE emperor rank (EU4 field 3) must not title Austria
        # "Empire": archduchy flavour text (no rank condition) wins
        # over the govname, prefix-rank-of-name construction.
        self.assertEqual(self.pick("HAB", rank=3), ('HAB', 'Archduchy of Austria'))
        self.assertEqual(self.pick("HAB", rank=3, is_emperor=True, dev=400),
                         ('HAB', 'Archduchy of Austria'))

    def test_HUN_sunni_sultanate(self):
        # Exotic govname words (KIRALYSAG) fall through to the rank
        # entry: Christians get Kingdom, Muslims get Sultanate.
        self.assertEqual(self.pick("HUN", religion="sunni"),
                         ('HUN', 'Sultanate of Hungary'))
        self.assertEqual(self.pick("HUN"), ('HUN', 'Kingdom of Hungary'))

    def test_PHA_tribal_chiefdom(self):
        # EU4's PHA is tribal. As a theocracy it is a monastery, like every
        # Tibetan theocracy in EU5-1444.
        self.assertEqual(self.pick("PHA"), ('PHA', 'Chiefdom of the Phagmodrupa'))
        themed = self.pick("PHA", gov="theocracy", set_reforms={"theocracy_mechanic"})
        self.assertEqual(themed[1], "Phagmodrupa Monastery")

    def test_rival_plain_base_names(self):
        # resolveShortName (rival selection list) returns the plain
        # base name (Name.short), never the full constructed title.
        for tag, plain in (("PHA", "Phagmodrupa"), ("UTS", "Rinpungpa")):
            self.assertEqual(sim.name_of(tag, sim.history_ctx(tag)).short, plain)

    def test_short_name_overrides(self):
        # <tag>_SHORT overrides: the tight-list name is the polity's
        # collective name, not its EU5 base element (constructions unchanged).
        for tag, short, base, full in (
                ("MAM", "Mamluks", "Egypt", "Mamlūk Sultanate of Egypt"),
                ("KHA", "Mongols", "Mongol", "Mongol Horde"),
                ("MGE", "Mongol Empire", "Mongol", "Mongol Khāghānate"),
                ("TIM", "Timurids", "Timurid", "Timurid Empire"),
                ("MUG", "Mughals", "Mughal", "Mughal Empire"),
                ("COC", "Cocomes", "Cocom", "Kuchkabal of Cocom"),
                ("DAU", "Dauphiné", "Viennois", "Dauphinate of Viennois")):
            name = sim.name_of(tag, sim.history_ctx(tag))
            self.assertEqual(name.short, short, tag)
            self.assertEqual(name.base, base, tag)
            self.assertEqual(name.full, full, tag)

    def test_PAL_short_name(self):
        # PAL's EU5 base element is the Rhine, so the full name is
        # "Electoral Palatinate of the Rhine"; its short name (tight lists,
        # declare-war entries) is overridden to "Palatinate" (PAL_SHORT).
        name = sim.name_of("PAL", sim.history_ctx("PAL"))
        self.assertEqual(name.short, "Palatinate")
        self.assertEqual(name.base, "Rhine")
        self.assertEqual(name.full, "Electoral Palatinate of the Rhine")

    def test_JAP_empire_and_ashikaga_shogunate(self):
        # JAP is Imperial Japan (Empire of Japan at empire tier); the
        # Ashikaga shogunate name belongs to the separate Ashikaga
        # tag (dynasty-triggered construction rule, any tag).
        # Any monarch has the chrysanthemum, not only the imperial house.
        for dynasty in ("Yamana", "Yamato"):
            self.assertEqual(self.pick("JAP", dynasty=dynasty), ('JAP_monarchy', 'Empire of Japan'))
        self.assertEqual(self.pick("JAP", gov="republic")[0], "JAP")
        self.assertEqual(
            self.pick("ASH", dynasty="Ashikaga", gov="monarchy",
                      culture="togoku", culture_group="japanese_g",
                      rank=3, set_reforms={"shogunate"}),
            ('ASH', 'Ashikaga Shogunate'))

    def test_emperor_tier_by_development(self):
        # Dynamic Names Redux HRE_EMPEROR_* bands: the emperor dignity
        # (EU4 rank 3) must not shoot the country name to Empire;
        # tier follows development (<50 county, <300 duchy, <1000
        # kingdom, >=1000 natural empire).
        self.assertEqual(self.pick("BOH", dynasty="von Habsburg", rank=3, is_emperor=True, dev=30),
                         ('BOH', 'County of Bohemia'))
        self.assertEqual(self.pick("BOH", dynasty="von Habsburg", rank=3, is_emperor=True, dev=150),
                         ('BOH', 'Duchy of Bohemia'))
        self.assertEqual(self.pick("BOH", dynasty="von Habsburg", rank=3, is_emperor=True, dev=400),
                         ('BOH', 'Kingdom of Bohemia'))
        self.assertEqual(self.pick("BOH", dynasty="von Habsburg", rank=3, is_emperor=True, dev=1200),
                         ('BOH', 'Bohemian Empire'))

    def test_CND_county_rank_minor_beylik(self):
        # rank_county_turkish -> "Minor" prefix + Beylik.
        self.assertEqual(self.pick("CND", rank=0), ('CND', 'Minor Beylik of the Candarids'))

    def test_CND_kingdom_rank_sultanate(self):
        self.assertEqual(self.pick("CND", rank=2), ('CND', 'Sultanate of the Candarids'))

    # --- Emperor of China -------------------------------------------
    def test_MNG_empire_without_celestial_empire(self):
        # EU5 rank_empire_dynasty trigger is OR (Chinese court language
        # OR middle-kingdom leadership): east_asian culture group alone
        # fires the Great/Dynasty construction with or without the
        # EU4 celestial_empire reform proxy.
        self.assertEqual(self.pick("MNG", rank=3, set_reforms=set()),
                         ('CHI_Ming_dragon', 'Great Míng'))

    def test_MNG_empire_with_celestial_empire_great_ming(self):
        self.assertEqual(self.pick("MNG", rank=3, add_reform="celestial_empire"),
                         ('CHI_Ming_dragon', 'Great Míng'))

    def test_CAS_empire_with_celestial_empire_great_castile(self):
        self.assertEqual(self.pick("CAS", rank=3, add_reform="celestial_empire"),
                         ('CAS_castile_leon', 'Great Castile'))

    def test_CAS_kingdom_with_celestial_empire_no_great(self):
        # EoC "Great" prefix only applies via the empire construction.
        self.assertEqual(self.pick("CAS", rank=2, add_reform="celestial_empire"),
                         ('CAS_castile_leon', 'Castile'))

    # --- dynasty-gated titles ---------------------------------------
    def test_MUG_empire_timurid_dynasty_mughal_empire(self):
        self.assertEqual(self.pick("MUG", rank=3, dynasty="Timurid"),
                         ('MUG', 'Mughal Empire'))

    def test_MUG_empire_other_dynasty_still_mughal_empire(self):
        self.assertEqual(self.pick("MUG", rank=3, dynasty="Smith"),
                         ('MUG', 'Mughal Empire'))

    def test_KHO_timurid_dynasty_timurid_emirate(self):
        # EU4 KHO history ruler dynasty is Timurid at start.
        self.assertEqual(self.pick("KHO"), ('TIG', 'Timurid Emirate of Nīshāpūr'))

    def test_KHO_other_dynasty_plain_emirate(self):
        self.assertEqual(self.pick("KHO", dynasty="Smith"),
                         ('TIG', 'Sheikhdom of Nīshāpūr'))

    def test_KHO_timurid_heir_in_regency_counts(self):
        self.assertEqual(self.pick("KHO", dynasty="Timurid", has_regency=True),
                         ('TIG', 'Timurid Emirate of Nīshāpūr'))

    def test_GRA_nasrid_dynasty_nasrid_emirate(self):
        # EU4 GRA history ruler dynasty is Nasrid at start.
        self.assertEqual(self.pick("GRA"), ('GRA', 'Nasrid Emirate of Granada'))

    def test_GRA_other_dynasty_plain_emirate(self):
        self.assertEqual(self.pick("GRA", dynasty="Smith"),
                         ('GRA', 'Emirate of Granada'))

    def test_MOR_marinid_dynasty_marinid_title(self):
        # EU5 kingdom-section order: marinids text (dynasty Marinid)
        # precedes wattasids text (also keyed to Marinid dynasty) and
        # wins first-match, as in EU5.
        self.assertEqual(self.pick("MOR", dynasty="Marinid"),
                         ('MOR', 'Marinid Sultanate of Morocco'))

    def test_NOG_tier_suffixes(self):
        # EU5-1444 nogai horde rules ported as construction templates:
        # stem Nogai + Yurt at county/duchy, Horde at kingdom/empire.
        self.assertEqual(self.pick("NOG", rank=1), ('NOG', 'Nogai Yurt'))
        self.assertEqual(self.pick("NOG", rank=2), ('NOG', 'Nogai Horde'))
        self.assertEqual(self.pick("NOG", rank=3), ('NOG', 'Nogai Horde'))

    def test_MOR_other_dynasty_plain_sultanate(self):
        self.assertEqual(self.pick("MOR", dynasty="Smith"),
                         ('MOR', 'Sultanate of Morocco'))

    def test_TUN_hafsid_dynasty_hafsid_title(self):
        self.assertEqual(self.pick("TUN", dynasty="Hafsid"),
                         ('TUN', 'Hafsid Sultanate of Tunis'))

    def test_TUN_other_dynasty_plain_sultanate(self):
        self.assertEqual(self.pick("TUN", dynasty="Smith"),
                         ('TUN', 'Sultanate of Tunis'))

    # --- Gurkani unification (TIM) ----------------------------------
    def test_TIM_gurkani_unified_all_conditions_gurkani_empire(self):
        # gurkani_unified: is_emperor + owns core provinces + Timurid.
        self.assertEqual(
            self.pick("TIM", is_emperor=True, dynasty="Timurid",
                      owns={454, 446, 429, 2213, 2218, 453, 1973}),
            ('TIM', 'Gurkani Empire'))

    def test_TIM_gurkani_missing_province_timurid_empire(self):
        self.assertEqual(
            self.pick("TIM", is_emperor=True, dynasty="Timurid",
                      owns={454, 446, 429, 2213, 2218, 1973}),
            ('TIM', 'Timurid Empire'))

    def test_TIM_gurkani_not_emperor_timurid_empire(self):
        self.assertEqual(
            self.pick("TIM", dynasty="Timurid",
                      owns={454, 446, 429, 2213, 2218, 453, 1973}),
            ('TIM', 'Timurid Empire'))

    # --- culture / religion -----------------------------------------
    def test_CND_arabic_culture_emirate_not_beylik(self):
        # rank_duchy_turkish needs EU4 turkish/turkmeni primary culture.
        self.assertEqual(
            self.pick("CND", culture="al_iraqiya_arabic", culture_group="turko_semitic"),
            ('CND', 'Emirate of the Candarids'))

    def test_MFA_non_palaiologos_plain_flag(self):
        # EU5-1444 MFA_paleologos variant fires only under a
        # Palaiologos ruler/heir; other dynasties keep plain MFA.
        self.assertEqual(
            self.pick("MFA", dynasty="Otherdynasty"),
            ('MFA', 'County of Montferrat'))

    def test_FRS_arabic_culture_emirate_not_malikdom(self):
        # Regent heir is Timurid (1442 Simnani regent block): the EU5
        # ruler_or_heir_if_regent Timurid duchy flavour fires at any
        # culture, ahead of the arabic-culture emirate/malikdom texts.
        self.assertEqual(
            self.pick("FRS", culture="al_iraqiya_arabic", culture_group="turko_semitic"),
            ('TIF', 'Timurid Emirate of Shīrāz'))

    def test_GRA_catholic_castilian_spanish_flag_duchy(self):
        self.assertEqual(
            self.pick("GRA", religion="catholic", culture="castilian",
                      culture_group="iberian"),
            ('GRA_spanish', 'Duchy of Granada'))

    # --- PU overlord dynasty (Kalmar/Wittelsbach) -------------------
    def test_SWE_wittelsbach_overlord_foreign_dynasty_flag(self):
        self.assertEqual(
            self.pick("SWE", dynasty="Smith", overlord_dynasty="von Wittelsbach"),
            ('SWE_wittelsbach', 'Kingdom of Sweden'))

    def test_SWE_no_wittelsbach_anywhere_base_flag(self):
        self.assertEqual(
            self.pick("SWE", dynasty="Smith", overlord_dynasty=None),
            ('SWE', 'Kingdom of Sweden'))

    def test_NOR_wittelsbach_overlord_foreign_dynasty_flag(self):
        self.assertEqual(
            self.pick("NOR", dynasty="Smith", overlord_dynasty="von Wittelsbach"),
            ('NOR_wittelsbach', 'Kingdom of Norway'))

    # --- explicit tag rules -----------------------------------------
    def test_TRE_duchy_rank_still_trapezuntine_empire(self):
        self.assertEqual(self.pick("TRE", rank=1), ('TRE', 'Trapezuntine Empire'))

    def test_PAP_empire_rank_still_papal_states(self):
        # rank_kingdom_bishopric excludes PAP: never King-Archbishopric.
        self.assertEqual(self.pick("PAP", rank=3), ('PAP', 'Papal States'))

    def test_TNT_prince_bishopric(self):
        self.assertEqual(self.pick("TNT"), ('TNT', 'Prince-Bishopric of Trent'))

    def test_AUG_rank_change_moves_bishopric_title(self):
        # One ladder on EU4's ranks: duchy, kingdom, empire.
        self.assertEqual(self.pick("AUG"),
                         ('AUG', 'Prince-Bishopric of Augsburg'))
        self.assertEqual(self.pick("AUG", rank=2),
                         ('AUG', 'Prince-Archbishopric of Augsburg'))
        self.assertEqual(self.pick("AUG", rank=3),
                         ('AUG', 'King-Archbishopric of Augsburg'))

    def test_AUG_latin_name_under_latin_cultures(self):
        republic = dict(gov="republic", rank=3, reforms={"republic_mechanic", "oligarchy_reform"})
        self.assertEqual(self.pick("AUG", culture="umbrian", culture_group="latin", **republic),
                         ("AUG", "Most Serene Republic of Augusta Vindelicorum"))
        self.assertNotIn("Vindelicorum", self.pick("AUG", **republic)[1])

    def test_rank_3_republics_keep_their_name(self):
        # The adjective is for the other empires.
        for tag, name in (("VEN", "Venice"), ("FRA", "France"), ("POL", "Poland")):
            title = self.pick(tag, gov="republic", rank=3, reforms={"republic_mechanic", "oligarchy_reform"})[1]
            self.assertTrue(title.endswith(f"Republic of {name}"), title)
        self.assertEqual(self.pick("FRA", rank=3)[1], "French Empire")
        self.assertNotIn("of SPQR", self.pick("ROM", gov="republic", rank=3, reforms={"republic_mechanic"})[1])

    def test_bishoprics_of_one_rank_have_one_title(self):
        """Salzburg became an elector and was called King-Archbishopric beside
        Augsburg's Prince-Archbishopric. EU4 has no rank 0."""
        clergy = dict(gov="theocracy", reforms={"leading_clergy_reform"}, religion="catholic", religion_group="christian")
        for tag in ("AUG", "SLZ", "MAG", "KOL", "PAD", "WBG", "BAV"):
            for rank, title in ((2, "Prince-Archbishopric of "), (3, "King-Archbishopric of ")):
                self.assertTrue(self.pick(tag, rank=rank, **clergy)[1].startswith(title), (tag, rank))
        for tag in sim.EU4_RANKS:
            ctx = sim.history_ctx(tag)
            if ctx["gov"] == "theocracy":
                self.assertIn(ctx["rank"], (1, 2, 3), tag)

    def test_map_min_scale_configured(self):
        # Map labels: full title only when its fit scale against the
        # country blob reaches map_min_scale (tools/shim_config.txt,
        # read by the shim; 0<scale<=1 by construction).
        v = float(sim.SHIM_CFG["map_min_scale"])
        self.assertTrue(0.0 < v <= 1.0)

    def test_construction_cases_live_in_data(self):
        # Bishopric tiers, county-republic constructions and order
        # identities are per-tag texts in the
        # generated entries (porter probe); shim/simulator/config
        # carry no pattern lists or special-case branches for them.
        src = open(os.path.join(HERE, "shim", "dynname_core.cpp")).read()
        self.assertNotIn("reeval_patterns", src)
        self.assertNotIn("plain_guard_patterns", src)
        self.assertNotIn("isBishop", src)
        flavour = open(os.path.join(
            HERE, "customizable_localization", "dyn_country_flavor.txt")).read()
        self.assertIn("rank_county_bishopric", flavour)
        constr = open(os.path.join(
            HERE, "customizable_localization", "dyn_country_name_construction.txt")).read()
        self.assertIn("tag = TEU", constr)
        self.assertIn("tag = FRI", constr)

    def test_prefix_follows_the_title_not_the_tag(self):
        # No tag list decides whether a title takes its EU5 prefix.
        names = open(os.path.join(
            HERE, "customizable_localization", "dynamic_names_core.txt")).read()
        self.assertNotIn("rank_prefix_none", names)
        for tag in ("AAC", "AKM", "ABE"):
            for gov, religion, rank, title in (
                    ("theocracy", "buddhism", 1, "High Theocracy"),
                    ("theocracy", "sunni", 1, "High Sheikhdom"),
                    ("theocracy", "animism", 1, "Holy Principality"),
                    ("republic", "buddhism", 2, "Grand Republic"),
                    ("republic", "sunni", 2, "Grand Republic")):
                self.assertEqual(
                    self.pick(tag, gov=gov, religion=religion, rank=rank, set_reforms=set())[1]
                    .split(" of ")[0], title)
        self.assertEqual(self.pick("LUC", rank=2)[1], "Serene Republic of Lucca")

    def test_colonies_use_the_game_name_table(self):
        colony = dict(gov="republic", is_colonial_nation=True, rank=1, set_reforms={"colonial_government"})
        for name, shown in (("New Spain", "Colony of New Spain"), ("The Caribbean", "Colony of the Caribbean"),
                            ("Thirteen Colonies", "Thirteen Colonies")):
            with self.subTest(name):
                self.assertEqual(self.pick("C01", table_name=(name, ""), **colony)[1], shown)

    def test_former_colonies(self):
        def named(culture, group, capital, table=("New Spain", "New Spanish"), **ctx):
            state = dict(gov="republic", rank=1, year=1700, capital=capital, culture=culture, culture_group=group,
                         is_former_colonial_nation=True, existing_tags=set(), table_name=table)
            return self.pick("C01", **{**state, **ctx})[1]
        # The day it breaks away the government is still that of a colony.
        still = dict(set_reforms={"colonial_government"})
        for culture, group, capital, want in (
                ("castillian", "iberian", 852, "Mexico"), ("breton", "french", 852, "Mexico"),
                ("castillian", "iberian", 484, "Cuba"), ("castillian", "iberian", 488, "Santo Domingo"),
                ("cosmopolitan_french", "french", 488, "Haiti"), ("portugese", "iberian", 753, "Brazil"),
                ("english", "british", 968, "United States of America"),
                ("breton", "french", 968, None)):
            with self.subTest(culture=culture, capital=capital):
                shown = named(culture, group, capital, **still)
                full = want if want and " of " in want else f"Republic of {want or 'New Spain'}"
                self.assertEqual(shown, full)
                self.assertNotIn("Colony", shown)
        mexico = dict(culture="breton", group="french", capital=852)
        self.assertEqual(named(**mexico, gov="monarchy", rank=2), "Kingdom of Mexico")
        # Not while Mexico itself exists, nor beside another former colony there.
        self.assertEqual(named(**mexico, existing_tags={"MEX"}), "Republic of New Spain")
        other = {"C02": {"cities": 3, "capital": 852}}
        self.assertEqual(named(**mexico, former_colonies=other), "Republic of New Spain")
        self.assertEqual(named("castillian", "iberian", 852, former_colonies=other), "Republic of Mexico")
        self.assertEqual(named(**mexico, former_colonies={"C02": {"cities": 0, "capital": 852}}), "Republic of Mexico")
        # A colony is still a colony.
        self.assertEqual(named(**mexico, is_former_colonial_nation=False, is_colonial_nation=True, **still),
                         "Colony of New Spain")

    def test_colonies_of_every_culture_have_the_title(self):
        from eu4_state import CULTURE_GROUP, RELIGION_GROUP
        colony = dict(gov="republic", is_colonial_nation=True, rank=1, set_reforms={"colonial_government"},
                      table_name=("New Land", "New Landish"))
        for culture, group in CULTURE_GROUP.items():
            for religion in ("catholic", "sunni", "orthodox", "confucianism", "hinduism"):
                shown = self.pick("C01", culture=culture, culture_group=group, religion=religion,
                                  religion_group=RELIGION_GROUP[religion], **colony)[1]
                self.assertIn(shown, ("Colony of New Land", "New Landish Colony"), (culture, religion))

    def test_former_colony_rules(self):
        import colony_names
        from eu4_data import EU4_AREAS, EU4_CULTURES, EU4_GROUPS, EU4_TAGS
        from eu4_state import COLONIAL_REGIONS
        text = sim.names()[1]
        for pick in colony_names.picks():
            with self.subTest(pick.key):
                self.assertTrue(text.or_empty(pick.key) and text.or_empty(pick.key + "_ADJ"))
                for kind, known in (("area", EU4_AREAS), ("colonial_region", COLONIAL_REGIONS), ("exists", EU4_TAGS),
                                    ("culture_group", EU4_GROUPS), ("primary_culture", EU4_CULTURES)):
                    self.assertLessEqual(set(re.findall(rf"\b{kind} = (\w+)", pick.condition)), set(known))

    def test_name_blocks_shared_cases(self):
        # The native tests read the same file (shim/tests/test_main.cpp).
        with open(os.path.join(HERE, "tests", "name_blocks.tsv")) as f:
            cases = [ln.rstrip("\n").split("\t") for ln in f if not ln.startswith("#")]
        self.assertGreater(len(cases), 20)
        for kind, *f in cases:
            with self.subTest(f):
                if kind == "title":
                    self.assertEqual(" ".join(NB.compose_title(f[0], f[1] == "grade", f[2])).strip(), f[3])
                elif kind == "repeats":
                    self.assertEqual("yes" if NB.repeats_title(f[0], f[1]) else "no", f[2])
                else:
                    self.assertEqual(NB.fill_template(f[0], dict(zip(("PREFIX", "ADJ", "RANK", "NAME"), f[1:5]))), f[5])

    def test_every_prefix_fits_every_title(self):
        # All prefixes x all EU4 and EU5 titles, whether or not a country
        # has both today: no word twice, identity kept, one grade.
        loc_of = sim.names()[1]
        dyn_loc, text = loc_of.all, loc_of.resolved
        with open(os.path.join(HERE, "customizable_localization", "dynamic_names_core.txt")) as f:
            keys = set(re.findall(r"localisation_key = (rank_\w+_(?:prefix|grade))\b", f.read()))
        prefixes = {(k, text(dyn_loc[k])) for k in keys if dyn_loc.get(k)}
        with open(os.path.join(EU4_GAME, "common", "government_names", "00_government_names.txt"),
                  encoding="latin-1") as f:
            govnames = set(re.findall(r"= \"?([A-Z][A-Z_]+)\"?", f.read()))
        titles = {loc_of(k) for k in govnames if loc_of(k) != k}
        titles |= {text(v) for k, v in dyn_loc.items() if re.fullmatch(
            r"rank_(county|duchy|kingdom|empire)_\w+", k) and not k.endswith(("_prefix", "_grade", "_ADJ"))}
        self.assertGreater(len(prefixes), 40)
        self.assertGreater(len(titles), 100)
        for key, prefix in prefixes:
            for title in titles:
                name = " ".join(NB.compose_title(prefix, key.endswith("_grade"), title)).split()
                with self.subTest(prefix=prefix, title=title):
                    low = [w.lower() for w in name]
                    self.assertFalse([a for a, b in zip(low, low[1:]) if a == b], name)
                    self.assertEqual(low[-1:], title.lower().split()[-1:])
                    if key.endswith("_grade"):
                        self.assertIn(" ".join(name), (title, f"{prefix} {title}"))
                    else:
                        core = prefix.split()[-1]
                        self.assertTrue(core.lower() in low or core[:5].lower() == low[-1][:5], name)

    def test_identity_survives_a_graded_title(self):
        self.assertEqual(self.pick("FRI", rank=1)[1].count("Republic"), 1)
        for rank, name in ((1, "Most Serene Republic of Venice"), (2, "Most Serene Republic of Venice"),
                           (3, "Most Serene Republic of Venice")):
            self.assertEqual(self.pick("VEN", rank=rank)[1], name)
        self.assertEqual(self.pick("TIM", rank=1, religion="sunni")[1], "Timurid Emirate")
        self.assertEqual(self.pick("TIM", rank=2, religion="sunni")[1], "Timurid Sultanate")

    def test_KOL_rank_change_moves_bishopric_title(self):
        # An archbishop stays one as a duchy.
        self.assertEqual(self.pick("KOL", rank=1),
                         ('KOL', 'Prince-Archbishopric of Cologne'))
        self.assertEqual(self.pick("KOL", rank=3),
                         ('KOL', 'King-Archbishopric of Cologne'))

    def test_ALS_prince_bishopric_of_strasbourgum(self):
        # EU4 ALS = Strasbourg; county bishopric via EU5 setup rank.
        # Vernacular name at 1444 (Swabian culture); the ancient Latin
        # form Strasbourgum returns under a Latin culture group.
        self.assertEqual(self.pick("ALS"), ('SFC_bishopric', 'Prince-Bishopric of Strasbourg'))
        self.assertEqual(
            self.pick("ALS", culture="tuscan", culture_group="latin"),
            ('SFC_bishopric', 'Prince-Bishopric of Strasbourgum'))

    def test_ALS_free_city_uses_civic_arms(self):
        ctx = dict(sim.history_ctx("ALS"), gov="republic", reforms={"free_city"})
        self.assertEqual(sim.entry_key(self.flag_entries["flag_ALS"], "ALS", ctx), "SFC")
        self.assertEqual(self.manifest["SFC"], "SFC")
        self.assertEqual(self.manifest["ALS"], "SFC")
        self.assertEqual(self.manifest["ELS"], "ELS")

    def test_DAU_dauphinate_of_viennois(self):
        self.assertEqual(self.pick("DAU"), ('DAU', 'Dauphinate of Viennois'))

    def test_SZO_saluzzo_flag_tie(self):
        self.assertEqual(self.pick("SZO"), ('SAL', 'County of Saluzzo'))

    def test_TUS_medici_arms_only_for_medici_ruler(self):
        # EU5 vanilla: the Medici arms (TUS) need a Medici ruler; other
        # Tuscany rulers fall back to TUS_merchant / TUS_order.
        self.assertEqual(self.pick("TUS", dynasty="de' Medici")[0], "TUS_medici")
        self.assertEqual(self.pick("TUS", dynasty="von Wettin", gov="monarchy")[0],
                         "TUS_merchant")

    def test_TUS_tuscany_flag(self):
        # Its own history gives the ruler no dynasty; Florence's does, and
        # Florence keeps its ruler when it becomes Tuscany.
        cosimo = sim.history_ctx("LAN")["dynasty"]
        self.assertEqual(self.pick("TUS", dynasty=cosimo), ('TUS_medici', 'Republic of Tuscany'))
        self.assertEqual(self.pick("TUS"), ('TUS_order', 'Republic of Tuscany'))

    def test_BOH_hungary_jagiellon_flag(self):
        for context in (
            {"subject_tag": "HUN", "subject_country_type": "personal_union"},
            {"union_senior_tag": "HUN"},
            {"owns": {153}, "existing_tags": set()},
        ):
            with self.subTest(context=context):
                self.assertEqual(self.pick("BOH", dynasty="Jagiellon", **context)[0],
                                 "BOH_hungary_jagiellon")
        for context in (
            {"subject_tag": "HUN", "subject_country_type": "vassal"},
            {"owns": {153}, "existing_tags": {"HUN"}},
            {"union_senior_tag": "POL"},
        ):
            with self.subTest(context=context):
                self.assertEqual(self.pick("BOH", dynasty="Jagiellon", **context)[0], "BOH")
        self.assertEqual(self.pick("BOH", dynasty="von Habsburg", union_senior_tag="HUN")[0], "BOH")

    def test_BOH_luxembourg_flag_is_for_a_subject_of_luxembourg(self):
        # EU5-1444 REPLACE:BOH: the overlord decides, not the dynasty.
        self.assertEqual(self.pick("BOH", dynasty="z Podebrad", subject_of="LUX",
                                   existing_tags={"BOH", "LUX"})[0], "BOH_luxembourg")
        self.assertEqual(self.pick("BOH", dynasty="von Luxemburg")[0], "BOH")
        self.assertEqual(self.pick("BOH", dynasty="z Podebrad", religion="hussite")[0],
                         "BOH_hussite")
        self.assertEqual(self.pick("BOH", dynasty="von Habsburg")[0], "BOH")

    def test_GEL_egmond_and_julich_flag(self):
        for dynasty in ("van Egmond", "van Jülich-Hengebach"):
            with self.subTest(dynasty=dynasty):
                self.assertEqual(self.pick("GEL", dynasty=dynasty)[0], "GEL_julich")
        self.assertEqual(self.pick("GEL", dynasty="de Bourgogne")[0], "GEL")

    def test_THU_wettin_flag_requires_a_reigning_wettin(self):
        self.assertEqual(self.pick("THU", dynasty="von Wettin")[0], "THU_wettin")
        self.assertEqual(self.pick("THU", dynasty="von Wettin", has_regency=True)[0], "THU")
        self.assertEqual(self.pick("THU", dynasty="von Habsburg")[0], "THU")

    def test_KLE_mark_requires_direct_ownership(self):
        # Soest maps to EU4 Lippe as the proxy for Mark.
        self.assertEqual(self.pick("KLE", owns={2975, 82})[0], "KLE_mark")
        self.assertEqual(self.pick("KLE", owns={2975, 69})[0], "KLE")
        self.assertEqual(self.pick("KLE", owns={2975}, subject_owns={82})[0], "KLE")

    def test_LAU_askanier_monarchy_flag(self):
        self.assertEqual(self.pick("LAU", dynasty="Askanier", gov="monarchy",
                                   is_elector=False, existing_tags={"SAX"})[0], "LAU_askanier")
        self.assertEqual(self.pick("LAU", dynasty="Askanier", gov="republic")[0], "LAU_bicolor")
        self.assertEqual(self.pick("LAU", dynasty="von Oldenburg", gov="monarchy")[0], "LAU_oldenburg")
        self.assertEqual(self.pick("LAU", dynasty="von Nassau", gov="monarchy",
                                   existing_tags={"SAX"})[0], "LAU_horse")

    def test_LUX_nassau_dynasty_flag(self):
        self.assertEqual(self.pick("LUX", dynasty="von Nassau")[0], "LUX_nassau")
        self.assertEqual(self.pick("LUX", dynasty="von Luxemburg")[0], "LUX")
        self.assertEqual(self.pick("LUX", dynasty="von Nassau", subject_tag="BRA",
                                   subject_country_type="vassal")[0], "LUX_nassau")
        self.assertEqual(self.pick("LUX", dynasty="von Nassau", gov="republic",
                                   add_reform="revolutionary_republic")[0], "LUX_tricolor")

    def test_LUX_owns_olomouc_brno_moravia_variant(self):
        # LUX_moravia: owns Olomouc(4237)+Brno(265) directly, or MVA as
        # subject, or a subject owning both (EU5-1444 flag_definitions).
        self.assertEqual(self.pick("LUX", owns={4237, 265}),
                         ('LUX_moravia', 'County of Luxembourg'))

    def test_LUX_owns_only_olomouc_base_flag(self):
        self.assertEqual(self.pick("LUX", owns={4237}),
                         ('LUX', 'County of Luxembourg'))

    def test_CYP_kingdom_rank_lusignan_flag(self):
        # CYP_lusignan: kingdom_or_higher (priority 10 over crowned 2).
        self.assertEqual(self.pick("CYP", rank=2), ('CYP_lusignan', 'Kingdom of Cyprus'))

    def test_CYP_duchy_rank_crowned_flag(self):
        self.assertEqual(self.pick("CYP", rank=1), ('CYP_crowned', 'Duchy of Cyprus'))

    def test_CYP_kingdom_owns_sis_lusignan_armenia_flag(self):
        # CYP_lusignan_armenia: kingdom+ AND cilicia ownership (Sis =
        # Adana province 327 in EU4 terms). ARM_kingdom is rank-only.
        self.assertEqual(self.pick("CYP", rank=2, owns={327}),
                         ('CYP_lusignan_armenia', 'Kingdom of Cyprus'))

    # --- Low Countries ownership/government variants ---
    def test_BRB_dynasty_flags(self):
        for dynasty, variant in (("von Luxemburg", "BRB_luxembourg"),
                                 ("de Valois", "BRB_valois"),
                                 ("de Bourgogne", "BRB_valois")):
            with self.subTest(dynasty=dynasty):
                self.assertEqual(self.pick("BRB", dynasty=dynasty, owns={90, 2974, 4383}, rank=1)[0],
                                 variant)
                self.assertEqual(self.pick("BRB", dynasty=dynasty, owns={90, 2974, 4383}, rank=2)[0],
                                 "BRB_lower_lorraine")

    def test_BRB_owns_limburg_flag(self):
        # Loon (2974) represents Limburg in the EU4 companion mod.
        self.assertEqual(self.pick("BRB", dynasty="de Reginar", owns={2974}),
                         ('BRB_limburg', 'Duchy of Brabant'))
        self.assertEqual(self.pick("BRB", dynasty="de Reginar", owns={1742})[0], "BRB")
        self.assertEqual(self.pick("BRB", dynasty="de Reginar", owns={2974}, existing_tags={"LIM"})[0], "BRB")
        self.assertEqual(self.pick("BRB", dynasty="de Reginar", owns=set(), subject_owns={2974},
                                   subject_tag="LIM", existing_tags={"LIM"})[0], "BRB_limburg")

    def test_BRB_owns_flanders_flag(self):
        # BRB_flanders: owns Bruges/Flanders (90).
        self.assertEqual(self.pick("BRB", dynasty="de Reginar", owns={90}),
                         ('BRB_flanders', 'Duchy of Brabant'))

    def test_BRB_quartered_ownership_flags(self):
        for holdings, expected in (
            ({90, 4383}, "BRB_flanders_holland"),
            ({90, 2974}, "BRB_flanders_limburg"),
            ({4383, 2974}, "BRB_holland_limburg"),
            ({90, 2974, 4383}, "BRB_low_countries"),
        ):
            with self.subTest(holdings=holdings):
                self.assertEqual(self.pick("BRB", dynasty="de Reginar", owns=holdings, rank=1)[0], expected)
        self.assertEqual(self.pick("BRB", dynasty="de Reginar", owns={90}, subject_owns={2974},
                                   subject_tag="LIM", existing_tags={"LIM"})[0], "BRB_flanders_limburg")

    def test_BRB_lower_lorraine_keeps_priority(self):
        for other_holding in (91, 4383):
            with self.subTest(other_holding=other_holding):
                self.assertEqual(self.pick("BRB", owns={2974, 90, other_holding}, rank=2),
                                 ('BRB_lower_lorraine', 'Kingdom of Brabant'))

    def test_BUR_valois_brb_lim_flag(self):
        # Valois dynasty (history) + Flanders+Limburg+Brabant owns.
        self.assertEqual(self.pick("BUR", owns={90, 2974, 92}),
                         ('BUR_valois_BRB_LIM', 'Duchy of Burgundy'))

    def test_BUR_valois_flander_flag(self):
        self.assertEqual(self.pick("BUR", owns={90}),
                         ('BUR_valois_flander', 'Duchy of Burgundy'))

    def test_UTR_republic_civic_flag(self):
        self.assertEqual(self.pick("UTR", gov="republic"),
                         ('UTR_civic', 'Republic of Utrecht'))

    def test_NED_republic_seven_stripes_flag(self):
        self.assertEqual(self.pick("NED", gov="republic"),
                         ('NED_seven_stripes_republic', 'United Provinces of the Netherlands'))

    def test_OLD_dev_over_100_delmenhorst_flag(self):
        # >100 dev steps the virtual EU5 rank up without EU4 kingdom.
        self.assertEqual(self.pick("OLD", dev=150),
                         ('OLD_delmenhorst', 'Duchy of Oldenburg'))

    def test_OLD_kingdom_rank_duchy_name_delmenhorst_flag(self):
        # OLD_delmenhorst flag via virtual flag rank (setup offset);
        # name at EU4 kingdom rank: govname KINGDOM, no county demotion.
        self.assertEqual(self.pick("OLD", rank=2),
                         ('OLD_delmenhorst', 'Kingdom of Oldenburg'))

    def test_ANS_kingdom_rank_duchy_name(self):
        # EU4 hre_county maps rank 2 to KINGDOM (not COUNTY), so no
        # demotion at kingdom rank: EU5 kingdom title fires.
        self.assertEqual(self.pick("ANS", rank=2), ('ANS', 'Kingdom of Ansbach'))

    def test_AAC_without_free_city_reform_republic_name(self):
        # Free-city exclusion is dynamic (live reform), not a tag list:
        # without the free_city reform AAC loses the Free City title
        # and demotes to a county republic.
        self.assertEqual(self.pick("AAC", set_reforms=set()),
                         ('AAC', 'Republic of Aachen'))

    def test_TEU_order_name_stays_plain(self):
        # Starting arms: theocracy + duchy-or-higher -> plain TEU.
        self.assertEqual(self.pick("TEU"), ('TEU', 'Teutonic Order'))

    def test_TEU_non_theocracy_marienburg_flag(self):
        # TEU_marienburg: NOT theocracy (priority 20).
        self.assertEqual(self.pick("TEU", gov="monarchy"),
                         ('TEU_marienburg', 'Teutonic Monastic Order'))

    def test_BUR_start_valois_flag(self):
        self.assertEqual(self.pick("BUR"), ('BUR_Valois', 'Duchy of Burgundy'))

    def test_BUR_absolutist_cross_flag(self):
        # BUR_cross_absolute_valois: Valois/Bourgogne dynasty + absolutist
        # reform + monarchy + not subject.
        self.assertEqual(self.pick("BUR", add_reform="absolutist_france_reform"),
                         ('BUR_cross_absolute_valois', 'Duchy of Burgundy'))

    def test_AYD_beylik_of_the_aydinids(self):
        # AYD owns no province at 1444 start (releasable); ctx from its
        # history file (turkish culture, duchy rank) still picks Beylik.
        self.assertEqual(self.pick("AYD"), ('AYD', 'Beylik of the Aydınids'))


if __name__ == "__main__":
    unittest.main()
