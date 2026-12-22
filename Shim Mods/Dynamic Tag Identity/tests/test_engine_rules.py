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

    def test_rank_has_limits(self):  # CCountry::CalcGovernmentRank, CEmpire::SetEmperor
        at = lambda tag, mark: history_ctx_at(tag, golden.DATES[mark])["rank"]
        self.assertEqual(at("KAZ", "a_new_world"), 1)  # a vassal is a duchy
        self.assertEqual((at("HAB", "seven_years_war"), at("HAB", "revolutionary_france")), (1, 3))

    def test_later_start_makes_colonial_nations(self):
        date = golden.DATES["spanish_succession"]
        self.assertTrue(any(name.startswith("SPA:") for name in subjects_of("SPA", date)))
        self.assertFalse(provinces(date)[482].owner == "SPA" and 482 in history_ctx_at("SPA", date)["owns"])

    def test_government_change_drops_reforms(self):  # CGovernmentInstance::ChangeGovernment
        self.assertNotIn("ambrosian_republic", history_ctx_at("MLO", golden.DATES["a_new_world"])["reforms"])
        england = history_ctx_at("ENG", (1659, 6, 1))
        self.assertEqual((england["gov"], england["reforms"]), ("republic", {"noble_elite_reform"}))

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
        lines = []
        for tag, name in (("BRA", None), ("FRA", "Wrong"), ("TEU", "")):  # Teutonic Order: the engine's own name
            ctx = history_ctx(tag)
            lines.append(f"[1] flag tag {tag} -> custom {sim.flag_file(tag, ctx)} (rank 1)")
            if name != "":
                lines.append(f"[1] tag {tag} -> key {tag} (name '{name or sim.name_of(tag, ctx).full}')")
        with tempfile.NamedTemporaryFile("w", encoding="latin-1", suffix=".log") as f:
            f.write("\n".join(lines) + "\n")
            f.flush()
            found = verify_all_tags.differences(verify_all_tags.ingame_picks(f.name), golden.BOOKMARKS[0][0])
        self.assertEqual([(tag, what) for tag, what, *_ in found], [("FRA", "name")])

if __name__ == "__main__":
    unittest.main()
