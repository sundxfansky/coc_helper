"""Exercise the two data profiles independently; no SDK, game files or device required."""

import json
import sys
import unittest
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare_cn_runtime as cn
from run_standalone import write_engine_assets


def fake_index(count):
    for number in range(count):
        key = uuid.UUID(bytes=number.to_bytes(4, "little") + bytes(12))
        yield {
            "group": "logic-effect-data",
            "name": str(number) if number else "XP Gain",
            "key_uuid": str(key),
        }


class RuntimeTests(unittest.TestCase):
    def test_closure_ignores_system_and_unrelated(self):
        graph = {
            "libg.so": ["libone.so", "libc.so"],
            "libone.so": ["libtwo.so"],
            "libtwo.so": ["libone.so"],
            "libunused.so": [],
        }
        self.assertEqual(cn.closure(graph), ["libg.so", "libone.so", "libtwo.so"])

    def test_original_profile_stays_pinned(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_engine_assets(root / "assets", root, {"files": []}, fake_index(4027))
            with self.assertRaisesRegex(RuntimeError, "incomplete"):
                write_engine_assets(
                    root / "invalid", root, {"files": []}, fake_index(4689)
                )

    def test_cn_rejects_same_count_wrong_data(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            meta = {
                "files": [],
                "apk_version_code": "191000001",
                "apk_sha256": cn.APK_SHA256,
                "content_root_sha1": cn.arm.IDENTITY["content"],
            }
            with self.assertRaisesRegex(RuntimeError, "191000001"):
                write_engine_assets(
                    root / "assets", root, meta, fake_index(4689), cn_191000001=True
                )

    def test_wrong_archive_not_published(self):
        with TemporaryDirectory() as tmp:
            apk = Path(tmp) / "dummy.apk"
            apk.write_bytes(b"wrong file")
            target = Path(tmp) / "inputs"
            with self.assertRaisesRegex(ValueError, "Wrong APK"):
                cn.prepare(apk, target, None)
            self.assertFalse(target.exists())

    def test_existing_directory_untouched(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "inputs.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "already exists"):
                cn.prepare(None, root, None)
            self.assertEqual(json.loads((root / "inputs.json").read_text()), {})
