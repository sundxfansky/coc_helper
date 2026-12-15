"""Public wire and evidence rules only; no native or model result fixtures."""

import json
import sys
import unittest
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import arm_score as arm
import arm_trace as trace
from local_replay import ReplayUnavailable


def order(t):
    return {"ct": 7, "c": {"base": {"t": t}}}


def vector(t, attack=True):
    # Non-game identifiers. Distinct x, y, HP, and target columns to catch swaps.
    actor = t > 0 and attack
    finished = t == 3
    hit = finished and attack
    return {
        "status": 0,
        "finalTick": t,
        "stars": 3 if hit else 0,
        "destruction": 100 if hit else 0,
        "scoreFinalized": finished,
        "pendingCommands": 0,
        "commandCount": int(actor),
        "frame": {
            "tick": t,
            "buildings": [
                {
                    "id": 11,
                    "dataId": 22,
                    "levelIndex": 0,
                    "hp": 0 if hit else 12.25,
                    "maxHp": 12.25,
                }
            ],
        },
        "actorFrame": [t, [[33, 44, t, -1, 55, 66]] if actor else []],
        "actorVisualFrame": [t, [[33, 0, 1, -1, -1, 11, 0]] if actor else []],
        "commandApplied": [True] if actor and t == 1 else [],
        "actorExits": [],
    }


class TraceTest(unittest.TestCase):
    def setUp(self):
        self.doc = {
            "level": {"buildings": [{"id": 11, "data": 22}]},
            "end_tick": 3,
            "cmd": [order(0)],
            "attacker": {},
            "defender": {},
        }
        self.expected = {"stars": 3, "destruction": 100, "finalTick": 3}
        self.raw = [vector(t) for t in [0, 1, 3]]
        self.batch = {
            **self.raw[-1],
            "frames": [r["frame"] for r in self.raw],
            "actorFrames": [r["actorFrame"] for r in self.raw],
            "actorVisualFrames": [r["actorVisualFrame"] for r in self.raw],
        }
        self.control = {
            **vector(3, False),
            "frames": [vector(t, False)["frame"] for t in [0, 3]],
        }
        self.session = Mock()
        self.session.reset.return_value = vector(0)
        self.second = deepcopy(self.raw)
        self.session.live_step.side_effect = deepcopy(self.raw) + self.second
        self.pool = Mock(
            score_only=False,
            live_available=True,
            actor_visuals_available=True,
            visual_samples=1536,
        )
        self.pool.run.side_effect = [self.batch, self.control]
        self.pool.session.return_value = nullcontext(self.session)
        self.pool.memory.return_value = [{"pid": 1}]

    def capture(self, frames=None):
        return trace.capture(self.pool, self.doc, self.expected, frames)

    def test_boundary_order_and_reset(self):
        r = self.capture()
        self.assertFalse(r["independentFramesMatched"])
        self.assertTrue(r["resetMatched"])
        self.assertEqual(r["commands"], [{"tick": 0, "applied": [True]}])
        self.assertEqual(
            r["frames"][1]["actors"][0], [33, 44, 1, -1, 55, 66, 0, 1, -1, -1, 11, 0]
        )
        self.pool.session.assert_called_once_with({**self.doc, "cmd": []})
        self.assertEqual(
            [c.args for c in self.session.live_step.call_args_list],
            [(0, []), (1, [order(0)]), (3, [])] * 2,
        )

    def test_same_score_different_path(self):
        self.second[1]["actorFrame"][1][0][2] += 1
        with self.assertRaisesRegex(ValueError, "actors differs at tick 1"):
            self.capture()

    def test_out_of_band_reference_mismatch(self):
        with self.assertRaisesRegex(ValueError, "independent reference: health"):
            self.capture([{"tick": t, "health": [], "actors": []} for t in (0, 1, 3)])
        self.pool.session.assert_not_called()

    def test_control_damaged_without_scoring(self):
        self.control["frames"][1]["buildings"][0]["hp"] = 0.25
        with self.assertRaisesRegex(ValueError, "Control changed HP"):
            self.capture()

    def test_same_tick_and_siege_clock(self):
        cmds = [order(4), {"ct": trace.SIEGE_RELEASE, "c": {"t": 4}}, order(11249)]
        ticks, groups, _ = trace.plan(
            {**self.doc, "cmd": cmds, "end_tick": 11250}, 11250, 512
        )
        self.assertTrue({0, 4, 5, 11249, 11250}.issubset(ticks))
        self.assertLessEqual(len(ticks), 512)
        self.assertEqual(groups[4], cmds[:2])

    def test_invalid_clock(self):
        for commands in [
            [order(2), order(1)],
            [order(3)],
            [order(True)],
            [order(0)] * 401,
        ]:
            with self.assertRaises(ValueError):
                trace.plan({**self.doc, "cmd": commands}, 3, 512)

    def test_building_identity(self):
        self.batch["frames"][1]["buildings"][0]["levelIndex"] = 1
        with self.assertRaises(ReplayUnavailable):
            self.capture()

    def test_missing_visual_target(self):
        self.batch["actorVisualFrames"][1][1][0][0] = 42
        with self.assertRaises(ReplayUnavailable):
            self.capture()

    def test_live_rejection(self):
        self.second[1]["commandApplied"] = [False]
        with self.assertRaisesRegex(ValueError, "Rejected command"):
            self.capture()

    def test_inconsistent_reset(self):
        self.session.reset.return_value = vector(1)
        with self.assertRaisesRegex(ValueError, "Reset leaked"):
            self.capture()

    def test_block_controls_and_duplicates(self):
        ref = {"identity": arm.IDENTITY, "document": self.doc, "result": self.expected}
        for updates in [
            {"testOnly": True},
            {"nativeCN": False},
            {"result": {**self.expected, "native": False}},
        ]:
            with self.assertRaises(ValueError):
                arm.reference(json.dumps({**ref, **updates}))
        with self.assertRaisesRegex(ValueError, "Duplicate reference"):
            arm.reference('{"result":{},' + json.dumps(ref)[1:])
        self.pool.score_only = True
        with self.assertRaisesRegex(ValueError, "Need visual"):
            self.capture()
        self.pool.run.assert_not_called()
