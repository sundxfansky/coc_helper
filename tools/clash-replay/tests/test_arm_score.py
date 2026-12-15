"""Contract checks only: no game, SDK, Android device or real results needed."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import arm_score as arm


class TestScore(unittest.TestCase):
    def setUp(self):
        self.doc = {"level": {}, "defender": {}, "attacker": {}, "cmd": [{}]}
        self.expected = {"stars": 2, "destruction": 66, "finalTick": 123}
        self.result = dict(**self.expected, scoreFinalized=True)
        self.empty = dict(self.result, stars=0, destruction=0)

    def test_repeat_after_control(self):
        pool = Mock()
        pool.run.side_effect = [self.result, self.result, self.empty, self.result]
        report = arm.verify_runs(pool, self.doc, self.expected)
        self.assertEqual(report["repeatRuns"], 3)
        self.assertEqual(
            [r.args[0]["cmd"] for r in pool.run.call_args_list], [[{}], [{}], [], [{}]]
        )

    def test_score_only_rejects_observations(self):
        pool = object.__new__(arm.ReplayPool)
        pool.score_only = True
        with (
            self.assertRaisesRegex(arm.SimulationError, "live session"),
            pool.session(self.doc),
        ):
            self.fail("opened a live session")
        for flags in (
            {"ticks": [0]},
            {"actor_ticks": [1]},
            {"view": 1},
            {"projectiles": True},
            {"spells": True},
            {"defenses": True},
        ):
            with self.assertRaisesRegex(ValueError, "observations"):
                pool.run(self.doc, **flags)

    def test_invalid_result(self):
        for changes in (
            {"stars": 1},
            {"stars": True},
            {"stars": 4},
            {"destruction": 67},
            {"finalTick": 124},
            {"scoreFinalized": False},
            {"scoreFinalized": 1},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                pool = Mock()
                pool.run.return_value = dict(self.result, **changes)
                arm.verify_runs(pool, self.doc, self.expected)

    def test_bad_control_or_leaked_state(self):
        for control, again in [(self.result, self.result), (self.empty, self.empty)]:
            with self.assertRaises(ValueError):
                pool = Mock()
                pool.run.side_effect = [self.result, self.result, control, again]
                arm.verify_runs(pool, self.doc, self.expected)

    def test_wrong_reference(self):
        ref = {"identity": arm.IDENTITY, "document": self.doc, "result": self.expected}
        self.assertEqual(arm.reference(json.dumps(ref)), (self.doc, self.expected))
        international = json.loads(
            (arm.ROOT / "examples/reference-19.32.4/attack.json").read_bytes()
        )
        for fields in (
            {"identity": dict(arm.IDENTITY, build=190032005)},
            {"identity": dict(arm.IDENTITY, build=191000001.0)},
            {"document": international},
            {"document": dict(self.doc, events=[])},
            {"document": dict(self.doc, cmd=[])},
            {"result": dict(self.expected, finalTick=0)},
        ):
            with self.assertRaises(ValueError):
                arm.reference(json.dumps(dict(ref, **fields)))

    def test_no_device_on_missing_inputs(self):
        output = io.StringIO()
        with (
            TemporaryDirectory() as tmp,
            patch.object(
                sys,
                "argv",
                [
                    "test",
                    "--serial",
                    "emulator-5582",
                    "--bundle",
                    tmp,
                    "--reference",
                    tmp + "/missing.json",
                ],
            ),
            patch.object(arm, "android_pool") as start,
            redirect_stdout(output),
        ):
            self.assertEqual(arm.main(), 2)
            start.assert_not_called()
        result = json.loads(output.getvalue())
        for key in ("preflight", "executed", "referenceMatched"):
            self.assertFalse(result[key])


class TestManifest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "test"
        self.bridge = self.root / arm.PROVIDER
        self.game = self.root / arm.GAME
        self.asset = self.root / "assets/test"
        self.asset.parent.mkdir(parents=True)
        self.bridge.parent.mkdir(parents=True)
        self.asset.write_bytes(b"data")
        self.header = b"\x7fELF\x02\x01" + bytes(10) + b"\x03\x00\xb7\x00"
        self.bridge.write_bytes(self.header + b"provider-header-only")
        self.game.write_bytes(self.header + b"game-header-only")
        self.files = {
            arm.PROVIDER: arm.sha(self.bridge),
            arm.GAME: arm.sha(self.game),
            "assets/test": arm.sha(self.asset),
        }
        game_hash = patch.object(arm, "GAME_HASH", self.files[arm.GAME])
        game_hash.start()
        self.addCleanup(game_hash.stop)
        out = patch.object(arm, "OUT", Path(tmp.name))
        out.start()
        self.addCleanup(out.stop)

    def pin(self, **changes):
        manifest = self.root / "manifest.json"
        obj = {"identity": arm.IDENTITY, "files": self.files}
        obj.update(changes)
        manifest.write_text(json.dumps(obj))
        return arm.sha(manifest)

    def test_external_game(self):
        pin = self.pin()
        game = self.game.rename(self.root.parent / "raw.so")
        self.assertEqual(arm.inspect_bundle(self.root, pin, game), self.files)

    def test_wrong_pin_build_or_files(self):
        self.pin()
        with self.assertRaisesRegex(ValueError, "trusted"):
            arm.inspect_bundle(self.root, "0" * 64)
        with self.assertRaisesRegex(ValueError, "Missing bridge"):
            arm.inspect_bundle(self.root, self.pin(files=[]))
        for changes in ({"build": 1}, {"abi": "x86_64"}, {"content": ""}):
            with self.assertRaisesRegex(ValueError, "Wrong build"):
                arm.inspect_bundle(
                    self.root, self.pin(identity={**arm.IDENTITY, **changes})
                )

    def test_tamper(self):
        pin = self.pin()
        self.asset.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "mismatched"):
            arm.inspect_bundle(self.root, pin)

    def test_x86(self):
        self.bridge.write_bytes(self.header[:-2] + b"\x3e\x00")
        self.files[arm.PROVIDER] = arm.sha(self.bridge)
        with self.assertRaisesRegex(ValueError, "AArch64"):
            arm.inspect_bundle(self.root, self.pin())

    def test_no_directory_escape(self):
        self.files["assets/../secret"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Unexpected bundle path"):
            arm.inspect_bundle(self.root, self.pin())
        del self.files["assets/../secret"]
        target = self.asset.rename(self.root.parent / "foreign")
        self.asset.symlink_to(target)
        with self.assertRaisesRegex(ValueError, "outside bundle"):
            arm.inspect_bundle(self.root, self.pin())

    def test_control_is_not_native(self):
        control = arm.OUT / "control" / arm.PROVIDER
        control.parent.mkdir(parents=True)
        control.write_bytes(self.bridge.read_bytes())
        with self.assertRaisesRegex(ValueError, "CoC-AI"):
            arm.inspect_bundle(self.root, self.pin())
