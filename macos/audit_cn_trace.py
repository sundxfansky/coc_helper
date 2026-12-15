"""Check the recorded release-specific model timeline without running a battle engine."""

import argparse
import csv
import itertools
import json
from collections import defaultdict
from pathlib import Path

import cn_battle as cn
from cn_battle import arm


def audit(doc, result, *, international=False):
    check = arm.require
    tables = cn.intl_tables() if international else cn.tables()
    fmt = cn.INTL_FORMAT if international else cn.FORMAT
    check(
        doc["identity"] == tables["identity"]
        and type(doc["identity"]["build"]) is int
        and doc["format"] == result["format"] == fmt,
        "Unexpected model input",
    )
    check(
        result["nativeCN"] is False
        and result["scoreFinalized"] is True
        and result["stepMs"] == 100
        and result["commandTickMs"] == 16,
        "Unexpected result source or clock",
    )
    end = arm.check_score(result)["finalTick"]
    check(0 < end <= 1800, "Bad model duration")
    objects = doc["level"]["buildings"]
    initial = {
        o["id"]: tables["objects"][o["data"]]["hp"][o["lvl"]] * 100 for o in objects
    }
    check(
        len(initial) == len(objects) == len(result["initialHp"])
        and initial == dict(result["initialHp"]),
        "Initial HP mismatch",
    )
    scoring = {o["id"] for o in objects if o["data"] != 1000010}
    (hall,) = (o["id"] for o in objects if o["data"] == 1000001)
    levels = {row["id"]: row["cnt"] for row in doc["attacker"]["unit_upgrades"]}
    receipts = result["receipts"]
    check(
        len(receipts)
        == result["commandCount"]
        == len(doc["cmd"]) - result["pendingCommands"]
        and result["pendingCommands"] >= 0
        and all(
            (order["c"]["base"]["t"] * 16 + 99) // 100 >= end
            for order in doc["cmd"][len(receipts) :]
        ),
        "Wrong number of receipts",
    )
    drops = defaultdict(list)
    for order, receipt in zip(doc["cmd"], receipts):
        c = order["c"]
        troop = tables["troops"][c["d"]]
        level = levels[c["d"]]
        check(
            c["d"] == receipt["data"]
            and c["base"]["t"] == receipt["orderTick"]
            and (c["base"]["t"] * 16 + 99) // 100 == receipt["step"] < end,
            "Wrong deployment or time",
        )
        check(
            receipt["level"] == level + 1
            and [receipt["hp"], receipt["dps"]] == troop["levels"][level]
            and receipt["attackMs"] == troop["attack_ms"],
            "Troop stats mismatch",
        )
        drops[receipt["step"]].append(receipt["unit"])
    changes = defaultdict(dict)
    last_change = 0
    for t, obj, hp in result["hpChanges"]:
        check(
            0 < t <= end
            and t >= last_change
            and obj in initial
            and 0 <= hp <= initial[obj]
            and obj not in changes[t],
            "Invalid HP event",
        )
        last_change = t
        changes[t][obj] = hp
    trace = result["trace"]
    check(
        trace
        and trace[0][0] == 0
        and trace[-1][0] == end
        and all(a[0] < b[0] for a, b in itertools.pairwise(trace)),
        "Bad timeline bounds",
    )
    states = {row[0]: row[1:] for row in trace}
    dead = set()
    rows = []
    for step in sorted(set(states) | set(changes) | set(drops)):
        if step in states:
            stars, pct, fallen, alive, traps = states[step]
        lost = []
        for obj, hp in changes[step].items():
            check(obj not in dead, "HP changed after destruction")
            if hp == 0:
                dead.add(obj)
                lost.append(obj)
        destroyed = len(scoring & dead)
        recomputed = destroyed * 100 // len(scoring)
        score = int(hall in dead) + int(recomputed >= 50) + int(recomputed == 100)
        check(
            (stars, pct, fallen) == (score, recomputed, hall in dead),
            f"Score not explained by HP at step {step}",
        )
        rows.append(
            [
                step,
                step * 100,
                stars,
                pct,
                destroyed,
                alive,
                traps,
                len(changes[step]),
                " ".join(map(str, lost)),
                " ".join(map(str, drops[step])),
            ]
        )
    check(
        result["stars"] == stars and result["destruction"] == pct,
        "Final score mismatch",
    )
    return rows


def audit_batch(*, international=False):
    # Recompute on Mac and require the exact hashes recorded on Android before
    # interpreting the events independently of the model's own scoring code.
    from verify_cn_model import cases, digest

    folder = cn.INTL_OUT if international else cn.OUT
    report = json.loads((folder / "verification.json").read_bytes())
    arm.require(
        report["allTracesMatch"] is True
        and report["nativeCN"] is False
        and (
            report["identity"] == cn.intl_tables()["identity"]
            if international
            else arm.same_build(report)
        ),
        "Wrong verification report",
    )
    for path, expected in report["sha256"].items():
        arm.require(
            arm.sha(folder / path) == expected, "Binary or catalog changed: " + path
        )
    data = {}
    for name, doc in cases(international):
        result = cn.run(doc, international=international)
        ref = report["cases"][name]
        arm.require(
            digest(doc) == ref["documentSha256"]
            and digest(result) == ref["traceSha256"],
            f"{name}: trace or input changed",
        )
        rows = audit(doc, result, international=international)
        data[name] = {
            "boundaries": len(rows),
            "destroyed": rows[-1][4],
            "pct": rows[-1][3],
            "stars": rows[-1][2],
        }
    arm.require(data.keys() == report["cases"].keys(), "Case list changed")
    count = sum(row["boundaries"] for row in data.values())
    record = {
        "identity": report["identity"],
        "native": False,
        "nativeCN": False,
        "matchedTraceHashes": True,
        "eventBoundaries": count,
        "byCase": data,
    }
    (folder / "audit.json").write_text(json.dumps(record, indent=2) + "\n")
    print(f"{len(data)} model traces, {count} event boundaries checked")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("document", type=Path, nargs="?")
    p.add_argument("trace", type=Path, nargs="?")
    p.add_argument(
        "--batch",
        action="store_true",
        help="Recheck the Android cross-platform report on Mac",
    )
    p.add_argument("--csv", type=Path)
    p.add_argument("--intl", action="store_true")
    args = p.parse_args()
    if args.batch:
        if args.document or args.trace or args.csv:
            p.error("Use --batch alone")
        audit_batch(international=args.intl)
        raise SystemExit
    if not args.document or not args.trace:
        p.error("Supply document and trace, or --batch")
    rows = audit(
        json.loads(args.document.read_bytes()),
        json.loads(args.trace.read_bytes()),
        international=args.intl,
    )
    if args.csv:
        with args.csv.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    "模型步",
                    "毫秒",
                    "星数",
                    "摧毁率(%)",
                    "已毁计分建筑",
                    "存活进攻单位",
                    "已触发陷阱",
                    "血量变动数",
                    "本步摧毁对象ID",
                    "此后下兵ID",
                ]
            )
            writer.writerows(rows)
    print(
        f"Model-only: {len(rows)} event boundaries checked; {rows[-1][4]} scoring buildings destroyed, {rows[-1][3]}%, {rows[-1][2]} stars."
    )
