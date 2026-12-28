# Resident simulation library

[EN](README.md) · [FR](README.fr.md) · [简体中文](README.zh-CN.md)

The bridge runs the pinned Clash of Clans 19.32.4 Android x86-64 combat
library in local resident workers. Each worker loads its tables once and
holds one battle context at a time. The web application and Python clients
use the same workers.

For this Mac checkout, [the separate 19.32.18 Android x86-64 adapter](../../macos/Docker国际服验证.md) runs Home Village tests with `./检查国际服Docker.command`. The default bundle below still targets 19.32.4.

## First combat

Use Python 3.11 or later, Android NDK r30 and the
[supported universal APK](../village-viewer/README.md#start-the-full-application).
For Linux x86-64 or WSL2, supply the local Android userland archive and
start Docker. See [how to export the userland](../village-viewer/README.md#linux-x86-64-or-wsl2).

```sh
python3 -B tools/clash-replay/verify_reference.py \
  --apk /path/to/Clash.apk --ndk /path/to/android-ndk-r30 \
  --resident-runtime /path/to/android-api34-x86_64.tar
```

For an offline Android x86-64 VM, use `--android-serial emulator-5554`
instead of `--resident-runtime`. On Windows, run the command with
`py -3` and Windows paths. Set `--adb /path/to/adb` if needed.

The first run compiles the worker and bridge and prepares the game tables
from the APK. It stores the binaries under `.tools/game-runtime/` and
checks the reference combat three times, plus a no-deployment control.
To upgrade an existing runtime, stop the server and repeat the command with `--ndk`. This rebuilds the worker and bridge while keeping the local tables. Without `--ndk`, the launcher reuses the prepared files.

## TH19 building variants

For the default Home Village layout (slot `0`), the Town Hall entry in
`level.buildings` uses `"lvl": 18` and `"building_variant": {"0": 119000001}`
for the Archer Town Hall. The native loader expects a per-layout object.
A bare numeric ID is ignored. Preserve the layout keys in recorded replays.

The defender must also qualify for the variant. For a synthetic replay, include
a level 17 Laboratory (`data: 1000007`, `lvl: 16`) in the village and level 15
Archers (`{"id": 4000001, "cnt": 14}`) in `defender.unit_upgrades`.
An eligible attacker entering range triggers the native spawn.

Rebuild cached bridges with the first command above, including both `--apk`
and `--ndk`. It now checks a TH19 replay with and without the variant.
To repeat this check on a prepared runtime, pass `--check-variants` to
`verify_reference.py` with your usual runtime arguments.

## Builder Base and Clan Capital

Start with `simulate` in [native_trial.py](../village-viewer/native_trial.py) for the board, army and orders. [replay_document.c](replay_document.c) loads that state into the engine. Compatible workers advertise `districtReplayVersion: 1`.

To test the 45 catalog layouts after setup, set `CLASH_TRIAL_RUNTIME` to the Android userland archive path on Linux or `CLASH_TRIAL_SERIAL` to the offline Android VM serial. Then run `python3 -B -m unittest discover -s tools/village-viewer -p test_native_trial.py`.

## Local runtime

The checkout ships the worker executable in [`bin/android-x86_64/`](bin/android-x86_64/).
Place a matching local copy of `libclash_sim.so` in the same directory.
The [Playground launcher](../village-viewer/README.md#start-the-full-application)
uses that bridge and the pinned universal APK to prepare the runtime and game tables.

```sh
python3 tools/clash-replay/prepare_game.py --apk /path/to/Clash.apk
python3 tools/clash-replay/verify_reference.py --android-serial emulator-5554
```

For Linux, use the local Android userland archive described in the launcher guide.

```sh
python3 tools/clash-replay/verify_reference.py --resident-runtime /path/to/android-api34-x86_64.tar
```

The previous RL archives are also supported.

- A bundled `rootfs.tar` provides the Android x86-64 Bionic linker and system
  libraries, the matching game library at
  `/data/local/tmp/clash-bundle/lib/libg.so`, its native dependencies
  alongside it and the battle tables under
  `/data/local/tmp/clash-bundle/assets/`.
- `workspace.tar.gz` supplies files with these paths relative to its root.
  The launcher restores the allowlisted data entries from the archive.

| Path | Contents |
| --- | --- |
| `extracts/derived/game-data-19.32.4/game_database/` and `release.json` | Game entities and build metadata. |
| `extracts/derived/game-data-19.32.4/decoded/` | Decoded game tables used by the viewer’s configuration and progression tools. |
| `extracts/derived/offline-replay-19.32.4/th19-yeti9-local.json` | Same-build native template for constructing attacks. |
| `extracts/derived/layout-resolution-catalog/layouts/` | Resolved villages for the catalog. Optional if you import individual layouts. |
| `extracts/derived/clash-layout-db/data/` | Optional catalog metadata. |
| `extracts/derived/village-viewer/compositions/` | Optional saved compositions. |

Use the 19.32.4 x86-64 library and matching content. When supplied a
prepared bundle, Docker uses its worker and bridge. With legacy archives
and bundles, Docker can use a compatible worker and bridge from the checkout.
Use a bundle built from this checkout for all current features.
The Python process and containers can operate offline once the local assets
and Python package are installed.

## Verify the archived runtime

```sh
python3 -B tools/clash-replay/verify_reference.py --resident-runtime /path/to/rootfs.tar
```

The command runs the checked-in native replay three times on a resident worker
and checks its stars, destruction and final tick against the recorded result.
It also runs the scenario with deployments removed and checks the score.

## Python

Add `tools/clash-replay/` to your Python import path. The runtime command
loads a Bionic environment or runs the supplied image with Docker.

```python
import json
from pathlib import Path

from clash_sim import ReplayPool
from linux_runtime import linux_worker_command

command = linux_worker_command(archive=Path("/path/to/rootfs.tar"))
document = json.loads(Path("examples/reference-19.32.4/attack.json").read_bytes())
first_tick = document["cmd"][0]["c"]["base"]["t"]

with ReplayPool(2, worker_command=command) as pool:
    score = pool.run(document)
    batch = pool.run_many([document, {**document, "cmd": []}])
    with pool.session({**document, "cmd": []}) as battle:
        battle.live_step(first_tick, buildings=False, actors=False)
        observation = battle.live_step(first_tick + 1, document["cmd"], actor_health=True)
        battle.reset()
```

`run` and `run_many` accept a native document or its UTF-8 bytes.
`ticks` and `actor_ticks` independently sample buildings and actors at
absolute ticks. Each accepts up to 512 sorted, unique ticks.
`actor_health`, `projectiles`, `spells` and `defenses` add optional
observations when supported by the worker.

A session leases one worker. `step_to` advances the session and can deploy
a camp troop. `live_step` queues native commands at the current tick and
advances toward the requested tick. `commandApplied` reports the observed
status of a single command. `null` indicates an immediate confirmation
was unavailable. Use `recalls=True` to observe Recall groups with a compatible worker.

One tick is 16 ms. Coordinates use 512 native units per tile.
Omit visual observations to measure score-only speed. A reset reloads the
scenario into the same worker while keeping its game tables in memory.
`pool.memory()` reports worker RSS and CPU time.

## Build the bridge

Android NDK r30 builds both released binaries from the checked-in sources.

```sh
python3 -B tools/clash-replay/clash_sim.py \
  --worker-dir tools/clash-replay/bin/android-x86_64 --ndk /path/to/android-ndk-r30
```

The C entry points are declared in [`clash_sim.h`](clash_sim.h). Call
`clash_initialize` with the game library and data paths. Use `clash_run`
for a whole replay, or `clash_load`, `clash_live_step`, `clash_state` and
`clash_close` to drive a session. Use the corresponding release functions
for observation buffers.

The earlier ARM64 client-assisted reference runner remains available with
its own build profile in [`build.ps1`](build.ps1) and
[`inspect_document.py`](inspect_document.py).

## ARM64 protocol worker (local port; no APK required)

```sh
python3 -B tools/clash-replay/clash_sim.py --worker-dir .tools/worker-arm64 \
    --abi arm64-v8a --ndk "$NDK"
```

This builds only the Android ARM64 executable. It does **not** build a CN battle engine or change the pinned `--bundle` path. `replay-worker --probe` on Android checks for a trusted external ARM64 `libclash_sim.so` implementing the public [C API](clash_sim.h) beside the worker or in its `lib/` directory. The probe loads the provider but does not call its initialization function. Do not use an APK's `libg.so` as this provider. Exit 2 means the provider is absent or incompatible. Even a complete symbol set does not verify provider behavior or a game version.

To exercise the protocol on a clean offline arm64-v8a AVD named `WorkerOnly35`, run `python3 -B tools/clash-replay/tests/check_arm_worker.py --ndk "$NDK" --adb "$ADB" --serial "$SERIAL"`. Its temporary test library rejects every simulation with status 501 and is never distributed with the worker. No game installation or account is used.

### CN 19.100.1 input preparation (not a combat provider)

`python3 -B tools/clash-replay/prepare_cn_runtime.py --apk "$APK" --output .tools/cn-inputs/191000001`
prepares a fresh local input directory, with a separate exact CN effect-index check.
It does not provide a worker adapter. See [the comparison and load tests](../../macos/ARM64独立验收.md).

### ARM64 result-only mode

`replay-worker --score-only --probe` checks just `clash_initialize` and `clash_run`.
`replay-worker --score-only <library> <assets>` initializes the external provider once.
The worker advertises `scoreOnly: true` and accepts `INFO`, `RUN <bytes> 0` followed
by the exact document bytes, and `QUIT`. It never forwards live or visual requests.
`ReplayPool(1, worker_command=...)` supports this subset via `run` and `run_many`.
The existing x86-64 worker does not use this path.

[arm_score.py](arm_score.py) checks a pinned CN runtime and a separate reference locally;
only `--serial` requests an execution. No game application is started. A passing preflight
is not a verified simulation. The separate CoC-AI control uses an explicit test marker
and cannot serve as a CN runtime. See [setup, checks and limitations](../../macos/ARM64独立验收.md).

For an optional Android application-context test, [check_android_host.py](tests/check_android_host.py)
uses a temporary, permission-free instrumentation package on the dedicated offline test AVD.
It does not install the game. It measures library loading, not combat. The separate
[offline export check](tests/check_score_exports.py) looks for the project's two public score
names only. The stock library is not expected to implement the project's wrapper API.

## Benchmark and training example

Once the launcher has restored the matching data, run the benchmark or learning example.

```sh
python3 -B tools/clash-replay/benchmark.py --resident-runtime /path/to/rootfs.tar --workers 1 2 4
python3 -B tools/clash-replay/rl_example.py --resident-runtime /path/to/rootfs.tar
```

The benchmark checks repeat results while collecting cold setup time,
resident p50/p95/p99 latency, parallel throughput and memory.
See the [published measurements](../../docs/performance.md) for the command
with a separately prepared bundle and Android userland archive.
The [training example](rl_example.py) runs two native environments and
computes a reward from building health and stars.

### CN full trace verification (no client, no model fallback)

Use `arm_score.py --trace NEW_FILE --reference-sha256 PIN` in addition to the
trusted runtime and reference options. This requests the full visual/live worker
ABI, not the score-only protocol. Without `--serial` it is a local preflight only.
With a serial, the verifier compares sampled building and actor frames in a batch
run and two live runs separated by reset. An independent score match is not a
frame match; the latter requires separate expected frames in the pinned input.
[Procedure and current evidence](../../macos/ARM64独立验收.md#原生路径的整局与分步核对).
