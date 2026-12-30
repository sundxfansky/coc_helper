"""The installed animation atlas may predate sourceSpan metadata."""

import json
import tempfile
import unittest
from pathlib import Path

from battle_geometry import prepare_troops, source_span


ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / ".tools/intl-inputs/190032022/assets"
ATLAS = ROOT / "extracts/derived/village-viewer/apk-190032022/battle-clips/index.json"


class TroopGeometryTests(unittest.TestCase):
    def test_unscaled_resampled_and_ambiguous_cells(self):
        self.assertEqual(source_span({"w": 70, "h": 41, "ground": [38, 29]}), 70)
        sheet = {"w": 57, "h": 112, "ground": [40 * 112 / 158, 146 * 112 / 158]}
        self.assertEqual(source_span(sheet), 158)
        ambiguous = {"w": 39, "h": 112, "ground": [18, 106], "source": "chr_electro_dragon/pose"}
        self.assertEqual(source_span(ambiguous), 560)
        self.assertEqual(source_span(dict(ambiguous, sourceSpan=361)), 361)

    def test_level_without_animation_reuses_only_its_own_previous_set(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "assets"
            (root / "logic").mkdir(parents=True)
            (root / "csv").mkdir()
            (root / "logic/characters.csv").write_text(
                "Name,GlobalID,Scale,Animation\nString,int,int,String\nA,4000001,120,Small\n,,,\n"
                ",,,Big\nB,4000002,,\n", encoding="utf8")
            (root / "csv/animations.csv").write_text(
                "Small\n,Name,SWF,ExportName,Scale\n,idle,a.sc,a,80\n,attack,a.sc,b,80\n"
                "Big\n,Name,SWF,ExportName,Scale\n,idle,a.sc,a,100\n", encoding="utf8")
            actors = {"4000001/1": {"idle": ["a"], "attack": ["b"]}, "4000001/3": {"idle": ["a"]}}
            pack = {"actors": actors, "sheets": {"a": {"w": 60, "h": 55, "ground": [30, 40]},
                                                  "b": {"w": 112, "h": 60, "ground": [15, 20], "sourceSpan": 224}}}
            spans = prepare_troops(pack, root)
            self.assertEqual(spans, {4000001: {1: 57.6, 2: 57.6, 3: 72.0}})
            self.assertEqual(actors["4000001/2"], actors["4000001/1"])
            self.assertNotIn("4000002/1", actors)
            self.assertEqual(pack["settings"]["4000001/2"]["scales"]["attack"], .96)

    @unittest.skipUnless(ATLAS.is_file() and (ASSETS / "csv/animations.csv").is_file(), "19.32.21 local atlas")
    def test_local_level_scales_and_neutral_sizes(self):
        pack = json.loads(ATLAS.read_bytes())
        spans = prepare_troops(pack, ASSETS)
        actors, settings = pack["actors"], pack["settings"]
        self.assertEqual(actors["4000147/1"], actors["4000147/9"])
        self.assertEqual(settings["4000059/1"]["scales"]["walk"], .8)
        self.assertEqual(settings["4000009/13"]["scales"]["walk"], 1.3)
        self.assertEqual(spans[4_000_147][1], spans[4_000_147][9])
        for smaller, larger in ((0, 3), (3, 5), (5, 59)):
            self.assertLess(spans[4_000_000 + smaller][1], spans[4_000_000 + larger][1])
