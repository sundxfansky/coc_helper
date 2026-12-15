"""Small synthetic samples for the read-only CN reference search."""

import hashlib
import io
import json
import unittest
from zipfile import ZipFile

import check_cn_reference as search


def sample(raw, sha=None):
    with ZipFile(io.BytesIO(), "w") as archive:
        archive.writestr("assets/a.json", raw)
        archive.writestr(
            "assets/fingerprint.json",
            json.dumps(
                {
                    "files": [
                        {"file": "a.json", "sha": sha or hashlib.sha1(raw).hexdigest()}
                    ]
                }
            ),
        )
        return search.scan_json(archive)


class ReferenceSearchTests(unittest.TestCase):
    def test_split_fields_are_not_a_score(self):
        data = [{"Stars": 2}, {"destruction_percent": 80}, {"final-tick": 16}]
        self.assertEqual(search.signals(data), {"stars", "destruction", "tick"})
        self.assertEqual(
            search.signals({"PauseGame": True, "WaitUntilDestroyed": True, "score": 3}),
            set(),
        )

    def test_detects_embedded_candidate_but_not_as_evidence(self):
        data = {
            "identity": {},
            "document": {"attacker": {}, "defender": {}, "level": {}, "cmd": [{}]},
            "result": {"stars": 2, "destruction": 80, "finalTick": 16},
        }
        counts, _ = sample(json.dumps([json.dumps(data)]).encode())
        for k in ("envelope", "battleKeysTogether", "scoreKeysTogether"):
            self.assertEqual(counts[k], 1)
        self.assertEqual(counts["acceptedByReferenceParser"], 0)

    def test_not_silently_repairing_invalid_layout(self):
        counts, layouts = sample(b'{"buildings":[{}],"cmd":[]}extra')
        self.assertEqual(counts["unparsed"], 1)
        self.assertEqual(counts["unparsedWithCommandOrTickLiteral"], 1)
        self.assertFalse(layouts)
        self.assertEqual(counts["commands"], 0)

    def test_checks_fingerprint(self):
        with self.assertRaisesRegex(ValueError, "fingerprint mismatch"):
            sample(b"{}", "bad")
        counts, layouts = sample(b'{"buildings":[{}]}')
        self.assertEqual(counts["fingerprintMatches"], 1)
        self.assertEqual(layouts, {"a.json"})

    def test_continuation_rows_keep_order(self):
        a, b, c = {"Name": "a"}, {"Name": ""}, {"Name": "c"}
        self.assertEqual(search.grouped([a, b, c]), {"a": [a, b], "c": [c]})
        for invalid in ([b], [a, a]):
            with self.assertRaises(ValueError):
                search.grouped(invalid)
