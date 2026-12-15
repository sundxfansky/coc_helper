"""Clock and load boundary tests that do not require a guest or game data."""

import unittest

from check_loader_budget import parse

START = "budget:enter:1:40:41:4000:900:0:0\n"


class LoaderBudgetTest(unittest.TestCase):
    def test_cpu_time_is_not_wall_time(self):
        text = (
            START
            + "budget:sample:1500000:50:60:5000:1000:2:50\nbudget:sample:3500000:50:1060:5000:1001:2:120\n"
        )
        data = parse(text, 137, 4010, 4)
        self.assertEqual(data["status"], "deadline")
        delta = data["afterFirstSecond"]
        self.assertEqual(delta["callerCpuCores"], 0)
        self.assertEqual(delta["processCpuCores"], 0.0005)
        self.assertEqual(delta["peakRssGrowthKiB"], 0)
        self.assertEqual(delta["additionalMajorFaults"], 0)

    def test_early_termination_is_not_a_timeout(self):
        for rc in [137, 139, 0, 1]:
            with self.subTest(rc=rc):
                self.assertEqual(parse(START, rc, 200, 5)["status"], "unexpectedExit")

    def test_loader_status_requires_return_and_expected_exit(self):
        for marker, code, label in [
            ("loaded", 0, "returned"),
            ("error", 1, "loaderError"),
        ]:
            text = START + f"budget:{marker}:20:50:60:4100:901:0:2\n"
            self.assertEqual(parse(text, code, 50, 10)["status"], label)
            self.assertEqual(parse(text, 137, 10000, 10)["status"], "unexpectedExit")

    def test_invalid_samples(self):
        for text in [
            "",
            START + START,
            START + "budget:sample:2:30:41:4000:900:0:0",
            START + "budget:bad:2:40:41:4000:900:0:0",
            START + "budget:loaded:2",
        ]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text, 0, 100, 10)
