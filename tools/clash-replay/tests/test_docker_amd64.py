"""Docker selects the guest architecture, even on Apple Silicon."""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import linux_runtime as runtime


class DockerAMD64(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.archive = self.root / "runtime.tar"
        self.archive.write_bytes(b"test")
        self.enterContext(
            patch.object(runtime.platform, "system", return_value="Darwin")
        )
        self.enterContext(
            patch.object(runtime.platform, "machine", return_value="arm64")
        )
        self.enterContext(patch.object(runtime.shutil, "which", return_value="docker"))
        self.run = self.enterContext(patch.object(runtime.subprocess, "run"))

    def test_explicit_platform(self):
        self.run.side_effect = [Mock(returncode=1), Mock(returncode=0)]
        cmd = runtime.linux_worker_command(archive=self.archive)
        imported = self.run.call_args_list[1].args[0]
        self.assertEqual(
            imported[1:5], ["image", "import", "--platform", "linux/amd64"]
        )
        self.assertIn(imported[-1], cmd)
        for opt, val in [
            ("--platform", "linux/amd64"),
            ("--pull", "never"),
            ("--network", "none"),
            ("--cap-drop", "ALL"),
        ]:
            self.assertEqual(cmd[cmd.index(opt) + 1], val)
        self.assertIn("--read-only", cmd)
        self.assertIn("no-new-privileges", cmd)

    def test_no_implicit_native_on_mac(self):
        with self.assertRaisesRegex(runtime.SimulationError, "resident-runtime"):
            runtime.linux_worker_command()
        self.run.assert_not_called()

    def test_explicit_bundle_mount(self):
        self.run.return_value = Mock(returncode=0)
        for key in ["lib/libg.so", "assets/logic/buildings.csv", "apk-sha256"]:
            path = self.root / key
            path.parent.mkdir(exist_ok=True, parents=True)
            path.touch()
        cmd = runtime.linux_worker_command(archive=self.archive, bundle=self.root)
        self.assertIn(
            "type=bind,src="
            + str(self.root.resolve())
            + ",dst="
            + str(runtime.DEFAULT_BUNDLE)
            + ",readonly",
            cmd,
        )
        self.assertEqual(self.run.call_count, 1)
