"""Compare a release run with a verified run or the current deployed release."""

import argparse
import json
from pathlib import Path

from port import check, differences, load, sha, tree, verify_data


def equipment_coverage(result, art, source):
    # Older runs lack this separate UI index. Do not report all icons as added.
    path = art / "equipment/index.json"
    if path.is_file():
        gear = load(path)
        check(gear["apk_sha256"] == source["apk_sha256"], "Mixed equipment index")
        result["equipment"] = gear["images"]


def run_coverage(root):
    info, report = verify_data(root)
    result = {
        "tables": info["tables"],
        "libraries": info["libraries"],
        "counts": report["counts"],
    }
    if report.get("profile"):
        result["buildingProfiles"] = load(root / "inputs/profile.json")["entries"]
    if (root / "verified.json").is_file():
        stats = load(root / "verified.json")
        check(stats["source"] == info["source"], "Mixed art summary")
        art = root / "art"
        check(
            tree(art) == load(root / "art.lock.json"),
            "Art changed; verify the run before comparing",
        )
        main = load(art / "battle-clips/index.json")
        extra = load(art / "battle-clips/scenery-extra.json")
        result.update(
            actors=main["actors"],
            actorSettings=main["settings"],
            atlases={
                k: v
                for k, v in tree(art).items()
                if k.startswith("battle-clips/") and k.endswith(".png")
            },
            buildingStates=main["buildings"],
            idle=extra["buildings"],
            crews=extra["settings"],
            shots=load(art / "shots.json"),
            missingShots=stats["art"]["missingShots"],
            crafted=stats["art"]["crafted"],
            outsideViewerStyles=dict.fromkeys(stats["art"]["outsideViewerStyles"]),
            static={
                k: sha(art / "rendered-sprites" / k)
                for k in load(art / "report.json")["static"]
            },
        )
        equipment_coverage(result, art, info["source"])
    return info["package"], info["source"], result


def deployed_coverage(inputs, art, inventory_path, summary_path):
    release = load(inputs)
    source = release["source"]
    check(
        release["package"] == "com.supercell.clashofclans",
        "Baseline must be the international release",
    )
    db = inputs.parent / "game_database"
    manifest = load(db / "manifest.json")
    check(
        manifest["provenance"]["apk_sha256"] == source["apk_sha256"],
        "Mixed baseline database",
    )
    check(release["counts"] == manifest["counts"], "Baseline database manifest changed")
    for name, digest in release["files"].items():
        check(
            (inputs.parent / name).is_file() and sha(inputs.parent / name) == digest,
            "Baseline input changed: " + name,
        )
    inventory = load(inventory_path)
    check(inventory["source"] == source, "Mixed baseline inventory")
    result = {
        "tables": inventory["tables"],
        "libraries": inventory["libraries"],
        "counts": release["counts"],
        "buildingProfiles": load(inputs.parent / "profile.json")["entries"],
    }
    summary = load(summary_path)
    check(summary["source"] == source and summary.get("art"), "Mixed baseline summary")
    report = load(art / "report.json")
    check(
        report["build"] == int(source["apk_version_code"])
        and report.get("apk_sha256", source["apk_sha256"]) == source["apk_sha256"],
        "Mixed baseline art",
    )
    check(not report["errors"], "Baseline importer errors")
    main = load(art / "battle-clips/index.json")
    extra = load(art / "battle-clips/scenery-extra.json")
    images = tree(art)
    result.update(
        actors=main["actors"],
        actorSettings=main["settings"],
        atlases={
            k: v
            for k, v in images.items()
            if k.startswith("battle-clips/") and k.endswith(".png")
        },
        buildingStates=main["buildings"],
        idle=extra["buildings"],
        crews=extra["settings"],
        shots=load(art / "shots.json"),
        missingShots=summary["art"]["missingShots"],
        crafted=summary["art"]["crafted"],
        outsideViewerStyles=dict.fromkeys(summary["art"]["outsideViewerStyles"]),
        static={k: sha(art / "rendered-sprites" / k) for k in report["static"]},
    )
    equipment_coverage(result, art, source)
    return release["package"], source, result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "previous",
        type=Path,
        help="Verified run directory or current deployed inputs.json",
    )
    p.add_argument("candidate", type=Path, help="Verified candidate run directory")
    p.add_argument(
        "--baseline-art",
        type=Path,
        help="Deployed art directory when previous is inputs.json",
    )
    p.add_argument(
        "--baseline-inventory",
        type=Path,
        help="Small APK fingerprint summary for deployed baseline",
    )
    p.add_argument(
        "--baseline-summary",
        type=Path,
        help="Small prior verification report for deployed baseline",
    )
    args = p.parse_args()
    if args.previous.is_file() and args.previous.name == "inputs.json":
        check(
            args.baseline_art and args.baseline_inventory and args.baseline_summary,
            "Pass the deployed art, inventory, and summary",
        )
        old_package, old_source, x = deployed_coverage(
            args.previous,
            args.baseline_art,
            args.baseline_inventory,
            args.baseline_summary,
        )
    else:
        old_package, old_source, x = run_coverage(args.previous)
    new_package, new_source, y = run_coverage(args.candidate)
    check(old_package == new_package, "Different channels")
    print(
        json.dumps(
            {
                "from": old_source,
                "to": new_source,
                "uncompared": sorted(x.keys() ^ y.keys()),
                "delta": {
                    k: differences(x[k], y[k])
                    for k in sorted(x.keys() & y.keys())
                    if x[k] != y[k]
                },
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
