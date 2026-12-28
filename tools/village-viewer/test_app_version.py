"""Release identity on a real mainline, a merge, an archive and in the viewer."""

import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app_version import BASE, source_version, viewer_versions
from localization import index_page


@unittest.skipUnless(shutil.which("git"), "Git is required for release tests")
class VersionHistoryTest(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output([
            "git", "-c", "user.name=Version Test", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args,
        ], cwd=self.root, text=True, stderr=subprocess.PIPE).strip()

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "--initial-branch=master")
        self.git("commit", "--allow-empty", "-m", "history before versioning")
        self.base = self.root / BASE
        self.base.write_text("1.0.0\n")
        self.git("add", BASE)
        self.git("commit", "-m", "start versioning")

    def version(self):
        info = source_version(self.root, release=True)
        self.assertEqual(info["revision"], self.git("rev-parse", "HEAD"))
        return info["appVersion"]

    def test_mainline_only_and_repeatable_builds(self):
        self.assertEqual(self.version(), "1.0.0")
        self.assertEqual(self.version(), "1.0.0")
        self.git("checkout", "-b", "feature")
        for n in range(2):
            self.git("commit", "--allow-empty", "-m", f"change {n}")
        self.git("checkout", "master")
        self.git("merge", "--no-ff", "feature", "-m", "merge feature")
        self.assertEqual(self.version(), "1.0.1")
        self.git("commit", "--allow-empty", "-m", "another update")
        self.assertEqual(self.version(), "1.0.2")
        self.base.write_text("2.1.5\n")
        self.git("commit", "-am", "owner selects new series")
        self.assertEqual(self.version(), "2.1.5")
        self.git("commit", "--allow-empty", "-m", "fix")
        self.assertEqual(self.version(), "2.1.6")

    def test_dirty_and_incomplete_checkouts_cannot_publish(self):
        archive = self.root / "archive"
        archive.mkdir()
        (archive / BASE).write_text("1.0.0\n")
        self.assertEqual(source_version(archive), {"appVersion": "local", "revision": "local"})
        self.assertEqual(source_version(self.root)["appVersion"], "1.0.0-dev")
        with self.assertRaisesRegex(ValueError, "committed"):
            self.version()
        shallow = self.root / "shallow"
        self.git("clone", "--depth=1", self.root.as_uri(), str(shallow))
        self.assertEqual(source_version(shallow)["appVersion"], "local")
        with self.assertRaisesRegex(ValueError, "full Git history"):
            source_version(shallow, release=True)


class ViewerVersionTest(unittest.TestCase):
    def test_image_and_resources_have_separate_identities(self):
        with patch.dict(os.environ, COCHELPER_APP_VERSION="1.2.34", COCHELPER_REVISION="a" * 40):
            info = viewer_versions("19.32.18", container=True)
        self.assertEqual(info, {"appVersion": "1.2.34", "resourceVersion": "19.32.18", "revision": "a" * 40})
        for page in ("index.html", "army-editor.html", "village-editor.html"):
            body = index_page("zh-CN", page, versions=info).decode()
            self.assertIn('<dt>程序版本</dt><dd id="app-version">1.2.34</dd>', body)
            self.assertIn('<dt>资源版本</dt><dd id="resource-version">19.32.18</dd>', body)
        self.assertIn(b'class="settings-versions" hidden', index_page("en", preview=True))
