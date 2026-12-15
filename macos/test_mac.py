import json
import threading
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from server import offline_host as mac


class TestMac(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class Quiet(mac.Host):
            def log_message(self, *args):
                pass

        cls.http = mac.PreviewServer(("127.0.0.1", 0), Quiet)
        cls.root = f"http://127.0.0.1:{cls.http.server_port}"
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join()

    def call(self, path, data=None, **headers):
        raw = None if data is None else json.dumps(data).encode()
        req = Request(
            self.root + path, raw, {"Content-Type": "application/json", **headers}
        )
        with urlopen(req, timeout=10) as result:
            return json.load(result)

    def test_all_layouts(self):
        self.assertEqual(self.call("/health")["layouts"], 15)
        self.assertEqual(len(self.call("/api/layouts")), 15)
        self.assertEqual(set(self.call("/api/village-catalogue")["modes"]), {"home"})
        for key, meta in mac.LAYOUTS.metadata():
            a = self.call("/api/scene", dict(layout=key))
            b = self.call("/api/scene", dict(document=mac.project(key)))
            for s in (a, b):
                self.assertEqual(s["generation"]["target_town_hall_level"], meta["th"])
            self.assertEqual(
                [(i["name"], i["x"], i["y"], i["level"]) for i in a["objects"]],
                [(i["name"], i["x"], i["y"], i["level"]) for i in b["objects"]],
            )

    def test_invalid(self):
        for change in (
            {"key": "unknown"},
            {"x": 44},
            {"x": True},
            {"level": 0},
            {"x": 26, "y": 20},
        ):
            p = mac.project(mac.SAMPLES[0])
            p["boards"][0]["items"][1].update(change)
            with self.assertRaises(HTTPError) as err:
                self.call("/api/scene", dict(document=p))
            self.assertEqual(err.exception.code, 400)
        with self.assertRaises(HTTPError) as err:
            self.call("/api/scene", {}, Origin="https://example.org")
        self.assertEqual(err.exception.code, 403)

    @unittest.skipUnless(mac.lab, "build mac-check first")
    def test_comparison(self):
        cat = self.call("/catalog")
        for key in mac.SAMPLES:
            for i, plan in enumerate(cat["plans"]):
                for a, b in [("west", "east"), ("north", "south")]:
                    out = self.call(
                        "/compare",
                        dict(
                            project=mac.project(key),
                            army=i,
                            A=plan[a],
                            B=plan[b],
                            reps=3,
                        ),
                    )
                    for side in "AB":
                        result = out[side]
                        self.assertTrue(result["stable"])
                        self.assertEqual(len(result["hashes"]), 3)
                        self.assertEqual(
                            result["trace"][-1][1:3], [result["pct"], result["stars"]]
                        )

    @unittest.skipUnless(mac.lab, "build mac-check first")
    def test_edit(self):
        doc = self.call("/sample")
        p = self.call("/catalog")["plans"][0]
        payload = dict(project=doc, army=0, A=p["west"], B=p["east"], reps=2)
        before = self.call("/compare", payload)
        items = doc["boards"][0]["items"]
        a = items[1]
        b = next(i for i in items if i["key"] == "Wizard Tower")
        a["x"], b["x"] = b["x"], a["x"]
        a["y"], b["y"] = b["y"], a["y"]
        after = self.call("/compare", payload)
        self.assertNotEqual(before["layout_sha256"], after["layout_sha256"])
        self.assertNotEqual(before["A"]["trace"], after["A"]["trace"])
        items[0]["level"] = 17
        with self.assertRaises(HTTPError) as err:
            self.call("/compare", payload)
        self.assertEqual(err.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
