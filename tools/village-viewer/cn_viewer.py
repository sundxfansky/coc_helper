"""Data-only mode for the original viewer. No ADB, APK preparation or native replay."""

from contextlib import contextmanager
from urllib.parse import urlsplit

import offline_host as offline
import village_editor
from cn_profile import compile_profile, parse_profile, serialize


@contextmanager
def cn_server(
    database, port, server_class, visual_scene, sprites, *, international=False
):
    profile = parse_profile(
        serialize(compile_profile(database, international=international)),
        international=international,
    )
    catalogue, _ = village_editor.catalogue(sprites, database=database)
    home = catalogue["modes"]["home"]
    supported = {name: home[name] for name in offline.STYLES}
    for name, entry in profile["entries"].items():
        spec = supported[name]
        if len(spec["hp"]) != len(entry["hp"]) or (
            entry["kind"] != "trap" and spec["hp"] != entry["hp"]
        ):
            raise ValueError(f"编辑器与数值表不一致: {name}")

    model = None
    if (
        international
        and profile["source"]["apk_version_code"] == "190032019"
        and (offline.HERE / "builds/intl/model-190032019/intl-model").is_file()
    ):
        from macos import cn_battle as adapter

        model = adapter.intl_tables(database.parent)
        if model["profileSha256"] != profile["digest"]:
            raise ValueError("编辑器与战斗适配器版本不一致")

    class CNHost(offline.Host):
        editor = "village_editor.home_village"

        if model:
            model_troops = {
                key: {
                    "name": value["troop"],
                    "levels": len(value["levels"]),
                    "space": value["space"],
                }
                for key, value in model["troops"].items()
            }

        def model_trace(self, data):
            if set(data) != {"project", "troop", "level", "count", "side"}:
                raise ValueError("需要阵型、兵种、等级、数量和方向")
            document = adapter.make_example(offline, model, adapter.INTL_FORMAT, **data)
            return {
                "document": document,
                "report": adapter.run(document, international=True),
            }

        def do_GET(self):
            if not self.local():
                return self.json({}, 403)
            path = urlsplit(self.path).path
            if art := sprites.art_response(path, data_only=True):
                return self.reply(*art)
            if path.startswith(("/sprites/", "/battle-clips/")):
                return self.send_error(404)
            return super().do_GET()

        def catalogue(self):
            return {"modes": {"home": supported}}

        def scene(self, data):
            doc = data.get("document")
            bundled = doc is None
            if bundled:
                doc = offline.project(data.get("layout"))
            elif international and isinstance(doc, dict) and isinstance(doc.get("input"), dict) and doc["input"].get("action") == "OpenLayout":
                # Keep the data-only preview's existing level policy for linked geometry.
                from layout_links import resolve
                linked = resolve({"link": doc["input"].get("normalized_identifier"), "snapshot": doc})
                points = linked["document"]["village"]["layout"]["objects"]
                objects = [offline.cn_sample(dict(offline.TYPES[str(p["data"]["global_id"])],
                                                  level=None, x=p["x"], y=p["y"]), linked["th"]) for p in points]
                doc = offline.project(linked["key"], objects)
                bundled = True
            checked = offline.edited(doc)
            th = checked["generation"]["target_town_hall_level"]
            village = village_editor.home_village(doc, th, database=database)
            scene = visual_scene(village, sprites, data_only=True)
            if bundled:
                # Bundled examples only supply positions. Do not show fallback level 1 as observed.
                for obj in scene["objects"]:
                    obj.update(offline.cn_sample(obj, th))
            scene.update(
                defense=checked["defense"],
                layoutRevision=checked["layoutRevision"],
                **offline.profile_fields(),
                native=False,
            )
            return scene

    previous = offline.CN
    try:
        offline.CN = profile
        with server_class(("127.0.0.1", port), CNHost) as http:
            if international:
                from app_version import viewer_versions
                http.versions = viewer_versions(profile["source"]["apk_version"])
            yield http
    finally:
        offline.CN = previous


def run_cn(database, port, server_class, visual_scene, sprites, *, international=False):
    with cn_server(
        database, port, server_class, visual_scene, sprites, international=international
    ) as http:
        label = (f"COCHelper {http.versions['appVersion']} · 国际服资源 {http.versions['resourceVersion']}"
                 if international else "国服 19.100.1")
        print(
            f"{label} · 离线数据模式（非原生战斗） http://127.0.0.1:{http.server_port}/",
            flush=True,
        )
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
