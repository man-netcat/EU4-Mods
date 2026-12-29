"""Flags of Anjou and Provence: tools/anjou."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import anjou
import coa_compose
import golden
import simulator as sim
from eu4_data import EU4_TAGS

LATER = dict(ruler={"name": ['"Jean"']})
NAPLES, JERUSALEM = {178, anjou.NAPLES}, {178, anjou.JERUSALEM}


def pick(tag="ANJ", **changes):
    return sim.picks(tag, {**sim.history_ctx(tag), **changes})[0]

def subject(overlord):
    return dict(is_subject=True, subject_of=overlord, subject_type="vassal")


class TestAnjou(unittest.TestCase):
    def test_flags(self):
        for want, changes in (
                ("ANJ_rene", {}), ("ANJ_rene", dict(owns=NAPLES)), ("ANJ_valois", LATER),
                ("ANJ_rene", dict(ruler={"name": ['"Rene I"']})),
                ("ANJ_naples", {**LATER, "owns": NAPLES}), ("ANJ_jerusalem", {**LATER, "owns": JERUSALEM}),
                ("ANJ_naples", {**LATER, "owns": NAPLES | JERUSALEM}),
                ("ANJ", {**LATER, "dynasty": "d'Anjou", "owns": NAPLES}),
                ("ANJ_plantagenet", subject("ENG")), ("ANJ_plantagenet", {**LATER, "dynasty": "York"}),
                ("ANJ_aragon", subject("ARA")), ("ANJ_aragon", {**LATER, "dynasty": "de Trastámara"}),
                ("ANJ_bourbon", {**LATER, "dynasty": "de Bourbon"}),
                ("ANJ", dict(ruler=None, gov="republic", dynasty=None, reforms=set()))):
            with self.subTest(want=want, **{k: v for k, v in changes.items() if k != "ruler"}):
                self.assertEqual(pick(**changes), want)

    def test_provence(self):
        land = sim.history_ctx("PRO")["owns"]
        for want, changes in (
                ("ANJ_rene", {}), ("ANJ_rene", dict(owns=land | {anjou.LORRAINE})),
                ("PRO", LATER), ("PRO", {**LATER, "owns": land | {anjou.LORRAINE}}),
                ("ANJ_naples", {**LATER, "owns": land | {anjou.NAPLES}}),
                ("PRO_england", subject("ENG")), ("PRO_republic", {**subject("ENG"), "gov": "republic", "dynasty": None}),
                ("PRO_lorraine", {**LATER, "dynasty": "de Vaudémont"}), ("PRO_lorraine", {**LATER, "dynasty": "de Lorraine"}),
                ("PRO_county", {**LATER, "dynasty": "de Trastámara"})):
            with self.subTest(want=want, **{k: v for k, v in changes.items() if k != "ruler"}):
                self.assertEqual(pick("PRO", **changes), want)

    def test_provence_loses_lorraine(self):
        self.assertEqual(golden.picks_at("PRO", "fall_of_byzantium")[0], "PRO_rene")

    def test_start(self):
        self.assertEqual(golden.start_picks()["PRO"], ("ANJ_rene", "Duchy of Provence"))
        self.assertEqual(golden.start_picks()["ANJ"], ("ANJ_rene", "Appanage of Anjou"))

    def test_arms(self):
        text = anjou.arms()
        flags = [flag for own in anjou.FLAGS.values() for flag in own]
        names = re.findall(r"(?m)^(\w+) = \{", text)
        self.assertEqual(sorted(n for n in names if not n.startswith("sub_")), sorted({coa for coa, _ in flags}))
        for sub in names:
            if sub.startswith("sub_"):
                self.assertIn(f'parent = "{sub}"', text)
        for name in set(re.findall(r'texture = "([^"]+)"', text)):
            self.assertIsNotNone(coa_compose.texture("colored_emblems", name), name)
        for coa, condition in flags:
            self.assertIn(coa, sim.flag_manifest())
            self.assertLessEqual(set(re.findall(r"tag = (\w+)", condition)), set(EU4_TAGS))


if __name__ == "__main__":
    unittest.main()
