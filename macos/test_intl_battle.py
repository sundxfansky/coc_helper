"""International release separation and end-to-end checks; no game or AVD."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import cn_battle as adapter
from audit_cn_trace import audit
from cn_battle import arm, cn_profile
from prepare_intl import prepare


class TestImporter(unittest.TestCase):
    def test_wrong_apk_and_existing_directory(self):
        with TemporaryDirectory() as tmp:
            apk = Path(tmp) / "bad.apk"
            apk.write_bytes(b"not the exact release")
            dest = Path(tmp) / "release"
            with self.assertRaisesRegex(ValueError, "19.32.18"):
                prepare(apk, dest)
            self.assertFalse(dest.exists())
            dest.mkdir()
            with self.assertRaisesRegex(ValueError, "new directory"):
                prepare(apk, dest)


@unittest.skipUnless(
    (adapter.INTL_INPUTS / "inputs.json").is_file()
    and (adapter.INTL_OUT / "intl-model").is_file(),
    "Prepare and build 190032019",
)
class TestInternational(unittest.TestCase):
    def test_profile_is_not_cn(self):
        raw = (adapter.INTL_INPUTS / "profile.json").read_bytes()
        with self.assertRaises(ValueError):
            cn_profile.parse_profile(raw)
        parsed = cn_profile.parse_profile(raw, international=True)
        self.assertEqual(parsed["source"]["content_version"], "19.32.15")
        self.assertEqual(parsed["entries"]["Blacksmith"]["hp"][-1], 1700)
        self.assertEqual(len(adapter.intl_tables()["troops"]), 12)
        parsed["entries"]["Blacksmith"]["hp"][-1] = 1600
        parsed.pop("digest")
        with self.assertRaises(ValueError):
            cn_profile.parse_profile(json.dumps(parsed), international=True)

    def test_foreign_identity_and_document(self):
        doc = adapter.example(international=True)
        self.assertEqual(doc["identity"]["build"], 190032019)
        bad = {**doc, "identity": arm.IDENTITY}
        with self.assertRaises(ValueError):
            adapter.run(bad, international=True)
        with self.assertRaises(ValueError):
            adapter.run({**doc, "format": adapter.FORMAT}, international=True)
        with self.assertRaisesRegex(ValueError, "CoC-AI"):
            arm.reference(
                json.dumps(
                    {
                        "identity": arm.IDENTITY,
                        "document": doc,
                        "result": {"stars": 1, "destruction": 55, "finalTick": 12},
                    }
                )
            )

    def test_inter_region_compatibility_rejected(self):
        if not (adapter.OUT / "cn-model").is_file():
            self.skipTest("CN control absent")
        with self.assertRaises(ValueError):
            adapter.run(adapter.example(international=True))

    def test_trace_and_tamper(self):
        doc = adapter.example(international=True)
        result = adapter.run(doc, international=True)
        self.assertFalse(result["native"])
        self.assertEqual(result["receipts"][0]["hp"], 5700)
        self.assertEqual(result["samples"][-1]["step"], result["finalTick"])
        self.assertGreater(len(audit(doc, result, international=True)), 1)
        result["receipts"][0]["hp"] += 1
        with self.assertRaisesRegex(ValueError, "Troop stats"):
            audit(doc, result, international=True)

    def test_empty_and_invalid_commands(self):
        doc = adapter.example(international=True)
        zero = adapter.run({**doc, "cmd": []}, international=True)
        self.assertFalse(zero["hpChanges"] or zero["stars"] or zero["destruction"])
        doc["cmd"][0]["c"]["d"] = 4000001
        with self.assertRaises(ValueError):
            adapter.run(doc, international=True)
