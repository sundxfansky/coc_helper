"""Run with the viewer interpreter, never the live HTTP server."""

import json
import sys
from pathlib import Path


def main(repo, root):
    sys.path.insert(0, str(repo / "tools/village-viewer"))
    import crafted_defenses
    import serve
    import sprite_report
    from offline_host import STYLES
    from village_editor import catalogue

    db = root / "inputs/game_database"
    art = root / "art"
    serve.REFERENCE_SPRITES = art / "reference-sprites"
    serve.BATTLE_CLIPS = art / "battle-clips"
    sprites = serve.Sprites(None, art / "rendered-sprites")
    crafted_defenses.DATABASE = db
    from game_version import INTL_190032019, PROVENANCE
    profile = json.loads((root / "inputs/inputs.json").read_bytes())
    release = profile.get("source", {}).get("apk_sha256")
    crafted_defenses.VIEWER_RELEASE = (INTL_190032019 if release == INTL_190032019["apk_sha256"]
                                       else PROVENANCE)
    crafted_defenses._season_choices.cache_clear()
    craft = crafted_defenses._season_choices()
    plans = {
        name: {
            "thresholds": v["thresholds"],
            "sprites": [
                Path(source).stem + "/" + key + ".png" for source, key in v["stages"]
            ],
        }
        for name, v in craft.items()
    }
    _, files = catalogue(database=db)
    placements = list(sprite_report.placements(db, sprites))
    print(
        json.dumps(
            {
                "placements": placements,
                "unmapped": sorted(set(files) - set(STYLES)),
                "plans": plans,
            }
        )
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
