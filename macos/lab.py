"""Local A/B checks over a pinned, independent simulator. Python 3.9+, stdlib only."""

from pathlib import Path
import json, subprocess, hashlib, csv, time

ROOT = Path(__file__).resolve().parent
EXE = ROOT / "bin/mac-check"
CAT = json.loads(subprocess.check_output([EXE, "catalog"], timeout=8))
CAT["engine"] = "CoC-AI · 77a8bd8"
CAT["names"] = ["投掷者与天使", "双龙空军", "超级蓝胖与火球"]
CAT["hash"] = hashlib.sha256(EXE.read_bytes()).hexdigest()
CAT["lab"] = "PlaygroundMac/1"


def plan(army, side):
    a = CAT["armies"][army]
    rows = []

    def put(t, kind, idx, x, y, count=1):
        if side == "east":
            x = 49 - x
        if side == "north":
            x, y = y, x
        if side == "south":
            x, y = y, 49 - x
        rows.append((t, kind, idx, x, y, count))

    for i, (_, n) in enumerate(a["troops"]):
        put(round(i * 0.5, 1), "troop", i, 1, 20 + i, n)
    put(5, "siege", 0, 1, 24)
    for i in range(len(a["heroes"])):
        put(6 + i, "hero", i, 1, 21 + i * 2)
    j = 0
    for i, (_, n) in enumerate(a["spells"]):
        for k in range(n):
            put(11 + 3 * j, "spell", i, min(10 + j * 2, 30), 23 + j % 4)
            j += 1
    for i in range(len(a["heroes"])):
        put(15 + i * 2, "ability", i, 0, 0)
    return "\n".join(",".join(map(str, r)) for r in sorted(rows))


CAT["plans"] = [
    {side: plan(i, side) for side in ("west", "east", "north", "south")}
    for i in range(3)
]


def index(n, lim):
    if type(n) != int or not 0 <= n < lim:
        raise ValueError("索引超出可选范围")
    return n


def parse(text, army):
    if not isinstance(text, str) or len(text) > 24000:
        raise ValueError("方案过长或格式错误")
    a = CAT["armies"][army]
    events = []
    prev = -1
    remaining = [v[1] for v in a["troops"]]
    for i, r in enumerate(csv.reader(text.splitlines()), 1):
        if not r or (len(r) == 1 and not r[0].strip()):
            continue
        try:
            sec, kind, slot, x, y, n = [s.strip() for s in r]
            slot, x, y, n = map(int, (slot, x, y, n))
            t = float(sec) * 10
            if not (0 <= t < 1800 and abs(t - round(t)) < 1e-7 and round(t) >= prev):
                raise ValueError("时间必须递增或相同，0–179.9 秒，精度 0.1 秒")
            prev = round(t)
            index(x, 50)
            index(y, 50)
            xy = {"x": x + 0.5, "y": y + 0.5}
            if n < 1 or n > 100 or (kind != "troop" and n != 1):
                raise ValueError("检查数量")
            if kind in ("hero", "ability"):
                h = a["heroes"][index(slot, len(a["heroes"]))][0]
                act = (
                    {"DeployHero": dict(hero_id=h, **xy)}
                    if kind == "hero"
                    else {"ActivateHeroAbility": {"hero_id": h}}
                )
            elif kind == "spell":
                act = {
                    "CastSpell": dict(
                        spell_id=a["spells"][index(slot, len(a["spells"]))][0], **xy
                    )
                }
            elif kind == "troop":
                index(slot, len(remaining))
                if n > remaining[slot]:
                    raise ValueError("计划下兵数超过该槽的初始库存")
                remaining[slot] -= n
                act = {
                    "DeployTroopBatch": dict(
                        troop_id=a["troops"][slot][0], count=n, **xy
                    )
                }
            elif kind == "siege" and slot == 0:
                act = {"DeploySiege": xy}
            elif kind == "pop" and slot == 0:
                act = "PopSiegeMachine"
            else:
                raise ValueError("未知动作或槽位")
            events.append({"tick": prev, "action": act})
        except (ValueError, OverflowError) as e:
            raise ValueError("第 %d 行：%s" % (i, e)) from e
    if not 1 <= len(events) <= 300:
        raise ValueError("需要 1–300 个动作")
    return events


def run_case(layout, army, csv_plan, reps, hp=None):
    data = json.dumps(
        {"layout": layout, "army": army, "events": parse(csv_plan, army), "hp": hp},
        separators=(",", ":"),
    ).encode()
    hashes = []
    start = time.monotonic()
    for i in range(reps):
        run = subprocess.run(
            [EXE], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8
        )
        if run.returncode:
            raise ValueError(
                "请检查 18 本建筑种类、数量及布局："
                + run.stderr.decode(errors="replace")[:240]
            )
        hashes.append(hashlib.sha256(run.stdout).hexdigest())
        if not i:
            result = json.loads(run.stdout)
    result.update(
        ms=round((time.monotonic() - start) * 1000, 1),
        stable=len(set(hashes)) == 1,
        hashes=hashes,
    )
    return result


def compare(d, layout, hp=None):
    if not isinstance(d, dict):
        raise ValueError("需要 JSON 对象")
    a = index(d.get("army"), len(CAT["names"]))
    reps = d.get("reps", 3)
    if type(reps) != int or reps not in (2, 3, 5, 10):
        raise ValueError("重复次数应为 2、3、5 或 10")
    out = {
        "engine": CAT["engine"],
        "engine_sha256": CAT["hash"],
        "map_name": layout["name"],
        "army_name": CAT["armies"][a]["name"],
        "external_geometry_only": hp is None,
        "layout_sha256": hashlib.sha256(
            json.dumps(layout, sort_keys=True).encode()
        ).hexdigest(),
        "input": d,
    }
    for key in ["A", "B"]:
        try:
            out[key] = run_case(layout, a, d.get(key), reps, hp)
            if hp is not None and not out[key].get("hp_applied"):
                raise ValueError("本机计算程序未应用发行版 HP，请先重新编译")
        except ValueError as e:
            raise ValueError(key + " · " + str(e)) from e
    return out
