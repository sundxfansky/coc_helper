import unittest
from unittest.mock import patch

import crafted_defenses
from game_version import INTL_190032019
from pathlib import Path


class CraftedDefenseSeasonTests(unittest.TestCase):
    def test_193218_uses_active_season_not_future_rows(self):
        database = Path(__file__).resolve().parents[2] / ".tools/intl-inputs/190032019/game_database"
        if not (database / "manifest.json").is_file():
            self.skipTest("Requires the prepared international game database")
        with patch.object(crafted_defenses, "VIEWER_RELEASE", INTL_190032019), \
             patch.object(crafted_defenses, "DATABASE", database):
            crafted_defenses._season_choices.cache_clear()
            try:
                choices = crafted_defenses.crafted_catalogue(18)
                self.assertEqual(set(choices), {"Inferno Candle", "Headhunter Tower", "Cake Thrower"})
                self.assertNotIn("Rocket Artillery Tower", choices)
                self.assertNotIn("Minion Hive Launcher", choices)
                self.assertNotIn("Goblin Thrower Tower", choices)
            finally:
                crafted_defenses._season_choices.cache_clear()

    def test_season_selection_rejects_missing_pinned_season(self):
        rows = [
            {"Name": "Season4", "Archetypes": "Inferno Candle"},
            {"Name": "", "Archetypes": "Cake Thrower"},
            {"Name": "Season5", "Archetypes": "Rocket Artillery Tower"},
        ]
        self.assertEqual(crafted_defenses.season_archetypes(rows, "Season4"),
                         ["Inferno Candle", "Cake Thrower"])
        with self.assertRaisesRegex(ValueError, "Season6"):
            crafted_defenses.season_archetypes(rows, "Season6")


if __name__ == "__main__":
    unittest.main()
