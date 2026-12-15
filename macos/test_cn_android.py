"""No device required. Test that a successful cold start is never a verified battle."""

import unittest
from unittest.mock import patch

import cn_android as cn


class TestCnClient(unittest.TestCase):
    def setUp(self):
        def reply(*args, **kwargs):
            if args[:3] == ("emu", "avd", "path"):
                return str(cn.GUEST) + "\nOK"
            if args[:3] == ("emu", "avd", "name"):
                return cn.NAME + "\nOK"
            if "airplane-mode" in args:
                return "enabled"
            if args[1:] == ("dumpsys", "connectivity"):
                return self.network
            if args[1:3] == ("dumpsys", "package"):
                return self.package
            if "getprop" in args:
                return "35"
            if "resolve-activity" in args:
                return cn.MAIN
            if "start" in args:
                return "Status: ok\nLaunchState: COLD\nTotalTime: 800"
            if "activities" in args:
                return "topResumedActivity=" + cn.MAIN
            raise AssertionError(args)

        self.network = "Active default network: none"
        self.package = "versionCode=191000001 minSdk=24\nversionName=19.100.1\nprimaryCpuAbi=arm64-v8a\n."
        adb = patch.object(cn, "adb", side_effect=reply)
        exists = patch.object(cn.Path, "is_dir", return_value=True)
        self.call = adb.start()
        exists.start()
        self.addCleanup(adb.stop)
        self.addCleanup(exists.stop)

    def refused(self):
        with self.assertRaises(RuntimeError):
            cn.client(True)
        self.assertFalse(any("start" in c.args for c in self.call.call_args_list))

    def test_wrong_guest(self):
        self.call.side_effect = None
        self.call.return_value = "/different/emulator.avd\nOK"
        self.refused()

    def test_online(self):
        self.network = "Active default network: 100"
        self.refused()

    def test_wrong_version(self):
        self.package = self.package.replace("19.100.1", "19.100.11")
        self.refused()

    def test_wrong_abi(self):
        self.package = self.package.replace("arm64-v8a", "x86_64")
        self.refused()

    def test_status_is_read_only(self):
        self.assertTrue(cn.client(False)["foreground"])
        self.assertFalse(any("start" in c.args for c in self.call.call_args_list))

    def test_launch_is_not_a_battle(self):
        status = cn.client(True)
        self.assertEqual(status["launch"], "COLD")
        self.assertFalse(status["battle_verified"])
