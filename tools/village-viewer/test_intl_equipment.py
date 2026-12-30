"""Keep a stale or incomplete equipment export out of the native viewer."""
import json
from pathlib import Path
import tempfile
import unittest

from intl_equipment import INDEX, digest, still_path
from serve_intl import verify_viewer_art


class EquipmentImportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.art = Path(folder.name) / "art"
        self.inputs = Path(folder.name) / "inputs"
        self.table = self.inputs / "assets/logic/character_items.csv"
        self.table.parent.mkdir(parents=True)
        self.table.write_text(
            "Name,Deprecated,IconSWF,IconExportName\n"
            "String,Boolean,String,String\n"
            "Axe,FALSE,sc/ui.sc,icon_gear_BK_Axe\n"
            ",,,\nRetired,TRUE,,\n", encoding="utf-8")
        self.release = dict(apk_version_code=2, apk_sha256="a" * 64)
        self.key = "ui/icon_gear_BK_Axe"
        self.icon = self.art / still_path(self.key)
        self.icon.parent.mkdir(parents=True)
        # Pillow is only needed at import time. The viewer verifies the imported bytes.
        self.icon.write_bytes(b"test content")
        (self.art / "report.json").write_text(json.dumps(dict(build=2, apk_sha256="a" * 64)))
        self.manifest = dict(version=1, apk_sha256="a" * 64, table_sha256=digest(self.table),
                             images={self.key: dict(w=1, h=1, sha256=digest(self.icon))})
        (self.art / INDEX).parent.mkdir()
        self.write_index()

    def write_index(self):
        (self.art / INDEX).write_text(json.dumps(self.manifest))

    def verify(self):
        return verify_viewer_art(self.art, self.inputs, self.release)

    def test_only_active_items_require_an_icon(self):
        stats = self.verify()
        self.assertEqual((stats["records"], stats["active"], stats["linked"]), (2, 1, 1))
        self.manifest["images"].clear()
        self.write_index()
        with self.assertRaisesRegex(ValueError, "Missing equipment icons: Axe"):
            self.verify()

    def test_reject_unrelated_build_and_apk(self):
        for key, previous in (("apk_version_code", 1), ("apk_sha256", "b" * 64)):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "Artwork"):
                verify_viewer_art(self.art, self.inputs, {**self.release, key: previous})
        self.manifest["apk_sha256"] = "b" * 64
        self.write_index()
        with self.assertRaisesRegex(ValueError, "Equipment package"):
            self.verify()

    def test_reject_stale_table(self):
        self.table.write_bytes(self.table.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "character_items"):
            self.verify()

    def test_reject_modified_or_redirected_icon(self):
        original = self.icon.read_bytes()
        self.icon.write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.verify()
        other = self.inputs / "other"
        other.write_bytes(original)
        self.icon.unlink()
        self.icon.symlink_to(other)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.verify()

    def test_reject_missing_equipment_pack(self):
        (self.art / INDEX).unlink()
        with self.assertRaises(FileNotFoundError):
            self.verify()
