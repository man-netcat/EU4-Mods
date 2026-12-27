"""Guelders, Berg and Jülich under the houses of Egmond and La Marck, from EU5-1444."""
import os, sys, unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import golden
import simulator as sim

MARCK = {"dynasty": "von der Mark"}
ALONE = {"existing_tags": {"JUL"}}  # without its vassal Berg


class TestLaMarck(unittest.TestCase):
    def test_flags(self):
        for tag, want, changes in (
                ("GEL", "GEL_la_marck", MARCK), ("GEL", "GEL_julich", {}), ("GEL", "GEL", {"dynasty": "de Bourgogne"}),
                ("GEL", "GEL", {**MARCK, "gov": "republic", "reforms": set()}),
                ("BRG", "GEL_la_marck", MARCK), ("BRG", "BRG", {}),
                ("BRG", "BRG_grand_duchy", {**MARCK, "gov": "republic", "reforms": set()}),
                ("JUL", "JUL_berg", {}), ("JUL", "JUL", ALONE),
                ("JUL", "GEL_la_marck", MARCK), ("JUL", "GEL_julich", {"dynasty": "van Egmond"}),
                ("JUL", "JUL", {**ALONE, "dynasty": "van Jülich-Hengebach"}), ("JUL", "JUL_late", {"year": 1650, "rank": 2}),
                ("JUL", "GEL_la_marck", {**MARCK, "year": 1650, "rank": 2}),
                ("JUL", "JUL_berg", {"owns": {4768, 84}, "existing_tags": {"JUL"}}),
                ("KLE", "KLE", MARCK)):
            with self.subTest(tag=tag, want=want, **changes):
                self.assertEqual(sim.picks(tag, {**sim.history_ctx(tag), **changes})[0], want)

    def test_1444_is_unchanged(self):
        self.assertEqual(golden.start_picks()["GEL"][0], "GEL_julich")
        self.assertEqual(golden.start_picks()["BRG"][0], "BRG")
        self.assertEqual(golden.start_picks()["JUL"][0], "JUL_berg")  # Berg is its vassal

    def test_the_file_ships(self):
        self.assertIn("GEL_la_marck", sim.flag_manifest())


if __name__ == "__main__":
    unittest.main()
