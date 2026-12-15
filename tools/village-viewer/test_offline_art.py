"""Local artwork must not require native replay or a live game client."""

import base64
import json
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import serve
from cn_viewer import cn_server

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class OfflineArt(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.refs = self.root / "reference-sprites"
        self.clips = self.root / "battle-clips"
        self.enterContext(
            patch.multiple(serve, REFERENCE_SPRITES=self.refs, BATTLE_CLIPS=self.clips)
        )

    def image(self, path):
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(PNG)

    def test_routes_and_priority(self):
        self.image(self.root / "images/home/buildings/test/normal/level-2.png")
        self.image(self.refs / "landscapes/home.png")
        self.image(self.refs / "landscapes/home-detail.png")
        self.image(self.refs / "group/item.png")
        self.image(self.root / "rendered/group/item.png")
        filename = "a" * 20 + ".png"
        self.image(self.clips / filename)
        (self.clips / "index.json").write_text('{"version":1,"actors":{"demo":{}}}')
        sprites = serve.Sprites(self.root, self.root / "rendered")
        fields = {"ExportName": "item"}
        sprite = sprites.for_placement("Test", 2, fields, {"SWF": "sc/group.sc"})
        self.assertEqual(sprite["kind"], "export")
        self.assertEqual(sprites.art_response(sprite["url"]), (PNG, "image/png"))
        self.assertEqual(sprites.for_placement("Test", 2, {}, {})["kind"], "archive")
        self.assertIsNone(sprites.for_placement("Unknown", 2, {}, {}))
        scenes = json.loads(sprites.art_response("/api/landscapes")[0])["scenes"]
        self.assertIn("home", scenes)
        with patch.object(serve, "shot_sources", side_effect=AssertionError):
            clips = json.loads(
                sprites.art_response("/api/battle-clips", data_only=True)[0]
            )
            self.assertIn("demo", clips["actors"])
        self.assertEqual(
            sprites.art_response("/battle-clips/" + filename), (PNG, "image/png")
        )
        self.assertIsNone(sprites.art_response("/battle-clips/../" + filename))
        self.assertIsNone(sprites.art_response("/sprites/unknown"))

    def test_layered_towers_have_a_complete_fallback_and_a_separate_body(self):
        root = self.root / "rendered"
        for group in ("layered", "tower-bodies", "buildings", "other"):
            self.image(root / group / "tower.png")
        sprites = serve.Sprites(None, root)
        fields = {"ExportName": "tower"}
        tower = sprites.for_placement("Wizard Tower", 1, fields, {"SWF": "sc/buildings.sc"})
        self.assertEqual(tower["url"], sprites.rendered["layered", "tower"])
        self.assertEqual(tower["bodyUrl"], sprites.rendered["tower-bodies", "tower"])
        self.assertTrue(tower["fixedCrop"])
        other = sprites.for_placement("Other", 1, fields, {"SWF": "sc/other.sc"})
        self.assertEqual(other["url"], sprites.rendered["other", "tower"])
        self.assertNotIn("bodyUrl", other)

    def test_data_servers(self):
        databases = [
            (False, serve.ROOT / ".tools/CoC-CN-19.100.1/game_database"),
            (True, serve.ROOT / ".tools/intl-inputs/190032019/game_database"),
        ]
        self.image(self.refs / "buildings/town_hall_lvl17_t5.png")
        for intl, db in databases:
            with self.subTest(db=db):
                if not (db / "manifest.json").is_file():
                    self.skipTest("No local data for this edition")
                with cn_server(
                    db,
                    0,
                    serve.ViewerServer,
                    serve.visual_scene,
                    serve.Sprites(None, None),
                    international=intl,
                ) as server:
                    thread = threading.Thread(
                        target=server.serve_forever,
                        kwargs={"poll_interval": 0.02},
                        daemon=True,
                    )
                    thread.start()
                    base = f"http://127.0.0.1:{server.server_port}"
                    try:
                        req = Request(
                            base + "/api/scene",
                            b'{"layout":"th17-76f4e8ad7e7993e8"}',
                            {"Content-Type": "application/json"},
                        )
                        with urlopen(req, timeout=5) as response:
                            scene = json.load(response)
                        hall = next(
                            o for o in scene["objects"] if o["name"] == "Town Hall"
                        )
                        url = hall["sprite"]["url"]
                        self.assertFalse(scene["native"])
                        with urlopen(
                            base + "/api/village-catalogue", timeout=5
                        ) as response:
                            self.assertEqual(
                                json.load(response)["modes"]["home"]["Town Hall"][
                                    "images"
                                ][16],
                                url,
                            )
                        with urlopen(base + url, timeout=5) as response:
                            self.assertEqual(response.read(), PNG)
                        for path, headers, code in [
                            (url, {"Origin": "https://example.org"}, 403),
                            ("/sprites/unknown", {}, 404),
                        ]:
                            with self.assertRaises(HTTPError) as error:
                                urlopen(
                                    Request(base + path, headers=headers), timeout=5
                                )
                            self.assertEqual(error.exception.code, code)
                            error.exception.close()
                    finally:
                        server.shutdown()
                        thread.join()
