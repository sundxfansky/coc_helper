"""Dedicated 19.32.21 Home viewer. The upstream CLI and data-only server stay separate."""

import argparse
import json
import os
import re
from contextlib import ExitStack


def verify_viewer_art(art, inputs, release):
    """Check the build and linked hero sprites before exposing a native viewer."""
    from intl_equipment import verify_equipment

    report = json.loads((art / "report.json").read_bytes())
    sha = release["apk_sha256"]
    if (report.get("build"), report.get("apk_sha256")) != (release["apk_version_code"], sha):
        raise ValueError("Artwork does not match the native release")
    _, stats = verify_equipment(art, inputs / "assets/logic/character_items.csv", sha, decode=False)
    return stats


def forwarded_request(headers):
    """An SSH forward may use a different local port from the one inside Docker."""
    hosts = headers.get_all("Host", [])
    origins = headers.get_all("Origin", [])
    if len(hosts) != 1 or not re.fullmatch(
        r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?", hosts[0]
    ):
        return False
    return not origins or origins == ["http://" + hosts[0]]


def live_capacity():
    value = os.environ.get("COCHELPER_LIVE_SLOTS", "2")
    if not re.fullmatch("[1-8]", value):
        raise ValueError("COCHELPER_LIVE_SLOTS must be an integer from 1 to 8")
    return int(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8795)
    parser.add_argument("--container", action="store_true", help="Use the private Compose runtime")
    args = parser.parse_args()
    import game_version

    game_version.VIEWER_RELEASE = game_version.INTERNATIONAL
    import serve
    from app_version import viewer_versions
    from intl_runtime import INPUT, prepare_worker
    from verify_intl import REFERENCE, check_live, checked

    class ForwardedViewer(serve.Viewer):
        def parse_request(self):
            if not super().parse_request():
                return False
            if not forwarded_request(self.headers):
                self.send_error(403)
                return False
            return True

    with ExitStack() as resources:
        if args.container:
            cmd, info = prepare_worker(in_container=True)
        address = "0.0.0.0" if args.container else "127.0.0.1"
        viewer = ForwardedViewer if args.container else serve.Viewer
        slots = live_capacity() if args.container else 1
        server = resources.enter_context(
            serve.ViewerServer((address, args.port), viewer, live_slots=slots)
        )
        server.layouts = serve.BundledLayouts()
        art = serve.DERIVED / "village-viewer" / f"apk-{game_version.VIEWER_RELEASE['apk_version_code']}"
        verify_viewer_art(art, INPUT, game_version.VIEWER_RELEASE)
        serve.BATTLE_CLIPS = art / "battle-clips"
        serve.REFERENCE_SPRITES = art / "reference-sprites"
        server.sprites = serve.Sprites(None, art / "rendered-sprites")
        shots = art / "shots.json"
        if shots.is_file():
            for type_id, (source, names, rotate) in json.loads(
                shots.read_bytes()
            ).items():
                if isinstance(names, str):
                    names = [names]
                urls = [server.sprites.rendered.get((source, key)) for key in names]
                if urls and all(urls):
                    server.sprites.projectiles[int(type_id)] = {
                        "urls": urls,
                        "rotate": rotate,
                    }
        server.army_library = serve.CompositionLibrary(
            serve.DERIVED / "village-viewer/compositions-190032022", server.sprites
        )
        if args.container:
            from guest_sessions import GuestSessions
            server.guests = GuestSessions(server.army_library)
        else:
            cmd, info = prepare_worker(allow_portable=True)
        # Even at live capacity, planned attacks and recording playback can proceed.
        server.replay = resources.enter_context(serve.ReplayPool(slots + 1, worker_command=cmd))
        resources.callback(server.live_battles.close)
        doc = json.loads(REFERENCE.read_bytes())
        score = checked(server.replay.run(doc), doc)
        if (not server.replay.live_available or not score["scoreFinalized"]
                or score["destruction"] != 100 or score["stars"] != 3):
            raise RuntimeError("Native worker failed the Home Village smoke test")
        if args.container:
            check_live(server.replay, doc, score)
            print("Native replay, live deployment and reset passed", score, flush=True)
        resource_version = info["source"]["apk_version"]
        server.native_info = {
            **viewer_versions(resource_version, container=args.container),
            "build": info["guest"]["bridgeBuild"],
            "version": resource_version,
            "engine": "libg",
            "live": True,
            "workers": slots + 1,
        }
        if args.container:
            server.native_info["runtime"] = "docker"
        print(
            f"COCHelper {server.native_info['appVersion']} · 国际服资源 {resource_version} · "
            f"原生战斗 http://127.0.0.1:{server.server_port}/",
            flush=True,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
