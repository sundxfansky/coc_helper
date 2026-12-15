"""Match an existing NathanNT Docker report to a release. Never start or rebuild a worker."""

import argparse
import json
from pathlib import Path

from port import INTL, check, load, sha, verify_data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument(
        "report", type=Path, help="verification.json beside matching worker and bridge"
    )
    p.add_argument(
        "--runtime",
        type=Path,
        required=True,
        help="Actual pinned native input directory",
    )
    a = p.parse_args()
    info, _ = verify_data(a.run)
    source = info["source"]
    check(
        info["package"] == INTL and not info["missingX86"],
        "Requires the international x86_64 libraries",
    )
    result = load(a.report)
    runtime = load(a.runtime / "inputs.json")
    check(
        source == result["source"] == runtime["source"] and runtime["package"] == INTL,
        "Mixed builds",
    )
    check(
        result["guest"]
        == {
            "kernel": "Linux",
            "machine": "x86_64",
            "bridgeBuild": int(source["apk_version_code"]),
        },
        "Guest build mismatch",
    )
    expected = {
        n: v
        for n, v in runtime["files"].items()
        if n.startswith(("lib/x86_64/", "assets/"))
    }
    actual = {}
    for sub in ("lib/x86_64", "assets"):
        folder = a.runtime / sub
        for path in (folder, *folder.rglob("*")):
            check(not path.is_symlink(), "Symlink: " + str(path))
            if path.is_file():
                actual[path.relative_to(a.runtime).as_posix()] = sha(path)
    check(
        actual == expected and len(actual) == result["inputsChecked"],
        "Changed runtime files",
    )
    check(
        all(
            info["libraries"].get(n) == v
            for n, v in actual.items()
            if n.startswith("lib/")
        ),
        "Mixed native libraries",
    )
    check(
        result["engineSha256"] == actual["lib/x86_64/libg.so"], "Engine digest mismatch"
    )
    for filename, key in [
        ("libclash_sim.so", "bridgeSha256"),
        ("replay-worker", "workerSha256"),
    ]:
        check(
            sha(a.report.parent / filename) == result[key],
            filename + " changed; rerun suite",
        )
    if "inputsSha256" in result:
        check(
            sha(a.runtime / "inputs.json") == result["inputsSha256"],
            "Report input identity mismatch",
        )
    else:
        # Legacy reports did not bind the manifest; only accept byte-identical pinned inputs.
        check(
            sha(a.runtime / "inputs.json")
            == sha(a.run / "inputs/inputs.json")
            == "8b7245e18d807dc52be2a7c36a0c72a26a816c063988a89ae67b4c08ffc4a703",
            "Need inputsSha256 from the new suite",
        )
    check(
        result["workerResponse"]["status"] == 0
        and all(
            result[k] is True
            for k in ("nativeBattleExecuted", "liveMatchesReplay", "resetRestored")
        ),
        "Native suite incomplete",
    )
    cold = result["coldStarts"]
    check(
        len(cold) >= 3 and all(r == cold[0] and r["scoreFinalized"] for r in cold),
        "Non-deterministic or unfinished replay",
    )
    check(
        result["syntheticLayouts"]
        and all(
            result["emptyControl"][k] == 0
            for k in ("stars", "destruction", "commandCount")
        ),
        "Missing layout or empty control",
    )
    print(
        json.dumps(
            {
                "existingReportMatches": True,
                "ranNativeNow": False,
                "version": source["apk_version"],
                "coldStarts": len(cold),
                "layouts": len(result["syntheticLayouts"]),
                "sameBuildKnownResultCompared": result.get(
                    "sameBuildKnownResultCompared", False
                ),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
