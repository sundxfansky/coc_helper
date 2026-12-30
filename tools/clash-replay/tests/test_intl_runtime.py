"""International release selection and replay checks, no local APK or VM required."""

import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import clash_sim
import intl_runtime as runtime
import verify_intl as verify


class InternationalRelease(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.template = json.loads(verify.REFERENCE.read_bytes())

    @unittest.skipUnless(os.name == "posix", "Requires POSIX process groups")
    def test_docker_client_stays_alive_for_graceful_quit_on_launcher_interrupt(self):
        client = self.root / "docker"
        client.symlink_to(sys.executable)
        probe = (
            "import json, os, sys; "
            "print(json.dumps(dict(status=0, version=1, pid=os.getpid())), flush=True); "
            "sys.exit(0 if sys.stdin.readline().strip() == 'QUIT' else 1)"
        )
        worker = clash_sim._Worker([str(client), "-c", probe])
        try:
            self.assertNotEqual(os.getpgrp(), os.getpgid(worker.pid))
        finally:
            worker.close()
        self.assertEqual(worker._process.returncode, 0)

    def test_reject_wrong_targets_and_baseline(self):
        with patch.object(clash_sim, "command") as command:
            for folder, abi, build in [
                (self.root, "arm64-v8a", runtime.BUILD),
                (self.root, "x86_64", 191000001),
                (runtime.BRIDGE, "x86_64", runtime.BUILD),
                (runtime.BRIDGE / "190032019", "x86_64", runtime.BUILD),
                (runtime.NATIVE, "x86_64", 190032019),
            ]:
                with self.assertRaises(ValueError):
                    clash_sim.build_worker(folder, abi=abi, client_build=build)
            command.assert_not_called()
            clash_sim.build_worker(self.root, client_build=runtime.BUILD)
            for call in command.call_args_list:
                self.assertIn("-DCOC_CLIENT_BUILD=190032022", call.args[0])

    def test_identity_mismatch(self):
        with (
            patch.object(
                runtime,
                "verify_inputs",
                return_value=({"apk_version_code": "190032022"}, 130),
            ),
            patch.object(runtime, "build_worker"),
            patch.object(runtime, "docker_command", return_value=(["docker"], "fake")),
            patch.object(runtime.subprocess, "run"),
            patch.object(
                runtime.subprocess,
                "check_output",
                return_value=b'{"kernel":"Linux","machine":"x86_64","bridgeBuild":190032005}',
            ),
            self.assertRaisesRegex(RuntimeError, "Unexpected bridge"),
        ):
            runtime.prepare_worker()

    def test_tampered_manifest_stops_before_build(self):
        (self.root / "inputs.json").write_text("{}")
        with (
            patch.object(runtime, "INPUT", self.root),
            patch.object(runtime, "build_worker") as build,
        ):
            with self.assertRaisesRegex(ValueError, "manifest"):
                runtime.prepare_worker()
            build.assert_not_called()

    def test_packaged_worker_uses_verified_direct_linker(self):
        guest = {"kernel": "Linux", "machine": "x86_64", "bridgeBuild": runtime.BUILD}
        with (
            patch.object(runtime, "verify_inputs", return_value=({"apk_version_code": "190032022"}, 130)),
            patch.object(runtime.platform, "system", return_value="Linux"),
            patch.object(runtime.platform, "machine", return_value="x86_64"),
            patch.object(runtime, "verify_portable") as portable,
            patch.object(Path, "samefile", return_value=True) as same,
            patch.object(runtime, "docker_command") as docker,
            patch.object(runtime, "compile_worker") as compile_worker,
            patch.object(runtime, "digest", return_value="test"),
            patch.object(runtime.subprocess, "check_output", return_value=json.dumps(guest)) as probe,
        ):
            command, info = runtime.prepare_worker(in_container=True)
            portable.assert_called_once_with(runtime.ROOT / runtime.PORTABLE)
            self.assertEqual(same.call_count, 3)
            compile_worker.assert_not_called()
            docker.assert_not_called()
            prefix = ["env", "-i", "LD_LIBRARY_PATH=/bridge:/intl", str(runtime.DEFAULT_LINKER)]
            probe.assert_called_once_with([*prefix, "/bridge/bridge-build"], timeout=45)
            self.assertEqual(command, [*prefix, "/bridge/replay-worker", "/intl/libg.so", "/assets"])
            self.assertEqual(info["guest"], guest)
            same.return_value = False
            with self.assertRaisesRegex(RuntimeError, "Unexpected runtime mount"):
                runtime.prepare_worker(in_container=True)
            probe.assert_called_once()

    def test_packaged_adapter_is_pinned_and_preferred_only_in_container(self):
        guest = {"kernel": "Linux", "machine": "x86_64", "bridgeBuild": runtime.BUILD}
        folder = self.root / "native-bridge"
        folder.mkdir()
        adapter = folder / "libclash_sim.so"
        with (
            patch.object(runtime, "ROOT", self.root),
            patch.object(runtime, "verify_inputs", return_value=({"apk_version_code": str(runtime.BUILD)}, 130)),
            patch.object(runtime.platform, "system", return_value="Linux"),
            patch.object(runtime.platform, "machine", return_value="x86_64"),
            patch.object(runtime, "verify_portable"),
            patch.object(Path, "samefile", return_value=True),
            patch.object(runtime, "digest", return_value="changed") as digest,
            patch.object(runtime.subprocess, "check_output", return_value=json.dumps(guest)) as probe,
        ):
            with self.assertRaisesRegex(ValueError, "packaged adapter"):
                runtime.prepare_worker(in_container=True)
            adapter.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "packaged adapter"):
                runtime.prepare_worker(in_container=True)
            probe.assert_not_called()
            digest.return_value = runtime.CONTAINER_BRIDGE_SHA256
            command, info = runtime.prepare_worker(in_container=True)
            self.assertIn(f"LD_LIBRARY_PATH={folder}:/bridge:/intl", command)
            self.assertEqual(info["bridgeSha256"], runtime.CONTAINER_BRIDGE_SHA256)

    def test_packaged_worker_rejects_wrong_abi_without_fallback(self):
        with (
            patch.object(runtime, "verify_inputs", return_value=({}, 130)),
            patch.object(runtime.platform, "machine", return_value="aarch64"),
            patch.object(runtime, "compile_worker") as build,
            patch.object(runtime, "docker_command") as docker,
            self.assertRaisesRegex(RuntimeError, "Linux x86_64"),
        ):
            runtime.prepare_worker(in_container=True)
        build.assert_not_called()
        docker.assert_not_called()

    def test_hero_hall(self):
        path = next((runtime.ROOT / "examples/villages").glob("th19-*.json"))
        doc = verify.layout_case(self.template, path)
        halls = [b for b in doc["level"]["buildings"] if b["data"] == 1000071]
        self.assertEqual([b["numHeroes"] for b in halls], [0])
        self.assertEqual(len(doc["cmd"]), 8)
        self.assertEqual(len(self.template["cmd"]), 1)

    def test_recording_build(self):
        path = self.root / "recording.json"
        recording = {
            "format": "clash-playground-replay",
            "version": 1,
            "build": "19.32.4",
            "document": self.template,
        }
        path.write_text(json.dumps(recording))
        with self.assertRaisesRegex(ValueError, "19.32.21"):
            verify.load_case(path)
        recording["build"] = "19.32.21"
        path.write_text(json.dumps(recording))
        self.assertEqual(verify.load_case(path), (self.template, None))

    def test_cold_start_and_expected_mismatch(self):
        score = {"stars": 3, "destruction": 100, "finalTick": 1316}
        result = dict(
            score,
            status=0,
            commandCount=1,
            pendingCommands=0,
            scoreFinalized=True,
            contextFinished=True,
        )
        pool = MagicMock()
        run = pool.return_value.__enter__.return_value.run
        with patch.object(verify, "ReplayPool", pool):
            run.return_value = result
            with self.assertRaisesRegex(ValueError, "Expected"):
                verify.repeats([], self.template, dict(score, finalTick=1))
            run.side_effect = [result, result, dict(result, stars=2)]
            with self.assertRaisesRegex(ValueError, "Cold-start"):
                verify.repeats([], self.template)
            self.assertEqual(pool.call_count, 6)
