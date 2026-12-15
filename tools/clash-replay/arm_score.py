"""Score or full-trace Android verification. No APK, client, or x86 fallback. Python 3.11+."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from clash_sim import DEFAULT_ADB, ReplayPool, SimulationError, encode_document

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "macos/builds/cn/native"
GAME_HASH = "23062019fd190b8e441a30442ecc29c7b9461d42db8a7349ea095cf3204ca0ad"
IDENTITY = {
    "package": "com.tencent.tmgp.supercell.clashofclans",
    "build": 191000001,
    "abi": "arm64-v8a",
    "content": "987e450d4f69862aa502218c340a8359bb6500f2",
}
PROVIDER = "lib/libclash_sim.so"
GAME = "lib/libg.so"
CN_LIBRARY = ROOT / ".tools/CoC-CN-19.100.1/lib/arm64-v8a/libg.so"
SCORE = ("stars", "destruction", "finalTick")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def arm_elf(path):
    with path.open("rb") as f:
        head = f.read(20)
    require(
        head[:6] == b"\x7fELF\x02\x01" and head[16:20] == b"\x03\x00\xb7\x00",
        f"Not AArch64 ELF64 DYN: {path.name}",
    )


def check_score(result):
    require(isinstance(result, dict), "Expected score object")
    for name, limit in zip(SCORE, (3, 100, 2**31 - 1)):
        require(
            type(result.get(name)) is int and 0 <= result[name] <= limit,
            "Invalid " + name,
        )
    return {k: result[k] for k in SCORE}


def same_build(obj):
    identity = obj.get("identity") if isinstance(obj, dict) else None
    return identity == IDENTITY and type(identity["build"]) is int


def unique_fields(items):
    result = {}
    for key, value in items:
        require(key not in result, "Duplicate reference key: " + key)
        result[key] = value
    return result


def reference(raw):
    obj = json.loads(raw, object_pairs_hook=unique_fields)
    require(
        same_build(obj),
        "Not a CN 191000001 reference",
    )
    require(
        obj.get("nativeCN", True) is True
        and obj.get("native", True) is True
        and not obj.get("testOnly"),
        "Model or fixture is not a CN reference",
    )
    doc = obj.get("document")
    require(
        isinstance(doc, dict) and isinstance(doc.get("cmd"), list) and doc["cmd"],
        "Missing deployment commands",
    )
    require(
        all(isinstance(doc.get(k), dict) for k in ("level", "attacker", "defender")),
        "Incomplete battle document",
    )
    require(
        not {"events", "army", "layout"}.intersection(doc)
        and doc.get("format")
        not in ("cn-model-191000001/v1", "intl-model-190032019/v1"),
        "CoC-AI cases are not CN replays",
    )
    sample = ROOT / "examples/reference-19.32.4/attack.json"
    require(
        doc != json.loads(sample.read_bytes()),
        "The international example is not a CN reference",
    )
    encode_document(doc)
    expected = check_score(obj.get("result"))
    require(
        obj["result"].get("nativeCN", True) is True
        and obj["result"].get("native", True) is True
        and "modelReport" not in obj["result"],
        "Model score is not a CN reference",
    )
    require(
        expected["destruction"] > 0 and expected["finalTick"] > 0,
        "Use a non-trivial reference",
    )
    return doc, expected


def verify_runs(pool, doc, expected, command_key="cmd"):
    # Check state isolation too: the last attack is run AFTER the zero-action control.
    scores = []
    for i in range(4):
        result = pool.run({**doc, command_key: []} if i == 2 else doc)
        score = check_score(result)
        require(result.get("scoreFinalized") is True, "Unfinalized score")
        if i == 2:
            require(
                not score["stars"] and not score["destruction"],
                "No-deployment control damaged the base",
            )
            control = score
        else:
            require(score == expected, f"Score mismatch: {score} vs {expected}")
            scores.append(score)
    return {"score": scores[0], "repeatRuns": len(scores), "noDeployment": control}


def source_file(bundle, name, game_library):
    if name == GAME and game_library is not None:
        return game_library
    path = bundle / name
    require(
        path.resolve().is_relative_to(bundle.resolve()), "File outside bundle: " + name
    )
    return path


def inspect_bundle(bundle, pin, game_library=None):
    raw = (bundle / "manifest.json").read_bytes()
    require(
        pin and hashlib.sha256(raw).hexdigest() == pin,
        "Supply a trusted --manifest-sha256 for the exact external bundle",
    )
    data = json.loads(raw)
    require(
        same_build(data),
        "Wrong build, ABI or content",
    )
    files = data.get("files")
    require(
        isinstance(files, dict) and PROVIDER in files and files.get(GAME) == GAME_HASH,
        "Missing bridge or incorrect CN game library identity",
    )
    require(any(k.startswith("assets/") for k in files), "Missing runtime assets")
    for name, digest in files.items():
        require(
            re.fullmatch(r"(lib/[A-Za-z0-9_+.-]+\.so|assets/[a-zA-Z0-9_./+-]+)", name)
            and all(seg not in ("", ".", "..") for seg in name.split("/")),
            "Unexpected bundle path",
        )
        path = source_file(bundle, name, game_library)
        require(
            isinstance(digest, str)
            and re.fullmatch("[0-9a-f]{64}", digest)
            and path.is_file()
            and sha(path) == digest,
            "Missing or mismatched " + name,
        )
        if name.startswith("lib/"):
            arm_elf(path)
    require(files[PROVIDER] != GAME_HASH, "libg.so is not the project adapter")
    for folder in (
        OUT / "control",
        OUT / "model-191000001",
        OUT.parent.parent / "intl/model-190032019",
    ):
        control = folder / PROVIDER
        if control.is_file():
            require(
                files[PROVIDER] != sha(control), "CoC-AI control is not a CN provider"
            )
    return files


def offline_device(adb, serial):
    # Never pass paths supplied by a user to the Android shell. Push only checked files.
    require(
        re.fullmatch(r"emulator-[0-9]+", serial),
        "Only a dedicated emulator is supported",
    )
    prefix = [str(adb), "-s", serial]

    def cmd(*args):
        return subprocess.run(
            [*prefix, *args], capture_output=True, check=True, text=True, timeout=180
        ).stdout.strip()

    require(
        cmd("emu", "avd", "name").splitlines()[0] == "WorkerOnly35",
        "Expected the dedicated WorkerOnly35 AVD",
    )
    require(
        cmd("shell", "getprop", "ro.product.cpu.abi") == "arm64-v8a",
        "Unexpected guest ABI",
    )
    require(
        not cmd("shell", "pm", "list", "packages", "clashofclans"),
        "Use a clean AVD without the game installed",
    )
    require(
        "Active default network: none"
        in cmd("shell", "dumpsys", "connectivity").splitlines(),
        "Use an offline AVD",
    )
    return prefix, cmd


@contextmanager
def staged_android(adb, serial, worker, bundle, files, *, game_library=None):
    prefix, cmd = offline_device(adb, serial)
    arm_elf(worker)
    with TemporaryDirectory() as temp:
        payload = Path(temp) / "job"
        payload.mkdir()
        shutil.copyfile(worker, payload / "replay-worker")
        for name, digest in files.items():
            path = payload / name
            path.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(source_file(bundle, name, game_library), path)
            require(sha(path) == digest, "File changed during staging: " + name)
        remote = cmd("shell", "mktemp", "-d", "/data/local/tmp/score-XXXXXX")
        require(
            re.fullmatch(r"/data/local/tmp/score-[a-zA-Z0-9]{6}", remote),
            "Unexpected staging directory",
        )
        try:
            cmd("push", str(payload), remote)
            base = remote + "/job"
            exe = base + "/replay-worker"
            cmd("shell", "chmod", "700", exe)
            yield prefix, base, exe
        finally:
            cmd("shell", "rm", "-r", remote)


@contextmanager
def android_pool(
    adb, serial, worker, bundle, files, *, control=False, game_library=None, full=False
):
    require(not (control and full), "Control cannot verify native traces")
    with staged_android(
        adb, serial, worker, bundle, files, game_library=game_library
    ) as (prefix, base, exe):
        args = (
            ["coc-ai-control", "cn-hp-input"]
            if control
            else [base + "/" + GAME, base + "/assets"]
        )
        launch = [
            *prefix,
            "shell",
            "-T",
            "env",
            "LD_LIBRARY_PATH=" + base + "/lib",
            exe,
            *([] if full else ["--score-only"]),
            *args,
        ]
        with ReplayPool(1, worker_command=launch) as pool:
            if full:
                require(
                    not pool.score_only
                    and pool.live_available
                    and pool.actor_visuals_available,
                    "Full provider required",
                )
            else:
                require(
                    pool.score_only and not pool.live_available,
                    "Expected a score-only worker",
                )
            yield pool


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--bundle", type=Path, required=True, help="Trusted external runtime directory"
    )
    p.add_argument(
        "--manifest-sha256", help="SHA-256 supplied independently by the provider"
    )
    p.add_argument(
        "--reference",
        type=Path,
        required=True,
        help="Separate reference JSON with identity, document and result",
    )
    p.add_argument(
        "--game-library",
        type=Path,
        help="Use an existing verified CN libg.so instead of bundle/lib/libg.so",
    )
    p.add_argument("--worker", type=Path, default=OUT / "arm64-v8a/replay-worker")
    p.add_argument("--adb", type=Path, default=DEFAULT_ADB)
    p.add_argument("--serial", help="Only specify to run, otherwise local checks only")
    p.add_argument(
        "--trace",
        type=Path,
        help="Require full replay and live parity; write a new trace only after successful checks",
    )
    p.add_argument(
        "--reference-sha256", help="Independent reference pin; required in trace mode"
    )
    args = p.parse_args()
    report = {
        "identity": IDENTITY,
        "preflight": False,
        "referenceMatched": False,
        "executed": False,
    }
    if args.trace:
        report.update(mode="full", traceWritten=False, independentFramesMatched=False)
    try:
        game = source_file(args.bundle, GAME, args.game_library)
        if game.is_file():
            arm_elf(game)
            report["gameLibrary"] = {"path": str(game), "sha256": sha(game)}
            require(report["gameLibrary"]["sha256"] == GAME_HASH, "Wrong game library")
            report["gameLibrary"]["verified"] = True
        if args.worker.is_file():
            arm_elf(args.worker)
            report["worker"] = sha(args.worker)
        missing = [
            str(path)
            for path in (
                args.worker,
                args.bundle / PROVIDER,
                game,
                args.bundle / "manifest.json",
                args.bundle / "assets",
                args.reference,
            )
            if not path.exists()
        ]
        if not args.manifest_sha256:
            missing.append("--manifest-sha256")
        if args.trace and not args.reference_sha256:
            missing.append("--reference-sha256")
        if missing:
            report["missing"] = missing
            raise ValueError("Incomplete CN runtime or reference. No fallback.")
        files = inspect_bundle(args.bundle, args.manifest_sha256, args.game_library)
        raw = args.reference.read_bytes()
        if args.trace:
            require(not args.trace.exists(), "Trace destination already exists")
            require(
                hashlib.sha256(raw).hexdigest() == args.reference_sha256,
                "Reference hash mismatch",
            )
        doc, expected = reference(raw)
        if args.trace:
            import arm_trace
            from clash_sim import MAX_VISUAL_SAMPLES

            ticks, _, _ = arm_trace.plan(doc, expected["finalTick"], MAX_VISUAL_SAMPLES)
            reference_frames = json.loads(raw).get("frames")
            require(
                reference_frames is None
                or (
                    isinstance(reference_frames, list)
                    and all(isinstance(row, dict) for row in reference_frames)
                    and [row.get("tick") for row in reference_frames] == ticks
                ),
                "Independent reference ticks do not match capture plan",
            )
            report.update(
                plannedSamples=len(ticks),
                hasReferenceFrames=reference_frames is not None,
            )
        report.update(
            manifest=args.manifest_sha256,
            provider=files[PROVIDER],
            reference=hashlib.sha256(raw).hexdigest(),
            preflight=True,
        )
        if args.serial:
            with android_pool(
                args.adb,
                args.serial,
                args.worker,
                args.bundle,
                files,
                game_library=args.game_library,
                full=bool(args.trace),
            ) as pool:
                report.update(executed=True)
                if args.trace:
                    trace = arm_trace.capture(pool, doc, expected, reference_frames)
                    trace.update(
                        identity=IDENTITY,
                        provenance={
                            k: report[k]
                            for k in ("provider", "worker", "manifest", "reference")
                        },
                    )
                    encoded = (
                        json.dumps(
                            trace, allow_nan=False, separators=(",", ":")
                        ).encode()
                        + b"\n"
                    )
                    with args.trace.open("xb") as stream:
                        stream.write(encoded)
                    report.update(
                        traceWritten=True,
                        traceSha256=hashlib.sha256(encoded).hexdigest(),
                        samples=len(trace["frames"]),
                        score=trace["result"],
                        viewerFinalMatches=trace["viewerFinalMatches"],
                        independentFramesMatched=trace["independentFramesMatched"],
                    )
                else:
                    report.update(verify_runs(pool, doc, expected))
                report["referenceMatched"] = True
    except (
        KeyError,
        TypeError,
        RuntimeError,
        ValueError,
        IndexError,
        OSError,
        SimulationError,
        subprocess.SubprocessError,
    ) as error:
        report["error"] = str(error)
        print(json.dumps(report, indent=2))
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
