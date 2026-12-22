"""The simulator follows the engine (functions named as in the EU4 binary)."""
import os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import golden
import simulator as sim
import verify_all_tags
from eu4_state import START, history_ctx, history_ctx_at, provinces, subjects_of
from trigger_eval import eval_trigger


class TestEngineRules(unittest.TestCase):
    def test_not_is_nor(self):  # CNotTrigger::Evaluate
        ctx = history_ctx("FRA")
        both = {"government": ["monarchy"], "tag": ["ENG"]}
        self.assertFalse(eval_trigger({"NOT": [both]}, "FRA", ctx))
        self.assertTrue(eval_trigger({"NOT": [{"government": ["republic"], "tag": ["ENG"]}]}, "FRA", ctx))

    def test_ruling_dynasty(self):  # hook_GetRulingDynasty
        self.assertEqual(history_ctx("FRA")["dynasty"], "de Valois")
        florence = history_ctx("LAN")
        self.assertEqual((florence["gov"], florence["dynasty"]), ("republic", "de' Medici"))
        bohemia = history_ctx("BOH")
        self.assertTrue(bohemia["has_regency"])
        self.assertIsNone(bohemia["dynasty"])  # a regent without an heir

    def test_union_shares_the_ruler(self):  # InitCountry, HasSomeoneElsesRuler
        naples, aragon = history_ctx("NAP"), history_ctx("ARA")
        self.assertEqual(naples["subject_type"], "personal_union")
        self.assertEqual(naples["dynasty"], aragon["dynasty"])

    def test_history_moves_everything(self):
        self.assertEqual(history_ctx("BRA")["year"], 1444)
        later = golden.DATES["thirty_years_war"]
        self.assertNotIn("BYZ", history_ctx_at("BRA", later)["existing_tags"])
        self.assertTrue(history_ctx_at("HAB", later)["is_at_war"])
        self.assertEqual(provinces(START)[151].owner, "BYZ")
        self.assertEqual(provinces(later)[151].owner, "TUR")

    def test_emperor_follows_the_date(self):
        self.assertEqual(history_ctx("FRA")["emperor"], "HAB")
        self.assertEqual(history_ctx_at("FRA", (1519, 6, 1))["emperor"], "SPA")

    def test_every_subject_counts(self):  # CAnySubjectCountryTrigger::Evaluate
        self.assertGreater(len(subjects_of("BUR", START)), 1)
        for subject in subjects_of("BUR", START):
            self.assertTrue(eval_trigger({"any_subject_country": [{"tag": [subject]}]}, "BUR", history_ctx("BUR")))


class TestGameLog(unittest.TestCase):
    def test_a_log_is_compared(self):
        flag, name = golden.picks_at("BRA", golden.BOOKMARKS[0][0])
        lines = [f"[1] tag BRA -> key BRA (name '{name}')", f"[1] flag tag BRA -> custom {flag} (rank 1)",
                 "[1] tag FRA -> key FRA (name 'Wrong')", "[1] flag tag BOH -> atlas BOH (rank 2)"]
        with tempfile.NamedTemporaryFile("w", encoding="latin-1", suffix=".log") as f:
            f.write("\n".join(lines) + "\n")
            f.flush()
            found = verify_all_tags.differences(verify_all_tags.ingame_picks(f.name), golden.BOOKMARKS[0][0])
        self.assertEqual([(tag, what) for tag, what, *_ in found], [("FRA", "name")])

if __name__ == "__main__":
    unittest.main()
