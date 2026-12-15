"""Dedicated 19.32.18 Home viewer. The upstream CLI and data-only server stay separate."""

import argparse
import json
from contextlib import ExitStack


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8795)
    args = parser.parse_args()
    import game_version

    game_version.VIEWER_RELEASE = game_version.INTL_190032019
    import serve
    from intl_runtime import prepare_worker
    from verify_intl import REFERENCE, checked

    with ExitStack() as resources:
        server = resources.enter_context(
            serve.ViewerServer(("127.0.0.1", args.port), serve.Viewer)
        )
        server.layouts = serve.BundledLayouts()
        art = serve.DERIVED / "village-viewer/apk-190032019"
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
            serve.DERIVED / "village-viewer/compositions-190032019", server.sprites
        )
        cmd, info = prepare_worker()
        server.replay = resources.enter_context(serve.ReplayPool(2, worker_command=cmd))
        resources.callback(server.live_battles.close)
        doc = json.loads(REFERENCE.read_bytes())
        score = checked(server.replay.run(doc), doc)
        if not server.replay.live_available or not score["scoreFinalized"]:
            raise RuntimeError("Native worker failed the Home Village smoke test")
        server.native_info = {
            "build": info["guest"]["bridgeBuild"],
            "version": "19.32.18",
            "engine": "libg",
            "live": True,
            "workers": 2,
        }
        print(
            f"国际服 19.32.18 · 原生战斗 http://127.0.0.1:{server.server_port}/",
            flush=True,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
