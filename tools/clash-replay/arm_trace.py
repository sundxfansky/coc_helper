"""Compare full replay and live session observations via the public clash_sim.h ABI.

No game code, model or fixture is selected here. Times/units are those of the
project's worker protocol. A self-consistency check is not a vendor reference.
"""

import hashlib
import json
import math
import sys
from pathlib import Path

from arm_score import check_score, require
from clash_sim import MAX_LIVE_BYTES, MAX_LIVE_COMMANDS, MAX_TICKS, encode_document

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "village-viewer"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "share-link-resolver"))
from attack_plan import SIEGE_RELEASE, TICK_MS, TILE_UNITS
from local_replay import full_snapshots
from replay_view import (
    checked_actor_visuals,
    checked_actors,
    checked_exits,
    score_frames,
)


def fingerprint(obj):
    raw = json.dumps(
        obj, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def plan(doc, end, capacity):
    """Keep every input boundary even when the regular grid must be thinned."""
    limit = doc.get("end_tick")
    require(
        type(limit) is int and type(end) is int and 0 < end <= limit <= MAX_TICKS,
        "Invalid replay interval",
    )
    groups = {}
    previous = 0
    for command in doc["cmd"]:
        require(
            isinstance(command, dict) and type(command.get("ct")) is int,
            "Invalid command",
        )
        body = command.get("c")
        require(isinstance(body, dict), "Invalid command body")
        clock = body if command["ct"] == SIEGE_RELEASE else body.get("base")
        tick = clock.get("t") if isinstance(clock, dict) else None
        require(
            type(tick) is int and previous <= tick < end,
            "Command out of order or outside the observed fight",
        )
        groups.setdefault(tick, []).append(command)
        previous = tick
    for commands in groups.values():
        require(
            len(commands) <= MAX_LIVE_COMMANDS
            and len(encode_document({"cmd": commands})) <= MAX_LIVE_BYTES,
            "Too many orders at one tick",
        )
    points = {0, end, *groups, *(t + 1 for t in groups)}
    require(
        len(points) <= capacity, "Not enough worker samples for all command boundaries"
    )
    stride = max(8, math.ceil(end / (capacity - len(points) + 1)))
    ticks = sorted(points.union(range(0, end, stride)))
    buildings = doc["level"].get("buildings")
    require(isinstance(buildings, list) and buildings, "Missing layout")
    placed = {}
    for b in buildings:
        require(isinstance(b, dict), "Malformed building")
        key, data, index = b.get("id"), b.get("data"), b.get("lvl", 0)
        require(
            all(type(v) is int for v in (key, data, index))
            and min(key, data) > 0
            and index >= 0
            and key not in placed,
            "Invalid or duplicate building",
        )
        placed[key] = (key, data, index)
    return ticks, groups, placed


def clean(result):
    require(
        result.get("status") == 0
        and result.get("nativeCN", True) is True
        and result.get("native", True) is True
        and "modelReport" not in result,
        "Not a full worker reply",
    )
    return check_score(result)


def finish(result, expected, n):
    require(
        clean(result) == expected and result.get("scoreFinalized") is True,
        "Finalized score mismatch",
    )
    require(
        type(result.get("commandCount")) is int
        and result["commandCount"] == n
        and type(result.get("pendingCommands")) is int
        and result["pendingCommands"] == 0,
        "Unaccounted commands",
    )


def observations(frames, actors, visuals, ticks, placed):
    # Worker builds expose HP as decimals for buildings, hundredths for actors.
    checked_actors(actors, ticks, True)
    checked_actor_visuals(visuals, actors)
    result = []
    for (tick, health), (_, units), (_, info) in zip(
        full_snapshots({"frames": frames}, ticks, placed), actors, visuals, strict=True
    ):
        for _, hp, maximum in health:
            require(
                type(hp) in (float, int)
                and type(maximum) in (float, int)
                and math.isfinite(maximum)
                and 0 <= hp <= maximum,
                "Invalid HP at tick " + str(tick),
            )
        for actor in units:
            hp, maximum = actor[4:]
            require(
                (hp == -1 and maximum == -1) or 0 <= hp <= maximum,
                f"Invalid actor HP at tick {tick}",
            )
        # Join by identity before sorting; actor vector order is not semantic.
        rows = sorted([*a, *b[1:]] for a, b in zip(units, info, strict=True))
        result.append({"tick": tick, "health": sorted(health), "actors": rows})
    return result


def compare(actual, expected, phase):
    require(
        isinstance(expected, dict) and expected.keys() == actual.keys(),
        f"{phase}: frame schema mismatch",
    )
    if actual != expected:
        for key in ("tick", "health", "actors"):
            if actual[key] != expected[key]:
                raise ValueError(f"{phase}: {key} differs at tick {expected['tick']}")


def play(session, ticks, groups, placed, batch, expected, count):
    scores = []
    receipts = []
    previous = 0
    for tick, want in zip(ticks, batch, strict=True):
        # LIVE queues at the *current* tick. Sample zero without a deployment.
        commands = groups.get(previous, []) if tick else []
        reply = session.live_step(tick, commands, actor_visuals=True)
        score = clean(reply)
        require(score["finalTick"] == tick, f"Live clock stopped before tick {tick}")
        if not tick:
            require(
                not score["stars"]
                and not score["destruction"]
                and not reply["commandCount"],
                "Nonempty initial state",
            )
        checked_exits(reply["actorExits"], tick)
        observed = observations(
            [reply["frame"]],
            [reply["actorFrame"]],
            [reply["actorVisualFrame"]],
            [tick],
            placed,
        )[0]
        compare(observed, want, "live vs batch")
        applied = reply["commandApplied"]
        require(
            isinstance(applied, list)
            and len(applied) == len(commands)
            and all(v is True or v is None for v in applied),
            f"Rejected command or missing receipt at tick {previous}",
        )
        if commands:
            receipts.append({"tick": previous, "applied": applied})
        scores.append([tick, score["stars"], score["destruction"]])
        previous = tick
    finish(reply, expected, count)
    return scores, receipts


def capture(pool, doc, expected, reference_frames=None):
    require(
        not pool.score_only and pool.live_available and pool.actor_visuals_available,
        "Need visual and live ABI",
    )
    end = expected["finalTick"]
    ticks, groups, placed = plan(doc, end, pool.visual_samples)
    count = len(doc["cmd"])
    before = pool.memory()[0]["pid"]
    native = pool.run(
        doc, ticks=ticks, actor_ticks=ticks, actor_visuals=True, actor_health=True
    )
    finish(native, expected, count)
    batch = observations(
        native["frames"],
        native["actorFrames"],
        native["actorVisualFrames"],
        ticks,
        placed,
    )
    exits = checked_exits(native["actorExits"], end)
    require(any(frame["actors"] for frame in batch), "No troop observations")
    initial = {obj: hp for obj, hp, _ in batch[0]["health"]}
    require(
        any(obj in initial and initial[obj] > hp for obj, hp, _ in batch[-1]["health"]),
        "No building damage observed",
    )
    # Independent process references are optional, but never infer a match
    # from two runs of the same provider or a matching terminal score.
    if reference_frames is not None:
        require(
            isinstance(reference_frames, list) and len(reference_frames) == len(batch),
            "Reference observations incomplete",
        )
        for actual, want in zip(batch, reference_frames, strict=True):
            compare(actual, want, "independent reference")
            require(actual == want, "Reference observation schema differs")
        require(
            fingerprint(batch) == fingerprint(reference_frames),
            "Independent frame types or values differ",
        )
    empty = {**doc, "cmd": []}
    control = pool.run(empty, ticks=[0, end])
    score = clean(control)
    require(
        control["scoreFinalized"] is True
        and not score["stars"]
        and not score["destruction"]
        and control["commandCount"] == 0,
        "No-action control changed score",
    )
    for t, health in full_snapshots(control, [0, end], placed):
        require(sorted(health) == batch[0]["health"], f"Control changed HP at tick {t}")
    with pool.session(empty) as session:
        first = play(session, ticks, groups, placed, batch, expected, count)
        reset = session.reset()
        require(
            clean(reset) == {"stars": 0, "destruction": 0, "finalTick": 0}
            and reset["commandCount"] == 0,
            "Reset leaked state",
        )
        second = play(session, ticks, groups, placed, batch, expected, count)
        require(first == second, "Score or command receipts changed after reset")
    require(before == pool.memory()[0]["pid"], "Worker changed during capture")
    # Keep the upstream visualization estimate separate from provider scores.
    # The CN rounding rule is not established by an international replay.
    viewer_scores = score_frames(placed, batch)
    return {
        "tickMs": TICK_MS,
        "tileUnits": TILE_UNITS,
        "scoreColumns": ["tick", "stars", "destruction"],
        "upstreamViewerEstimate": [
            [t, stars, percent] for t, percent, stars in viewer_scores
        ],
        "viewerFinalMatches": bool(
            viewer_scores
            and viewer_scores[-1][1:] == [expected["destruction"], expected["stars"]]
        ),
        "healthColumns": ["id", "hp", "maxHp"],
        "actorColumns": [
            "id",
            "dataId",
            "x",
            "y",
            "hpHundredths",
            "maxHpHundredths",
            "team",
            "level",
            "elevation",
            "angle",
            "targetId",
            "flags",
        ],
        "frames": batch,
        "actorExits": exits,
        "scores": first[0],
        "commands": first[1],
        "result": check_score(native),
        "noDeployment": score,
        "liveRuns": 2,
        "resetMatched": True,
        "framesSha256": fingerprint(batch),
        "independentFramesMatched": reference_frames is not None,
    }
