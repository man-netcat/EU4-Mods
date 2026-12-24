"""Flags of Athens, Epirus and Naxos, and the name of Mount Athos: tools/greece."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import coa_compose
import golden
import greece
import simulator as sim
from eu4_data import EU4_CULTURES, EU4_TAGS

GREEK = dict(culture="greek", religion="orthodox")
MONKS = dict(gov="theocracy", reforms={"monastic_order_reform"})


def pick(tag="ATH", **changes):
    free = dict(is_subject=False, subject_of=None)
    return sim.picks(tag, {**sim.history_ctx(tag), **free, **changes})

def subject(overlord):
    return dict(is_subject=True, subject_of=overlord, subject_type="vassal")


class TestGreece(unittest.TestCase):
    def test_athens(self):
        for want, changes in (
                ("ATH", {}), ("ATH", subject("BYZ")), ("ATH", subject("TUR")),
                ("ATH", dict(gov="theocracy", reforms=set())),
                ("ATH_greek", GREEK), ("ATH_greek", {**GREEK, "religion": "catholic"}),
                ("ATH_greek", {**GREEK, **subject("VEN")}),
                ("ATH_byzantine", {**GREEK, **subject("BYZ")}),
                ("ATH_byzantine", {**GREEK, "dynasty": "Palaiologos"}),
                ("ATH_ottoman", {**GREEK, **subject("TUR")}),
                ("ATH_republic", {**GREEK, "gov": "republic", "reforms": set()}),
                ("ATH_athos", {**GREEK, "gov": "theocracy", "reforms": set()}),
                ("ATH_athos", {**GREEK, **MONKS}),
                ("ATH_catalan", subject("ARA")), ("ATH_catalan", dict(culture="catalan")),
                ("ATH_greek", {**GREEK, **subject("ARA")})):
            with self.subTest(want=want, **changes):
                self.assertEqual(pick(**changes)[0], want)

    def test_epirus(self):
        other = {**GREEK, "dynasty": "Doukas"}
        for want, changes in (
                ("EPI_tocco", {}), ("EPI_tocco", {**GREEK, **subject("BYZ")}), ("EPI_tocco", {**GREEK, **subject("TUR")}),
                ("EPI", other), ("EPI", {**other, **subject("VEN")}),
                ("EPI", {**subject("TUR"), "dynasty": "de Buondelmonti"}),
                ("EPI_komnenos", {**GREEK, "dynasty": "Komnenos"}),
                ("EPI_angelos", {**GREEK, "dynasty": "Angelos"}),
                ("EPI_byzantine", {**other, **subject("BYZ")}),
                ("EPI_byzantine", {**GREEK, "dynasty": "Palaiologos"}),
                ("EPI_ottoman", {**other, **subject("TUR")})):
            with self.subTest(want=want, **changes):
                self.assertEqual(pick("EPI", **changes)[0], want)

    def test_naxos(self):
        for want, changes in (
                ("NAX_crispo", {}), ("NAX_crispo", subject("TUR")), ("NAX_venetian", subject("VEN")),
                ("NAX", {"dynasty": "Sanudo"}), ("NAX", {"dynasty": "Nasi", **subject("VEN")}),
                ("NAX", {"gov": "republic"})):
            with self.subTest(want=want, **changes):
                self.assertEqual(pick("NAX", **changes)[0], want)

    def test_mount_athos(self):
        state = "Monastic State of Mount Athos"
        self.assertEqual(pick(**GREEK, **MONKS, owns={146, greece.MACEDONIA})[1], state)
        for changes in ({**GREEK, **MONKS}, {**MONKS, "owns": {greece.MACEDONIA}},
                        {**GREEK, "owns": {greece.MACEDONIA}}):
            self.assertNotIn("Athos", pick(**changes)[1])

    def test_historical_starts_keep_their_arms(self):
        self.assertEqual(golden.start_picks()["ATH"], ("ATH", "Duchy of Athens"))
        self.assertEqual(golden.start_picks()["EPI"], ("EPI_tocco", "Despotate of Epirus"))
        self.assertEqual(golden.start_picks()["NAX"], ("NAX_venetian", "Duchy of Naxos"))

    def test_arms(self):
        text = greece.arms()
        flags = [flag for own in greece.FLAGS.values() for flag in own]
        self.assertEqual(sorted(re.findall(r"(?m)^(\w+) = \{", text)), sorted(coa for coa, _ in flags))
        for name in set(re.findall(r'texture = "([^"]+)"', text)):
            self.assertTrue(any(coa_compose.texture(folder, name) is not None
                                for folder in ("colored_emblems", "textured_emblems")), name)
        for name in os.listdir(os.path.join(os.path.dirname(greece.ARMS), "colored_emblems")):
            self.assertIn(f'"{name}"', text)
        for coa, condition in flags:
            self.assertIn(coa, sim.flag_manifest())
            self.assertLessEqual(set(re.findall(r"tag = (\w+)", condition)), set(EU4_TAGS))
            self.assertLessEqual(set(re.findall(r"primary_culture = (\w+)", condition)), set(EU4_CULTURES))


if __name__ == "__main__":
    unittest.main()
