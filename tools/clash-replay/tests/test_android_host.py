"""Unit checks for the Android diagnostics. No native libraries or ADB required."""

import subprocess
import unittest
from unittest.mock import Mock, patch

import check_android_host as host
from check_score_exports import score_exports


class TestHost(unittest.TestCase):
    def test_export_filter(self):
        table = """
  1: 00000  9 FUNC GLOBAL DEFAULT UND clash_run
  2: 00000  9 FUNC GLOBAL DEFAULT   4 clash_run_visual
  3: 00010  9 FUNC GLOBAL HIDDEN    4 clash_run
  4: 00030 10 FUNC LOCAL  DEFAULT   4 clash_run
  5: 00030 10 FUNC GLOBAL DEFAULT   4 clash_initialize@@v1
  6: 00030 10 OBJECT GLOBAL DEFAULT 4 clash_run
"""
        self.assertEqual(score_exports(table), ["clash_initialize"])
        self.assertEqual(
            score_exports(table + "7: 0001 1 FUNC WEAK DEFAULT 4 clash_run"),
            ["clash_initialize", "clash_run"],
        )

    def test_timeout_is_not_a_success_or_a_crash(self):
        stdout = b"INSTRUMENTATION_STATUS: step=context\nINSTRUMENTATION_STATUS: step=beforeDlopen:libg.so\n"
        cmd = Mock(return_value="NAME\n" + host.PACKAGE)
        with patch.object(
            host.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired("test", 5, output=stdout),
        ):
            result = host.run_check([], cmd, "g", "ndk", 5)
        self.assertTrue(result["timeout"])
        self.assertTrue(result["aliveAtTimeout"])
        self.assertEqual(result["stages"], ["context", "beforeDlopen:libg.so"])
        self.assertNotIn("api", result)
        cmd.assert_called_with("shell", "am", "force-stop", host.PACKAGE)

    def test_missing_host(self):
        with (
            patch.object(
                host.subprocess,
                "run",
                return_value=Mock(stdout=b"INSTRUMENTATION_FAILED\n"),
            ),
            self.assertRaisesRegex(RuntimeError, "did not start"),
        ):
            host.run_check([], Mock(), "g", "java", 2)

    def test_load_exception(self):
        output = b"INSTRUMENTATION_STATUS: step=beforeJavaLoad\nINSTRUMENTATION_RESULT: failure=java.lang.UnsatisfiedLinkError\n"
        with patch.object(host.subprocess, "run", return_value=Mock(stdout=output)):
            data = host.run_check([], Mock(), "g", "java", 2)
        self.assertFalse(data["timeout"])
        self.assertEqual(data["failure"], "java.lang.UnsatisfiedLinkError")
        self.assertNotIn("api", data)

    def test_no_usb_devices(self):
        with (
            patch.object(host.subprocess, "run") as run,
            self.assertRaisesRegex(ValueError, "emulator"),
        ):
            host.arm.offline_device("adb", "usb-123")
        run.assert_not_called()
