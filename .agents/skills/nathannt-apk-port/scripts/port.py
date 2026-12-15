#!/usr/bin/env python3
"""Isolated NathanNT APK staging. Does not load native game code or publish releases."""

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

INTL = "com.supercell.clashofclans"
CN = "com.tencent.tmgp.supercell.clashofclans"
EFFECTS = "assets/logic/effects_logic.scindex"
TABLE = re.compile(r"assets/(logic|csv)/[a-zA-Z0-9_]+\.csv")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_bytes())


def save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def repo_at(arg):
    # .agents/skills/nathannt-apk-port/scripts/port.py belongs to this checkout.
    root = arg.resolve() if arg is not None else Path(__file__).resolve().parents[4]
    for required in ("tools/clash-replay/prepare_intl.py", "tools/village-viewer/intl_art.py"):
        if not (root / required).is_file():
            raise ValueError(f"Missing {required} in {root}; specify --repo <COCHelper root>")
    return root


def badging(apk):
    sdk = Path(
        os.environ.get("ANDROID_SDK_ROOT")
        or os.environ.get("ANDROID_HOME")
        or Path.home() / "Library/Android/sdk"
    )
    tools = sorted(sdk.glob("build-tools/*/aapt2"), reverse=True)
    tool = (
        os.environ.get("AAPT2")
        or shutil.which("aapt2")
        or (tools[0] if tools else None)
    )
    check(tool, "Set AAPT2 to Android SDK build-tools/aapt2")
    text = subprocess.check_output(
        [tool, "dump", "badging", apk], text=True, timeout=60
    )
    fields = dict(
        re.findall(
            r"(\w+)='([^']*)'",
            next(line for line in text.splitlines() if line.startswith("package:")),
        )
    )
    check(fields["name"] in (INTL, CN), "Unexpected package: " + fields["name"])
    check(
        re.fullmatch(r"[1-9][0-9]*", fields["versionCode"])
        and fields["versionName"]
        and not fields.get("split"),
        "Need a single base/universal APK with version metadata",
    )
    return fields


def inspect(apk):
    from run_standalone import LIBRARIES

    with ZipFile(apk) as z:
        names = set(z.namelist())
        check(len(names) == len(z.infolist()), "Duplicate archive member")
        check(
            "AndroidManifest.xml" in names and "assets/fingerprint.json" in names,
            "Missing base APK or fingerprint; do not use a split, XAPK or APKS archive",
        )
        fields = badging(apk)
        fp = json.loads(z.read("assets/fingerprint.json"))
        hashes = {"assets/" + x["file"]: x["sha"] for x in fp["files"]}
        check(
            len(hashes) == len(fp["files"]) and re.fullmatch("[0-9a-f]{40}", fp["sha"]),
            "Invalid fingerprint",
        )
        tables = sorted(
            n
            for n in names
            if n.startswith(("assets/logic/", "assets/csv/")) and n.endswith(".csv")
        )
        check(
            all(TABLE.fullmatch(n) for n in tables),
            "Unexpected CSV path; review schema",
        )
        expected = {n for n in hashes if TABLE.fullmatch(n)}
        check(
            expected == set(tables)
            and EFFECTS in names
            and "assets/logic/buildings.csv" in tables,
            "Missing or unexpected data: "
            + str(sorted(expected.symmetric_difference(tables))[:10]),
        )
        attachments = {n for n in names if n.endswith(".scattachment")}
        for n in [*tables, EFFECTS, *sorted(attachments)]:
            with z.open(n) as stream:
                check(
                    hashlib.file_digest(stream, "sha1").hexdigest() == hashes.get(n),
                    "Fingerprint mismatch: " + n,
                )
        libs = {}
        for n in sorted(names):
            if re.fullmatch(r"lib/[a-z0-9_-]+/[A-Za-z0-9._+\-]+\.so", n):
                with z.open(n) as stream:
                    libs[n] = hashlib.file_digest(stream, "sha256").hexdigest()
        source = {
            "apk_version": fields["versionName"],
            "apk_version_code": fields["versionCode"],
            "apk_sha256": sha(apk),
            "content_version": fp["version"],
            "content_root_sha1": fp["sha"],
        }
        return {
            "package": fields["name"],
            "source": source,
            "tables": {n: hashes[n] for n in tables},
            "effectsSha1": hashes[EFFECTS],
            "attachments": len(attachments),
            "notBundledAttachments": sum(
                n.endswith(".scattachment") and n not in names for n in hashes
            ),
            "libraries": libs,
            "missingX86": sorted(n for n in LIBRARIES if "lib/x86_64/" + n not in libs),
            "nativeBattleVerified": False,
        }


def differences(old, new):
    return {
        "added": sorted(new.keys() - old.keys()),
        "removed": sorted(old.keys() - new.keys()),
        "changed": sorted(k for k in old.keys() & new.keys() if old[k] != new[k]),
    }


def compare(info, base):
    if not base:
        return
    old = load(base)
    check(
        old["package"] == info["package"],
        "Do not compare releases from different channels",
    )
    info["baseline"] = old["source"]
    if "libraries" in old:
        info["libraryDiff"] = differences(old["libraries"], info["libraries"])
        info["tableDiff"] = differences(old["tables"], info["tables"])
    else:
        prev = {k: v for k, v in old["files"].items() if k.startswith("lib/")}
        info["changedPinnedLibraries"] = sorted(
            k for k, v in prev.items() if info["libraries"].get(k) != v
        )


def candidate(apk, info, dest, scratch):
    from cn_profile import candidate_profile, serialize
    from decode_logic import decode_file
    from prepare_game import inspect_index, prepare_database
    from prepare_release import copy_entry
    from run_standalone import LIBRARIES

    source = info["source"]
    dest.mkdir()
    with ZipFile(apk) as z:
        copy_entry(z, "assets/fingerprint.json", scratch)
        for name in info["tables"]:
            group = Path(name).parent.name
            target = dest / name
            target.parent.mkdir(exist_ok=True, parents=True)
            decoded = scratch / "decoded" / group
            decode_file(copy_entry(z, name, scratch), decoded)
            shutil.copyfile(decoded / (target.name + ".decoded"), target)
        index = copy_entry(z, EFFECTS, scratch)
        for n in info["libraries"]:
            if Path(n).name in LIBRARIES and Path(n).parts[1] in (
                "arm64-v8a",
                "x86_64",
            ):
                copy_entry(z, n, dest)
    release = dict(source)
    release["fingerprint_sha"] = release.pop("content_root_sha1")
    prepare_database(scratch, provenance=release)
    db = dest / "game_database"
    (scratch / "game_database").rename(db)
    report = {
        "package": info["package"],
        "source": source,
        "counts": load(db / "manifest.json")["counts"],
        "nativeBattleVerified": False,
        "candidateOnly": True,
    }
    # Keep original CSVs intact. Native header-only substitutions belong to a reviewed runtime, not the DB.
    _, records = inspect_index(index, {}, set())
    effects = [
        (int.from_bytes(uuid.UUID(r["key_uuid"]).bytes[:4], "little"), r["name"])
        for r in records
        if r["group"] == "logic-effect-data" and r.get("name")
    ]
    check(
        effects and len(dict(effects)) == len(effects),
        "Missing or duplicate effect ids",
    )
    with (dest / "effects.candidate.csv").open("x", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(
            [
                ("Name", "GlobalID"),
                ("String", "int"),
                *((name, i) for i, name in sorted(effects)),
            ]
        )
    report["effectIds"] = len(effects)
    try:
        profile = candidate_profile(db, source)
        (dest / "profile.json").write_bytes(serialize(profile))
        report.update(
            profile=sha(dest / "profile.json"), matchedTypes=len(profile["entries"])
        )
    except (ValueError, KeyError, IndexError, TypeError) as e:
        report["profileError"] = str(e)
    report["files"] = {
        p.relative_to(dest).as_posix(): sha(p)
        for group in ("assets", "lib")
        for p in sorted((dest / group).rglob("*"))
        if p.is_file()
    }
    report["files"]["effects.candidate.csv"] = sha(dest / "effects.candidate.csv")
    save(dest / "inputs.json", report)
    return report


def tree(path):
    files = {}
    for p in sorted(path.rglob("*")):
        check(not p.is_symlink(), "Unexpected symlink: " + str(p))
        if p.is_file() and p.name != ".DS_Store":
            files[p.relative_to(path).as_posix()] = sha(p)
    return files


def stage(apk, info, root, base):
    import cn_profile
    import prepare_intl

    dest = root / "inputs"
    src = info["source"]
    with TemporaryDirectory(dir=root) as tmp:
        tmp = Path(tmp)
        target = tmp / "inputs"
        if src["apk_sha256"] == prepare_intl.RELEASE["apk_sha256"]:
            report = prepare_intl.prepare(apk, target)
        else:
            report = candidate(apk, info, target, tmp / "scratch")
            if src["apk_sha256"] == cn_profile.APK_HASH:
                cn_profile.parse_profile((target / "profile.json").read_bytes())
                check(
                    (
                        report["counts"]["tables"],
                        report["counts"]["entities"],
                        report["counts"]["physical_rows"],
                    )
                    == (194, 22888, 52255),
                    "Incomplete CN database",
                )
        check(
            src == report["source"]
            and report["package"] == info["package"]
            and sha(apk) == src["apk_sha256"],
            "Release identity mismatch",
        )
        if base:
            previous = (
                base.parent if base.name == "inputs.json" else base.parent / "inputs"
            )
        if base and (previous / "inputs.json").is_file():
            old = load(previous / "inputs.json")
            check(old["source"] == info["baseline"], "Baseline inputs mismatch")
            info["inputDiff"] = differences(old["files"], report["files"])

            def cols(p):
                with p.open(encoding="utf-8-sig", newline="") as f:
                    reader = csv.reader(f)
                    return [next(reader, None), next(reader, None)]

            info["schemaChanges"] = [
                n
                for n in info["inputDiff"]["changed"]
                if TABLE.fullmatch(n) and cols(target / n) != cols(previous / n)
            ]
        target.rename(dest)
    save(root / "inventory.json", info)
    save(root / "inputs.lock.json", tree(dest))


def verify_data(root):
    info = load(root / "inventory.json")
    dest = root / "inputs"
    lock = load(root / "inputs.lock.json")
    diff = differences(lock, tree(dest))
    check(not any(diff.values()), "Staged files changed: " + str(diff)[:600])
    r = load(dest / "inputs.json")
    db = load(dest / "game_database/manifest.json")
    check(
        r["source"] == info["source"] == db["provenance"]
        and info["package"] == r["package"],
        "Mixed releases",
    )
    check(
        db["counts"] == r["counts"]
        and db["counts"]["tables"]
        == sum(n.startswith("assets/logic/") for n in info["tables"]),
        "Database table mismatch",
    )
    for n, h in r["files"].items():
        check(
            lock.get(n) == h
            and (not n.startswith("lib/") or info["libraries"].get(n) == h),
            "Input digest mismatch: " + n,
        )
    if r.get("profile"):
        check(
            lock.get("profile.json") == r["profile"]
            and load(dest / "profile.json")["source"] == info["source"],
            "Profile mismatch",
        )
    return info, r


def art(repo, root, apk, info):
    check(
        info["package"] == INTL, "CN has a separate renderer contract; use --data-only"
    )
    check(
        info["attachments"] and sha(apk) == info["source"]["apk_sha256"],
        "Wrong APK or missing art",
    )
    check(
        not (root / "art").exists(), "Art already exists; verify it or create a new run"
    )
    with TemporaryDirectory(dir=root) as tmp:
        output = Path(tmp) / "art"
        subprocess.run(
            [
                sys.executable,
                "-B",
                repo / "tools/village-viewer/intl_art.py",
                apk,
                "--inputs",
                root / "inputs",
                "--output",
                output,
            ],
            env={
                **os.environ,
                "PYTHONPATH": str(repo / ".tools/art/studio")
                + os.pathsep
                + os.environ.get("PYTHONPATH", ""),
            },
            check=True,
        )
        output.rename(root / "art")
    save(root / "art.lock.json", tree(root / "art"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["inspect", "run", "verify", "art"])
    p.add_argument(
        "path",
        type=Path,
        help="APK for inspect/run; existing run directory for verify/art",
    )
    p.add_argument("--repo", type=Path)
    p.add_argument(
        "--baseline",
        type=Path,
        help="Previous inventory.json or inputs.json from the same channel",
    )
    p.add_argument("--apk", type=Path, help="Original APK for art")
    p.add_argument("--data-only", action="store_true")
    p.add_argument("--output", type=Path, help="Fresh run directory (run only)")
    a = p.parse_args()
    repo = repo_at(a.repo)
    sys.path[:0] = [
        str(repo / "tools" / sub)
        for sub in ("village-viewer", "clash-replay", "game-data")
    ]
    if a.action in ("inspect", "run"):
        apk = a.path.resolve(strict=True)
        info = inspect(apk)
        base = a.baseline
        if not base and info["package"] == INTL:
            default = repo / ".tools/intl-inputs/190032019/inputs.json"
            if default.is_file():
                base = default
        compare(info, base)
        if a.action == "inspect":
            print(json.dumps(info, indent=2))
            return
        s = info["source"]
        root = a.output or repo / ".tools/apk-ports" / (
            s["apk_version_code"] + "-" + s["apk_sha256"][:12]
        )
        root.mkdir(parents=True, exist_ok=False)
        print("Run:", root, flush=True)
        stage(apk, info, root, base)
    else:
        root = a.path.resolve(strict=True)
        apk = a.apk
    info, data = verify_data(root)
    summary = {
        "source": info["source"],
        "counts": data["counts"],
        "effectIds": data["effectIds"],
        "matchedTypes": data.get("matchedTypes"),
        "profileError": data.get("profileError"),
        "nativeBattleVerified": False,
        "missingX86": info["missingX86"],
    }
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    if a.action == "art" or (
        a.action == "run" and not a.data_only and info["package"] == INTL
    ):
        check(apk, "Supply --apk for art")
        art(repo, root, apk, info)
    if (
        (root / "art").exists()
        or (root / "art.lock.json").exists()
        or (root / "verified.json").exists()
    ):
        from audit_art import audit

        diff = differences(load(root / "art.lock.json"), tree(root / "art"))
        check(not any(diff.values()), "Art files changed: " + str(diff)[:600])
        summary["art"] = audit(repo, root, info)
        print(json.dumps(summary["art"], ensure_ascii=False))
    else:
        summary["art"] = "not run"
    check(
        not data.get("profileError"),
        "Candidate profile needs review: " + str(data.get("profileError")),
    )
    if a.action != "verify":
        save(
            root / ("verified.json" if (root / "art").exists() else "data-check.json"),
            summary,
        )


if __name__ == "__main__":
    main()
