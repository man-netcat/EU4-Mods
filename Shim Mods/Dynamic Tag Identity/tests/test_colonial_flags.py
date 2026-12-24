"""Flags of colonial nations: tools/colonial_flags.py and its arms."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import coa_compose
import coa_defs
import colonial_flags
import colony_names
from tag_bindings import TAG_INDEX
import golden
import simulator as sim
from eu4_data import EU4_AREAS, EU4_TAGS, country_color
from eu4_state import COLONIAL_REGIONS, colonies, history_ctx_at


GENERIC = (colonial_flags.REGION, colonial_flags.FREE)

def flag(overlord, capital, year, **more):
    """The flag of a colony with that capital: a province, an area or a colonial region."""
    land = COLONIAL_REGIONS.get(f"colonial_{capital}") or EU4_AREAS.get(f"{capital}_area") or {capital}
    ctx = {"date": (year, 1, 1), "year": year, "rank": 1, "reforms": set(), "is_colonial_nation": True,
           "is_subject": True, "subject_of": overlord, "capital": min(land), "existing_tags": {overlord}, **more}
    return sim.flag_file("C00", ctx)


class TestColonialFlags(unittest.TestCase):
    def test_picks(self):
        for overlord, capital, year, want in (
                ("SPA", "mexico", 1600, "SPA_mexico"), ("CAS", "mexico", 1520, "SPA_mexico"),
                ("SPA", "peru", 1790, "SPA_lima"), ("SPA", "colombia", 1600, "SPA_bogota"),
                ("SPA", "central_chile", 1600, "SPA_santiago"), ("SPA", 773, 1600, "SPA_buenos_aires"),
                ("SPA", 484, 1600, "SPA_havana"), ("SPA", "california", 1700, "SPA_burgundy"),
                ("SPA", "california", 1785, "SPA_1785"),
                ("POR", "brazil", 1600, "POR_christ"), ("POR", "brazil", 1645, "POR_brazil"),
                ("GBR", 968, 1780, "GBR_red_ensign"), ("ENG", 968, 1600, "ENG_george"),
                ("ENG", 968, 1650, "ENG_red_ensign"), ("ENG", 968, 1701, "ENG_new_england"),
                ("ENG", 950, 1620, "ENG_virginia"), ("SCO", 984, 1625, "SCO_nova_scotia"),
                ("SCO", 2819, 1700, "SCO_darien"), ("SCO", 968, 1700, "SCO_saltire"),
                ("FRA", 984, 1550, "FRA_merchant"), ("FRA", 984, 1700, "FRA_lilies"),
                ("FRA", 498, 1765, "FRA_lilies"), ("FRA", 498, 1766, "FRA_martinique"),
                ("NED", 965, 1630, "NED_new_netherland"), ("NED", 755, 1640, "NED_brazil"),
                ("NED", 498, 1630, "NED_gwc_orange"), ("HOL", 498, 1650, "NED_gwc_red"),
                ("DAN", 498, 1700, "DAN_dannebrog"), ("SWE", 956, 1640, "SWE_cross"),
                ("KUR", 501, 1650, "KUR_crab"), ("BRA", 498, 1690, "BRA_africa")):
            with self.subTest(overlord=overlord, capital=capital, year=year):
                self.assertEqual(flag(overlord, capital, year), "colony_" + want)

    def test_grand_union_is_for_colonies_about_to_leave(self):
        self.assertEqual(flag("GBR", 968, 1775, liberty_desire=50), "colony_GBR_grand_union")
        self.assertEqual(flag("GBR", 968, 1720, liberty_desire=50), "colony_GBR_grand_union")
        self.assertEqual(flag("GBR", 968, 1775, liberty_desire=49), "colony_GBR_red_ensign")
        self.assertEqual(flag("ENG", 968, 1650, liberty_desire=50), "colony_ENG_pine_tree")
        self.assertEqual(flag("GBR", 984, 1775, liberty_desire=50), "colony_GBR_red_ensign")

    def test_tricolour_follows_the_revolution(self):
        self.assertEqual(flag("FRA", 984, 1795, overlord_reforms={"revolutionary_republic_reform"}),
                         "colony_FRA_tricolore")
        self.assertEqual(flag("FRA", 984, 1795, overlord_reforms=set()), "colony_FRA_lilies")

    def test_other_overlords_get_the_badge_of_the_region(self):
        for overlord, capital, color, want in (
                ("BRI", "canada", (30, 50, 200), "canada_blue__BRI"),
                ("BRI", "the_carribean", (200, 30, 30), "caribbean_red__BRI"),
                ("BRI", "australia", (210, 200, 40), "australia_yellow__BRI"),
                ("BRI", 118, (40, 150, 40), "other_green__BRI")):  # Rome: in no colonial region
            with self.subTest(overlord=overlord, capital=capital):
                self.assertEqual(flag(overlord, capital, 1500, map_color=color), "colony_region_" + want)

    def test_corner_is_the_flag_that_the_overlord_shows(self):
        for year, corner in (1500, "TUR_crescents"), (1600, "TUR_crescents_roundel"):
            self.assertEqual(flag("TUR", "canada", year, map_color=(200, 30, 30)), "colony_region_canada_red__" + corner)

    def test_field_is_a_shade_of_the_overlords_colour(self):
        for overlord in ("VEN", "EGY", "NOR", "TUR"):
            field = sim.field_for_color(*country_color(overlord))
            self.assertTrue(flag(overlord, "peru", 1600).startswith(f"colony_region_peru_{field}__"), overlord)

    def test_former_colony(self):
        free = dict(is_colonial_nation=False, is_subject=False, subject_of=None, map_color=(200, 30, 30))
        self.assertEqual(flag("VEN", "la_plata", 1600, **free), "colony_free_la_plata_red")
        free["is_former_colonial_nation"] = True
        iberian, british, french = (dict(culture=c, culture_group=g) for c, g in (
            ("castillian", "iberian"), ("english", "british"), ("cosmopolitan_french", "french")))
        for capital, people, governments in (
                (968, british, {"republic": "USA", "monarchy": "USA_kingdom", "theocracy": "colony_ENG_pine_tree"}),
                (852, iberian, {"republic": "MEX", "monarchy": "MEX_empire"}),
                (852, french, {"republic": "MEX", "monarchy": "MEX_empire"}),
                ("brazil", iberian, {"republic": "BRZ_republic", "monarchy": "BRZ"}),
                (488, french, {"republic": "HAT", "monarchy": "HAT_kingdom"}),
                (488, iberian, {"republic": "colony_new_santo_domingo"}),
                (484, iberian, {"republic": "CUB"}), ("central_chile", iberian, {"monarchy": "CHL"}),
                (968, french, {"republic": "colony_free_eastern_america_red"})):
            for government, want in governments.items():
                with self.subTest(capital=capital, government=government, **people):
                    self.assertEqual(flag("SPA", capital, 1700, **free, **people, gov=government), want)
        # While the real country exists the colony keeps its old name, and the badge.
        self.assertEqual(flag("SPA", 852, 1700, **{**free, **iberian, "existing_tags": {"MEX"}}, gov="republic"),
                         "colony_free_mexico_red")

    def test_former_colonies_have_the_flag_of_their_name(self):
        """The same conditions choose both, so they cannot differ."""
        names = [p.condition for p in colony_names.picks()]
        flags = [c for coa, c in colonial_flags.former_colonies() if not c.startswith("government")]
        self.assertEqual(names, flags)

    def test_countries_that_colonies_become(self):
        """They have the flags for a government too, and none keeps EU4's square flag."""
        for tag, flags in colonial_flags.GOVERNMENTS.items():
            for coa, government in flags:
                ctx = {"date": (1700, 1, 1), "year": 1700, "rank": 2, "gov": government, "reforms": set()}
                self.assertEqual(sim.flag_file(tag, ctx), coa)
        for tag in {colony_names.COUNTRY.get(key, key) for key, *_ in colony_names.RULES} - {None}:
            self.assertNotEqual(TAG_INDEX[tag]["source"], "template-EU4ctx", tag)

    def test_generic_flags(self):
        """All regions of EU4 have a badge, and the names match the shim's."""
        named = {f"colonial_{region}" for region, *_ in colonial_flags.REGIONS.values() if region}
        self.assertEqual(named, {r for r in COLONIAL_REGIONS if "placeholder" not in r})
        with open(os.path.join(HERE, "shim", "colony_flags.h")) as f:
            header = f.read()
        for text in (colonial_flags.REGION, colonial_flags.FREE, *colonial_flags.FIELDS):
            self.assertIn(f'"{text}"', header)

    def test_every_bookmark(self):
        """Every colony of a historical start has a flag that ships."""
        shipped, seen = sim.flag_manifest(), set()
        for mark, date in golden.DATES.items():
            for name in colonies(date):
                key = sim.flag_file(name, history_ctx_at(name, date))
                with self.subTest(mark=mark, colony=name):
                    self.assertIn(key, shipped)
                    self.assertTrue(key.startswith("colony_") and "colony_region" not in key, key)
                seen.add(key)
        self.assertGreater(len(seen), 10)

    def test_rules_name_real_places_and_arms(self):
        self.assertEqual(sim.UNKNOWN, [])
        shipped = sim.flag_manifest()
        for file in colonial_flags.files():
            self.assertIn(file, shipped)
            self.assertEqual(coa_defs.def_origin(file), "own")
        for coa, condition in colonial_flags.texts():
            for file in {coa, *(f"{coa}_{field}" for field in colonial_flags.FIELDS)}:
                if file == coa or coa not in TAG_INDEX:  # USA_red would be a flag of another list
                    self.assertEqual(file in shipped, coa.startswith(GENERIC) == (file != coa), file)
            for area in re.findall(r"area = (\w+)", condition):
                self.assertIn(area, EU4_AREAS)
            for region in re.findall(r"colonial_region = (\w+)", condition):
                self.assertIn(region, COLONIAL_REGIONS)
            for tag in re.findall(r"\btag = (\w+)", condition):
                self.assertIn(tag, {*EU4_TAGS, "ROOT"})

    def test_every_drawn_arms_is_used_and_has_its_images(self):
        text = colonial_flags.arms()
        drawn = re.findall(r"(?m)^(\w+) = \{", text)
        self.assertEqual(len(drawn), len(set(drawn)))
        shown = {flag for flag, _ in colonial_flags.texts()}
        for name in drawn:
            if name.startswith(colonial_flags.FORMABLE):
                self.assertEqual(sim.flag_manifest()[name[len(colonial_flags.FORMABLE):]], name)
            else:
                self.assertTrue(name in shown or name.rpartition("_")[0] in shown
                                or any(name == flag for flags in colonial_flags.GOVERNMENTS.values() for flag, _ in flags), name)
        for name in set(re.findall(r'texture = "([^"]+)"', text)):
            self.assertTrue(any(coa_compose.texture(folder, name) is not None
                                for folder in ("colored_emblems", "textured_emblems", "patterns")), name)
        for folder in ("colored_emblems", "textured_emblems"):
            for name in os.listdir(os.path.join(os.path.dirname(colonial_flags.ARMS), folder)):
                self.assertIn(f'"{name}"', text)


if __name__ == "__main__":
    unittest.main()
