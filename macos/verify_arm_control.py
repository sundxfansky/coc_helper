"""Compare the same independent CoC-AI engine on Android and macOS, never a native CN verifier."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools/clash-replay"), str(ROOT / "tools/village-viewer")]
import arm_score as arm
import cn_profile
import offline_host as host


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--serial", required=True)
    p.add_argument("--adb", type=Path, default=arm.DEFAULT_ADB)
    options = p.parse_args()
    folder = arm.OUT / "control"
    host.CN = cn_profile.read_profile(arm.OUT.parent / "profile.json")
    lab = host.lab
    provider = folder / arm.PROVIDER
    worker = arm.OUT / "arm64-v8a/replay-worker"
    arm.arm_elf(provider)
    files = {arm.PROVIDER: arm.sha(provider)}
    report = {
        "worker": arm.sha(worker),
        "model": lab.CAT["engine"],
        "nativeCN": False,
        "gameInstalled": False,
        "profile": host.CN["digest"],
        "androidBridge": files[arm.PROVIDER],
        "macEngine": lab.CAT["hash"],
        "tickMs": 100,
        "results": [],
    }
    run_time = 0
    with arm.android_pool(
        options.adb,
        options.serial,
        worker,
        folder,
        files,
        control=True,
    ) as pool:
        before = pool.memory()[0]
        for layout in host.SAMPLES:
            project = host.project(layout)
            geometry = host.geometry(project)
            hp = host.cn_hp(project)
            for index, plans in enumerate(lab.CAT["plans"]):
                for side, plan in plans.items():
                    case = {
                        "layout": geometry,
                        "army": index,
                        "hp": hp,
                        "events": lab.parse(plan, index),
                    }
                    baseline = json.loads(
                        subprocess.check_output(
                            [lab.EXE], input=json.dumps(case).encode(), timeout=8
                        )
                    )
                    expected = {
                        "stars": baseline["stars"],
                        "destruction": baseline["pct"],
                        "finalTick": baseline["ticks"],
                    }
                    try:
                        start = time.monotonic_ns()
                        checks = arm.verify_runs(pool, case, expected, "events")
                        run_time += time.monotonic_ns() - start
                    except ValueError as e:
                        raise ValueError(f"{layout} {index} {side}: {e}") from e
                    report["results"].append(
                        dict(layout=layout, army=index, side=side, **checks)
                    )
        after = pool.memory()[0]
        arm.require(before["pid"] == after["pid"], "Worker changed during verification")
        report["singleWorker"] = True
        report["androidBatchMs"] = round(run_time / 1e6)
    report["androidRuns"] = len(report["results"]) * 4
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
