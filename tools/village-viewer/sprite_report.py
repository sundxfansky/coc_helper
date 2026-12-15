"""List placement artwork keys for the Mac Home viewer; no game images are exported."""

import argparse
import csv
import json
from pathlib import Path

from offline_host import STYLES
from serve import DERIVED, Sprites
from village_editor import catalogue

ART = DERIVED / "village-viewer"


def placements(database, sprites):
    _, files = catalogue(database=database)
    for name in sorted(STYLES):
        table, path = files[name]
        entity = json.loads(path.read_bytes())
        first = entity["rows"][0]["raw_fields"]
        for level, row in enumerate(entity["rows"], 1):
            fields = row["raw_fields"]
            source = fields.get("SWF") or first.get("SWF")
            export = fields.get("ExportName") or fields.get("ExportNameDefault")
            key = f"{Path(source).stem}/{export}.png" if source and export else ""
            sprite = sprites.for_placement(name, level, fields, first)
            if sprite and sprite["url"] == sprites.rendered.get(("layered", export)):
                key = f"layered/{export}.png"
            if name == "Wall":
                standard = sprites.wall_styles.get(level, {}).get("standard", {})
                sprite = standard.get(0) or sprite
            result = sprite["kind"] if sprite else "missing"
            yield (
                table,
                name,
                level,
                source,
                key,
                result,
                sprite and sprite.get("level"),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--sprite-archive", type=Path, default=ART / "assets")
    parser.add_argument(
        "--rendered-sprites", type=Path, default=ART / "rendered-sprites"
    )
    args = parser.parse_args()
    version = json.loads((args.database / "manifest.json").read_bytes())["provenance"][
        "apk_version_code"
    ]
    sprites = Sprites(args.sprite_archive, args.rendered_sprites)
    rows = list(placements(args.database, sprites))
    ART.mkdir(parents=True, exist_ok=True)
    report = ART / f"home-sprites-{int(version)}.csv"
    with report.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "表",
                "对象",
                "等级",
                "逻辑资源名",
                "相对 rendered-sprites 的路径",
                "匹配来源",
                "匹配等级",
            ]
        )
        writer.writerows(rows)
    paths = {row[4] for row in rows if row[4]}
    print(
        f"{report}: {len(rows)} 个等级记录，{len(paths)} 条不同路径，{sum(row[5] != 'missing' for row in rows)} 条有匹配"
    )


if __name__ == "__main__":
    main()
