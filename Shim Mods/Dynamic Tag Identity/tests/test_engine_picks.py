"""The simulator gives what the game gave: tools/capture_engine_log.sh recorded
the flag and name of every living country on the first day of each bookmark."""
import os, sys, unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import golden
import simulator as sim
import trigger_eval
import verify_all_tags as game


class TestEnginePicks(unittest.TestCase):
    def test_simulator_equals_game(self):
        known = game.waivers()
        for mark, date in golden.BOOKMARKS:
            with self.subTest(bookmark=mark):
                seen = game.recorded(mark)
                self.assertEqual(set(seen), set(sim.history_ctx_at("ENG", date)["existing_tags"]))
                found = {(tag, what): (simulated, shown) for tag, what, simulated, shown in game.differences(seen, mark)}
                excused = {(tag, what) for m, tag, what in known if m == mark}
                self.assertEqual({k: v for k, v in found.items() if k not in excused}, {})
                self.assertEqual(excused - set(found), set(), "no longer differs: remove from engine_waivers.tsv")

    def test_no_condition_is_unknown(self):
        for mark, date in golden.BOOKMARKS:
            trigger_eval.UNKNOWN.clear()
            for tag in sim.history_ctx_at("ENG", date)["existing_tags"]:
                sim.picks(tag, sim.history_ctx_at(tag, date))
            self.assertEqual(set(trigger_eval.UNKNOWN), set(), mark)


if __name__ == "__main__":
    unittest.main()
