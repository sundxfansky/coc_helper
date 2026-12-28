"""Offline tests for the VPS installer. No private files or Docker required."""

from email.message import Message
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import bundle
import pack_vps
import vps_runtime

sys.path.insert(0, str(bundle.ROOT / "tools/village-viewer"))
import serve_intl


class VpsDeployment(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.source = self.root / bundle.NAME
        self.volume = self.root / "volume"
        self.volume.mkdir()

    @unittest.skipUnless(shutil.which("zsh") and shutil.which("shasum"), "Mac launcher dependencies")
    def test_tunnel_is_optional_but_service_checks_are_not(self):
        launcher = self.root / "部署到VPS.command"
        shutil.copy2(bundle.ROOT / launcher.name, launcher)
        (self.root / pack_vps.ARCHIVE).write_bytes(b"test archive")
        ssh = self.root / "ssh"
        ssh.write_text("""#!/bin/sh
case " $* " in
    *" -N -L 127.0.0.1:18795:127.0.0.1:8795 "*) echo tunnel >> calls ;;
    *" -p 2222 "*"user@vps "*"docker compose version"*) echo check >> calls; echo ready ;;
    *) exit 1 ;;
esac
""")
        ssh.chmod(0o700)
        calls = self.root / "calls"
        for flags, expected in [([], ["check", "tunnel"]), (["--no-tunnel"], ["check"])]:
            with self.subTest(flags=flags):
                calls.write_text("")
                subprocess.run(["zsh", "-f", launcher, *flags, "user@vps", "2222"],
                               env={"PATH": str(self.root) + os.pathsep + os.environ["PATH"]},
                               stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=10)
                self.assertEqual(calls.read_text().splitlines(), expected)

    def test_only_local_tunnel_hosts_and_matching_origins(self):
        def accepted(*headers):
            message = Message()
            for key, value in headers:
                message[key] = value
            return serve_intl.forwarded_request(message)

        for address in ("127.0.0.1:8795", "localhost:18795", "[::1]:8795"):
            host = ("Host", address)
            self.assertTrue(accepted(host))
            self.assertTrue(accepted(host, ("Origin", "http://" + address)))
            self.assertFalse(accepted(host, ("Origin", "https://foreign.invalid")))
            self.assertFalse(accepted(host, ("Origin", "null")))
            self.assertFalse(accepted(host, host))
        self.assertFalse(accepted())
        for address in ("example.org", "127.0.0.1.evil", "localhost@evil", "0.0.0.0:8795"):
            self.assertFalse(accepted(("Host", address)))

    def test_invalid_input_never_becomes_active(self):
        with ZipFile(self.source, "w") as archive:
            archive.writestr(str(bundle.DATA / "inputs.json"), "wrong build")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            vps_runtime.install_runtime(self.source, self.volume)
        self.assertEqual(list(self.volume.iterdir()), [])

    def test_import_reuse_and_tampering(self):
        sdk = self.root / "api34.tar"
        with tarfile.open(sdk, "w") as tar:
            library = tarfile.TarInfo("system/lib64/libtest.so")
            library.size = 4
            tar.addfile(library, BytesIO(b"test"))
            link = tarfile.TarInfo("apex/lib64/libtest.so")
            link.type, link.linkname = tarfile.SYMTYPE, "/" + library.name
            tar.addfile(link)
        with ZipFile(self.source, "w") as archive:
            archive.write(sdk, str(bundle.IMAGE))
        with (
            patch.object(bundle, "IMAGE_SHA", bundle.digest(sdk)),
            patch.object(bundle, "validate"),
            patch.object(vps_runtime, "verify_portable"),
            patch("builtins.print"),
        ):
            vps_runtime.install_runtime(self.source, self.volume)
            release = self.volume / "190032019"
            self.assertEqual((release / link.name).resolve(), release / library.name)
            vps_runtime.install_runtime(self.source, self.volume)
            (release / library.name).write_text("changed")
            with self.assertRaisesRegex(ValueError, "Changed SDK file"):
                vps_runtime.install_runtime(self.source, self.volume)
            self.source.write_bytes(b"new ZIP")
            with self.assertRaisesRegex(ValueError, "different ZIP"):
                vps_runtime.install_runtime(self.source, self.volume)
            self.assertEqual((release / library.name).read_text(), "changed")

    def test_reject_wrong_archive_before_extracting(self):
        sdk = self.volume / bundle.IMAGE
        sdk.parent.mkdir(parents=True)
        sdk.write_bytes(b"unknown")
        with self.assertRaisesRegex(ValueError, "Unexpected Android"), patch.object(tarfile, "open") as opened:
            vps_runtime.android_files(self.volume, install=True)
        opened.assert_not_called()

    def test_health_requires_the_docker_viewer(self):
        info = dict(build=190032019, version="19.32.18", engine="libg", live=True, workers=2)
        for changes, success in [({}, False), ({"runtime": "docker", "live": False}, False),
                                 ({"runtime": "docker"}, True),
                                 ({"runtime": "docker", "liveSlots": 2, "workers": 3}, True),
                                 ({"runtime": "docker", "liveSlots": 8, "workers": 9}, True),
                                 ({"runtime": "docker", "liveSlots": 2, "workers": 2}, False),
                                 ({"runtime": "docker", "liveSlots": 0, "workers": 1}, False),
                                 ({"runtime": "docker", "liveSlots": "2", "workers": 3}, False)]:
            data = BytesIO(json.dumps({**info, **changes}).encode())
            with patch.object(vps_runtime, "urlopen", return_value=data):
                if success:
                    vps_runtime.health()
                else:
                    with self.assertRaises(ValueError):
                        vps_runtime.health()

    def test_offline_build_stamps_the_same_app_version_as_the_source(self):
        self.source.write_bytes(b"private zip")
        identity = {"appVersion": "1.0.3", "revision": "a" * 40}
        with (
            patch.object(pack_vps, "ROOT", self.root),
            patch.object(pack_vps, "source_version", return_value=identity),
            patch.object(pack_vps.subprocess, "run") as build,
            patch.object(pack_vps, "save_images", side_effect=RuntimeError("stop before export")),
            self.assertRaisesRegex(RuntimeError, "stop before export"),
        ):
            pack_vps.export(self.root / pack_vps.ARCHIVE)
        env = build.call_args.kwargs["env"]
        self.assertEqual(env["COCHELPER_APP_VERSION"], identity["appVersion"])
        self.assertEqual(env["COCHELPER_REVISION"], identity["revision"])

    def test_private_export_allowlist_and_no_overwrite(self):
        self.source.write_bytes(b"private zip")
        (self.root / "tools/deploy").mkdir(parents=True)
        (self.root / "tools/deploy/start_vps.sh").write_text("echo ready")
        (self.root / "compose.yaml").write_text("name: cochelper")
        (self.root / ".env").write_text("never include")
        output = self.root / pack_vps.ARCHIVE
        with (
            patch.object(pack_vps, "ROOT", self.root),
            patch.object(pack_vps, "save_images", side_effect=lambda p: p.write_bytes(b"images")),
            patch("builtins.print"),
        ):
            pack_vps.export(output, build=False)
            with self.assertRaisesRegex(ValueError, "File exists"):
                pack_vps.export(output, build=False)
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        with tarfile.open(output) as tar:
            self.assertEqual({Path(p.name).name for p in tar if p.isfile()},
                             {bundle.NAME, "images.tar.gz", "compose.yaml", "start.sh", "SHA256SUMS"})
            self.assertTrue(all(member.mode & 0o077 == 0 for member in tar))
            checks = tar.extractfile(pack_vps.FOLDER + "/SHA256SUMS").read().decode()
            self.assertIn(bundle.digest(self.source) + "  " + bundle.NAME, checks)
