"""Independent assertions for the 191000001 adapter. No APK or device required."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import cn_battle as cn
from cn_battle import arm
from verify_cn_model import invalid


class NativeSeparation(unittest.TestCase):
    def test_cannot_promote_a_model_to_a_reference(self):
        record = {
            "identity": arm.IDENTITY,
            "document": {
                "format": cn.FORMAT,
                "attacker": {},
                "defender": {},
                "level": {},
                "cmd": [{}],
            },
            "result": {"stars": 3, "destruction": 100, "finalTick": 350},
        }
        with self.assertRaisesRegex(ValueError, "CoC-AI"):
            arm.reference(json.dumps(record))


@unittest.skipUnless(
    (cn.OUT / "cn-model").is_file()
    and cn.PROFILE.is_file()
    and (cn.INPUTS / cn.CHARACTERS).is_file(),
    "Build the local CN model first",
)
class TestAdapter(unittest.TestCase):
    def test_source_identity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "inputs.json").write_bytes((cn.INPUTS / "inputs.json").read_bytes())
            path = root / cn.CHARACTERS
            path.parent.mkdir(parents=True)
            path.write_bytes((cn.INPUTS / cn.CHARACTERS).read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "Wrong 191000001"):
                cn.tables(root)

    def test_army_stats_and_sample_clock(self):
        doc = cn.example()
        for i, tick in enumerate([0, 1, 2, 7]):
            doc["cmd"][i]["c"]["base"]["t"] = tick
        doc["sampleSteps"] = [0, 1, 2, 3]
        result = cn.run(doc)
        self.assertEqual([r["step"] for r in result["receipts"][:4]], [0, 1, 1, 2])
        self.assertEqual(
            [len(r["actors"]) for r in result["samples"][:4]], [0, 1, 3, 4]
        )
        self.assertEqual(result["samples"][-1]["step"], result["finalTick"])
        self.assertEqual(result["samples"][1]["actors"][0][6], 570000)
        self.assertEqual(result["receipts"][0]["dps"], 410)
        self.assertFalse(result["nativeCN"])
        doc["attacker"]["unit_upgrades"][0]["cnt"] = 0
        low = cn.run(doc)
        self.assertEqual(low["samples"][1]["actors"][0][6], 190000)
        self.assertNotEqual(low["hpChanges"], result["hpChanges"])

    def test_early_finish(self):
        doc = cn.example()
        doc["level"]["buildings"] = doc["level"]["buildings"][:1]
        doc["level"]["traps"] = []
        doc["cmd"][-1]["c"]["base"]["t"] = 9900
        result = cn.run(doc)
        self.assertEqual(result["initialHp"], [[500000000, 1080000]])
        self.assertEqual(result["hpChanges"][-1], [result["finalTick"], 500000000, 0])
        self.assertEqual(result["trace"][-1][1:4], [3, 100, True])
        self.assertEqual(result["pendingCommands"], 1)
        self.assertEqual(len(result["receipts"]), 11)

    def test_health_by_id(self):
        doc = cn.example()
        doc["level"]["buildings"].reverse()
        doc["cmd"] = []
        doc["sampleSteps"] = []
        result = cn.run(doc)
        objects = cn.tables()["objects"]
        self.assertEqual(
            dict(result["initialHp"]),
            {
                o["id"]: objects[o["data"]]["hp"][o["lvl"]] * 100
                for o in doc["level"]["buildings"]
            },
        )
        for key in ("hpChanges", "stars", "destruction", "samples", "receipts"):
            self.assertFalse(result[key])

    def test_invalid_documents(self):
        for name, doc in invalid():
            with self.subTest(name=name), self.assertRaises(ValueError):
                cn.run(doc)
        self.assertEqual(arm.IDENTITY["build"], 191000001)

    def test_overlap_and_out_of_range(self):
        doc = cn.example()
        first, second = doc["level"]["buildings"][:2]
        for x in [first["x"], 255]:
            second.update(x=x, y=first["y"])
            with self.assertRaises(ValueError):
                cn.run(doc)

    def test_unknown_fields_and_duplicate_keys_are_not_dropped(self):
        raw = arm.encode_document(cn.example())
        for extra in [b'"cmd":[],', b'"end_tick":1,', b'"result":{},']:
            with self.assertRaises(ValueError):
                cn.run(b"{" + extra + raw[1:])

    def test_score_audit(self):
        from audit_cn_trace import audit

        doc = cn.example()
        result = cn.run(doc)
        rows = audit(doc, result)
        self.assertEqual(rows[-1][3], result["destruction"])
        result["trace"][-1][2] += 1
        result["destruction"] += 1
        with self.assertRaisesRegex(ValueError, "not explained"):
            audit(doc, result)
