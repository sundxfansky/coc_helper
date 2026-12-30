"""Run with the viewer interpreter, never the live HTTP server."""

import csv
import json
import sys
from pathlib import Path


def main(repo, inputs, art):
    sys.path.insert(0, str(repo / "tools/village-viewer"))
    import crafted_defenses
    import serve
    import sprite_report
    from offline_host import STYLES
    from village_editor import catalogue

    db = inputs / "game_database"
    serve.REFERENCE_SPRITES = art / "reference-sprites"
    serve.BATTLE_CLIPS = art / "battle-clips"
    sprites = serve.Sprites(None, art / "rendered-sprites")
    crafted_defenses.DATABASE = db
    profile = json.loads((inputs / "inputs.json").read_bytes())
    crafted_defenses.VIEWER_RELEASE = profile["source"]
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
    equipment = 0
    if (art / "equipment/index.json").is_file():
        with (inputs / "assets/logic/character_items.csv").open(
            encoding="utf-8-sig", newline=""
        ) as stream:
            rows = csv.DictReader(stream)
            next(rows)
            for row in rows:
                if not row["Name"] or row.get("Deprecated") == "TRUE":
                    continue
                result = sprites.composition_images("equipment", row["Name"], row)
                if not result or "icon" not in result:
                    raise ValueError("Missing viewer equipment icon: " + row["Name"])
                equipment += 1
    _, files = catalogue(database=db)
    placements = list(sprite_report.placements(db, sprites))
    print(
        json.dumps(
            {
                "placements": placements,
                "unmapped": sorted(set(files) - set(STYLES)),
                "plans": plans,
                "equipment": equipment,
            }
        )
    )


if __name__ == "__main__":
    repo, root = map(Path, sys.argv[1:3])
    if len(sys.argv) == 4:
        main(repo, root, Path(sys.argv[3]))
    else:
        main(repo, root / "inputs", root / "art")
