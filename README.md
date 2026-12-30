# COCHelper

**English** · [简体中文](docs/README.zh-CN.md) · [Français](docs/README.fr.md)

**[First deployment on a Linux VPS](#vps-quickstart)** · [Migrate a 1.0.5 or 1.0.6 installation](docs/docker-hub.md#stack-migration)

COCHelper lets you edit village layouts and test attacks offline on a Mac or your own Linux VPS. This branch targets the **international 19.32.21 Home Village**. The upstream documentation below describes a separate 19.32.4 reference build.

**Upgrading to 19.32.21**. Build `190032022` reports content version `19.32.20`. Use its database, sprites, x86-64 libraries and matching bridge together. Keep the 19.32.18 directories and back up your armies. The bundled `nathannt-apk-port` skill imports candidates without switching the running version. See the [local verification notes](macos/国际服19.32.21验证.md).

The native deployment bar shows the equipment worn by each hero. The Blizzard Axe starts with three charges. A confirmed activation reduces the counter. Spent items turn grey while passive items stay visible.

**[19.32.21 runtime on GHCR](https://github.com/users/sundxfansky/packages/container/coc_helper/1871357194)**. The full Compose stack handles game upgrades. The separate `compose.updater.yaml` only updates the app for a single game build. On Mac, [export the verified ZIP from the image](docs/docker-hub.md#mac-runtime).

| Mode | Start from the repository root | What you need |
| --- | --- | --- |
| [Offline preview](http://127.0.0.1:8788/?lang=en) | `python3 tools/village-viewer/preview.py` | Python 3.11+; no APK or Docker required |
| [Native battles](http://127.0.0.1:8795/?lang=en) | `./启动国际服原生战斗.command` | Prepared local game data, native runtime and Docker; [setup notes](macos/Docker国际服验证.md) |
| [Data mode](http://127.0.0.1:8796/?lang=en) | `./启动国际服数据版.command` | Local data; TH18 estimates are not native results |

Choose **Settings → Language → 简体中文 → Apply** to switch the viewer and both editors to Simplified Chinese. The browser remembers the selection. A `?lang=en`, `?lang=fr` or `?lang=zh-CN` URL overrides it for that page. Changing the language reloads the page; finish an active battle first.

After a native battle on 8795, open **Replay Studio** to scrub the timeline, compare two attacks or edit a copy of the orders. Use the 19.32.21 bridge from the verified package or rebuild it with NDK 28.2.13676358.

Open **Settings** in native or data mode to see the app and resource versions. COCHelper starts at `1.0.0` and increments the patch number for each new commit on the first-parent history of `master`. The resource version follows the official APK, currently `19.32.21`. The `/health` endpoint reports `appVersion`, `resourceVersion` and the Git `revision`.

The launchers check the app version, commit, resource build, Simplified Chinese, layout links and updated controls before reusing a server. The native launcher also checks the Replay Studio route and hero controls. If the port is in use, wait for startup to finish. For an outdated COCHelper server, save your work, press **Ctrl+C** in its original terminal and launch again. Refreshing a tab does not update the server.

**Live heroes on 8795.** Tap a portrait with a lightning bolt to use its ability. A living hero keeps a health bar after using the ability. For a greyed-out fallen hero, select [Revive](https://supercell.com/en/games/clashofclans/blog/release-notes/august-update-3/) and tap the pulsing portrait. The [Blizzard Axe](https://supercell.com/en/games/clashofclans/blog/news/fire-up-the-forge-its-time-for-the-craft-event/) has up to three uses. Its countdown includes the blizzard and the two seconds that follow.

<a id="vps-quickstart"></a>

## First deployment on a Linux VPS with automatic updates

Use [compose.all.yaml](compose.all.yaml) to install the viewer, game resources and updater. Docker pulls the public images from GHCR. You can skip cloning the repository, uploading an APK or ZIP and running `migrate` on a new server.

### 1. Check the server

Use a trusted Linux server that can run `linux/amd64`, with port 8795 free, `curl`, local Docker Engine and the [Compose plugin](https://docs.docker.com/compose/install/linux/) with `--wait` and [`!override`](https://docs.docker.com/reference/compose-file/merge/#replace-value). Run these commands as an administrator. Only the updater needs [control of the Docker daemon](https://docs.docker.com/engine/security/#docker-daemon-attack-surface).

```sh
docker version
docker compose version
docker compose ls -a
docker volume ls --filter name=cochelper
```

If you see a COCHelper project or volumes, [check the existing installation](docs/docker-hub.md#一份-compose-启动网站和自动更新) before proceeding. Keep the original files and volumes. Run only one updater per site.

### 2. Install on a new server

Paste the whole block into the VPS shell. It stops if the directory already exists. The first run downloads and verifies the game resources.

```sh
(
  set -eu
  mkdir -m 700 /opt/cochelper-all
  cd /opt/cochelper-all
  curl -fsSL https://raw.githubusercontent.com/sundxfansky/coc_helper/master/compose.all.yaml -o compose.yaml
  docker compose up -d --wait --wait-timeout 600
  docker compose ps -a
  curl --noproxy '*' -fsS http://127.0.0.1:8795/health
)
```

### 3. Verify and open the viewer

- `prepare` should show `Exited (0)` after importing resources. Both `viewer` and `updater` should be `healthy`.
- In `/health`, look for `"live": true` and `"engine": "libg"`. The fields `appVersion` and `resourceVersion` identify the installed versions.
- The viewer listens only on the VPS loopback address. For Lucky running on the same host with host networking, set the upstream to `http://127.0.0.1:8795` and enable HTTPS and access control. Keep port 8795 private.
- For direct access from your computer, replace `user@vps` in `ssh -N -L 127.0.0.1:18795:127.0.0.1:8795 user@vps`. Keep the tunnel open and [open the viewer](http://127.0.0.1:18795/?lang=en).

### Check updates and troubleshoot

```sh
cd /opt/cochelper-all
docker compose logs --tail 50 prepare viewer updater
docker compose run --rm --no-deps updater status
```

At startup and every ten minutes, `updater` checks GHCR’s `stack-stable` for the app, artwork, equipment icons, database, `libg.so` and the updater itself. It verifies resources in a separate volume, keeps saved armies, waits for battles and queues to clear and attempts a rollback on failure. A temporary container replaces the updater.

Keep `compose.yaml`, `compose.override.yaml` and `.cochelper-stack.json`. To start again, run `docker compose up -d --wait --wait-timeout 600` in `/opt/cochelper-all`. Avoid `down -v` to preserve your volumes. See [migration and recovery](docs/docker-hub.md#stack-migration).

## Use the two Docker images locally

Download [compose.hub.yaml](compose.hub.yaml) to an empty directory or use it from this branch. Docker Compose pulls the [public app and runtime images on GHCR](https://github.com/sundxfansky/coc_helper/pkgs/container/coc_helper) for `linux/amd64`. You can start without an account, a local APK or a ZIP.

```sh
docker compose -f compose.hub.yaml up -d --wait --wait-timeout 300
```

To reuse a verified `COCHelper-Runtime-19.32.21.zip`, place it next to the configuration and add `-f compose.zip.yaml` before `up` using the [ZIP overlay](compose.zip.yaml). The [publishing guide](docs/docker-hub.md) also covers locally loaded runtime images, mirrors and updates.

Open [the viewer](http://127.0.0.1:8795/?lang=en). If needed, set `export COCHELPER_PORT=18795` before starting. The importer exits after verifying the volume. The application mounts it read-only. Armies have a separate volume. Add `-f compose.dev.yaml` after the other Compose files in a source checkout to mount your local code. Refresh for web changes and restart the viewer for Python changes.

GitHub Actions publishes the program to GHCR after tests on `master`. The verified runtime has a separate tag and is reused across program updates. Docker Hub updates are paused. For a first migration from an offline VPS installation, use `python3 hub_vps.py migrate --repository ghcr.io/sundxfansky/coc_helper --use-installed-runtime` to keep the existing ZIP, volume and gateway.

For an existing site that only needs a [separate updater](docs/docker-hub.md#docker-容器自动更新), run `docker compose -f compose.updater.yaml up -d --build` from the existing Linux deployment directory after installing [the Compose file](compose.updater.yaml) and [the updater](tools/deploy/hub_vps.py). This separate container checks GHCR at startup and every ten minutes, waits for live battles and queues to clear, and preserves both data volumes. Switching versions briefly interrupts the viewer. Only enable this on a trusted host. The updater has Docker daemon access. Run one updater per site and stop any previous systemd watcher first.

### Sharing a Docker viewer

Each browser profile gets a guest identity on first visit. Tabs share the same guest. You can see your ID in **Settings**. Armies are private to the guest on the server volume. Layouts, drafts and the last ten battles under **My recent replays** stay in this browser. Export important files before clearing cookies or switching browsers. A new guest cannot access the previous guest’s saves. Old shared army files remain on disk for the operator to assign.

Two guests can fight live by default. Each guest can hold one place, either in battle or in the queue. The next guest starts automatically when a place opens. **Leave queue** cancels the request. Set `COCHELPER_LIVE_SLOTS` to 1–8 in the current `compose.hub.yaml` environment and recreate `viewer` to adjust capacity. One extra worker remains available for planned attacks and replays. Keep access controls at your reverse proxy. Guest cookies do not authenticate people. The personal Mac launchers keep their existing behavior.

## Private VPS deployment with Docker

The VPS runs the native 8795 viewer with both editors, planned and live attacks and replays. Use a trusted Linux x86-64 VPS with Docker Engine (28+ recommended), Compose with `up --wait`, an SSH account with Docker access and port 8795 free. Allow roughly 2 CPUs, 2 GiB of available memory and 4 GiB of free disk space.

1. Keep the private `COCHelper-VPS-19.32.21-amd64.tar` next to [部署到VPS.command](部署到VPS.command) on the Mac. Run `./部署到VPS.command user@vps 22` or double-click it. An SSH alias also works. The port is optional. Reconnecting with the same package skips the transfer. If you already have a tunnel, use `./部署到VPS.command --no-tunnel user@vps 22` to deploy and check the service without opening a second one.
2. Keep the terminal open and visit [the viewer](http://127.0.0.1:18795/?lang=en). Ctrl+C closes the tunnel and leaves the VPS running. Reconnect directly with `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18795:127.0.0.1:8795 user@vps`. The viewer has no login. Keep [port publishing](https://docs.docker.com/engine/network/port-publishing/) on loopback and use [SSH forwarding](https://man.openbsd.org/ssh.1#L).
3. On the VPS, run `docker compose ps -a`, `docker compose logs --tail 50` or `docker compose stop` in `~/COCHelper-VPS-19.32.21-amd64`. Expect `prepare` to exit successfully and `viewer` and `gateway` to stay healthy. Armies persist in `cochelper_armies`. Avoid `down -v` to keep the volumes. Layouts and caches are browser- and port-specific. Export your own layouts and replays separately.

To build the package, export the private runtime ZIP from the Mac panel below and leave it in the repository root. Run `python3 -B tools/deploy/pack_vps.py` on a Docker Compose machine capable of building linux/amd64 images. The first build downloads the base images and Python dependencies. Alternatively, with the source and ZIP on the VPS, run `docker compose build` followed by `docker compose up -d --wait`. For manual offline installation, unpack just the outer tar on the VPS and run `./start.sh` inside its folder. Keep the archive private and out of Git and registries.

## Look up a layout link

On 8795 or 8796, expand **Layout link**, paste an official `OpenLayout` URL, app link or ID and select **Look up**. Try `TH19:HV:AAAAVwAAAAH9ssxtQwLJs4UGBw1hyx6N`. **Export JSON** in this panel saves the source snapshot, not the generated levels. The link is an identifier, not a map. No login or game server is used.

The browser defaults to **Local library**. **GitHub samples · NathanNT** fetches only published examples by file key; it is not a general resolver. **Custom HTTPS service** requires a trusted service you have permission to use. Click **Fetch online** to send `GET <endpoint>?id=<URL-encoded layout ID>` without credentials or redirects. Use an endpoint without query parameters. It must allow CORS for the viewer origin, return a matching snapshot or coordinate JSON directly (2 MB, 12 s), or respond with 404. The local API still works offline. Successful downloads can be reopened locally; manually imported snapshots take priority over downloaded copies.

For a missing ID, **Add matching JSON** accepts a saved resolver record, a JCL with `source_resolution`, or a coordinate file (up to 2 MB). Successful imports are cached per browser and port. To share a snapshot across ports, put the exported file under `extracts/derived/layout-resolution-catalog/layouts/` without renaming it. The local `POST /api/layout-link` API accepts `{"link":"…"}` and an optional `snapshot` object. It returns a `document` on success or HTTP 404 with `status: unresolved` when coordinates are missing.

Coordinate format: `{"layoutId":"TH…","objects":[{"global_id":1000001,"x":20,"y":20}]}`. Use the exact ID and the top-left tile of each object on the 50×50 board (buildable tiles 3–46), including exactly one Town Hall. A matching ID does not prove the file came from the game.

**Screenshot drafts (beta, 8795 only).** If a valid link has no snapshot, use **Open in game** or open it on your phone. Capture a clear isometric edit view of the entire buildable area. Choose **Import screenshot · Beta** on the home page. Click the top, right and bottom corners of the 44×44 buildable diamond, excluding the outer rim. Check the grid and Town Hall level, then **Scan**. Lower thresholds allow more false matches. If needed, place the Town Hall by clicking the center of its footprint. Correct the draft in the editor or export editor JSON.

Matching uses local APK artwork. The screenshot stays in the browser and no game session is read. Occlusion, hidden traps, similar levels and animations can cause errors. Drafts are not saved to the link cache and are not official coordinates. `node tools/village-viewer/check-photo-layout.cjs` tests a viewer-rendered screenshot, not accuracy on game screenshots.

## Deploy on Apple Silicon

* On the configured Mac, open `一键部署.command` and choose **Transfer to another Mac → Export ZIP**. Keep `COCHelper-Runtime-19.32.21.zip` private. It excludes saved layouts, armies and replays. Export these separately.
* On the new Mac, get the matching checkout, Homebrew and Python 3.9+ (Apple Command Line Tools Python works). Put your trusted ZIP **unopened** next to `一键部署.command`, open the launcher and choose **Deploy on this Mac → Deploy now**. First setup may use the network to install Python 3.12, Docker CLI, Colima and Lima via Homebrew, install jsonschema via pip and initialize the VM. Existing runtime directories are never overwritten; use a fresh checkout if incomplete.
* Select **Open viewer** and keep Terminal open. Ctrl+C stops the panel and only the viewer it started. Logs are downloadable and saved under `.tools/deploy/logs/`. The ZIP carries a hash-pinned x86-64 bridge for 8795 without an NDK. Rebuilding and full Docker verification still require NDK 28.2.13676358.

## Update the international APK with Codex

The [project skill](.agents/skills/nathannt-apk-port/SKILL.md) is versioned with this repository. No ZIP or global installation is needed. Open the checkout in Codex, supply the local APK path and ask:

> Use `$nathannt-apk-port` to migrate the international APK I provided. Keep the previous version and verify data, artwork and native battle compatibility separately.

The repository does not include the APK, extracted assets, databases, Python environments or Docker runtime. Prepare the [local dependencies](.agents/skills/nathannt-apk-port/references/porting.md) first. A successful import alone does not establish native compatibility. See [AGENTS.md](AGENTS.md) for project conventions.

## Upstream reference · 19.32.4

<h1 align="center">
  <img src="tools/village-viewer/web/playground-logo.svg" width="56" height="56" align="absmiddle" alt="">
  Clash Battle Engine
</h1>

<p align="center">
  <picture>
    <source media="(max-width: 720px)" srcset="docs/images/clash-playground-attack-mobile.gif">
    <img src="docs/images/clash-playground-attack.gif" width="100%" alt="Clash Playground replaying a three-star RC Walk Root Riders attack on a Town Hall 17 village">
  </picture>
</p>

<p align="center">
  <a href="docs/media/clash-playground-v1-demo.gif"><strong>Full tour (GIF)</strong></a>
  · <a href="docs/media/clash-playground-v1-en.mp4" title="Full tour with sound, 1 min, 21 MB">1080p MP4</a>
  · <a href="#run-locally">Quick start</a>
  · <a href="#contributing">Contributing</a>
  · <a href="docs/README.fr.md">Français</a>
  · <a href="docs/README.zh-CN.md">简体中文</a>
</p>

Build a base in the **Clash Playground** [village editor](tools/village-viewer/README.md#build-and-test-a-village), test it with a live or planned attack, then watch the [animated replay](tools/village-viewer/README.md#battle-animations) to see where troops broke through. All three modes use the native game engine with the updated 19.32.4 bridge. [Builder Base](tools/village-viewer/README.md#builder-base) and [Clan Capital](tools/village-viewer/README.md#clan-capital) support is experimental.

## Run locally

### Offline preview

From the repository root, run the preview with Python 3.11 or later. On Windows, replace `python3` with `py -3`.

```sh
python3 tools/village-viewer/preview.py
```

With the server running, open [TH17 War #132 in isometric view](http://127.0.0.1:8788/?layout=th17-76f4e8ad7e7993e8) or [TH19 Defense #10 in top-down view](http://127.0.0.1:8788/?layout=th19-2f03efe41b696c5f&view=plan). Click a building to inspect it. Bookmark the page to return to the same village and view.

The [preview](tools/village-viewer/README.md#explore-the-villages) uses geometric markers for 15 Home Villages from TH7 to TH19. The [full demo](docs/media/clash-playground-v1-demo.gif) shows combat with optional local artwork.

### Editors and battles

1. Choose your [runtime](tools/village-viewer/README.md#start-the-full-application) and check the supported APK version. Use Docker with a local Android system archive on Linux or WSL2, or connect an offline Android x86-64 VM over ADB.
2. Follow the [engine quickstart](tools/clash-replay/README.md#first-combat) to build the bridge with Android NDK r30 and prepare the game database. The [reference battle](examples/reference-19.32.4/result.json) should give **3 stars, 100% destruction, final tick 1316** on three consecutive runs.
3. If the preview is running, stop it with `Ctrl+C` to free port 8788.

**Editors only.** With the database ready, run these commands in the same Python environment.

```sh
python3 -m pip install jsonschema==4.25.1
python3 tools/village-viewer/serve.py
```

**Editors and battles.** Use one of the Linux commands below or follow the [Windows instructions](tools/village-viewer/README.md#android-x86-64-vm). The Linux launcher installs `jsonschema` if needed.

```sh
# Linux x86-64 or WSL2 with Docker and a local Android userland archive
bash tools/village-viewer/run_linux.sh --resident-runtime /path/to/android-api34-x86_64.tar

# Run the worker in an offline Android x86-64 VM through ADB
bash tools/village-viewer/run_linux.sh --android-serial emulator-5554
```

Open [Clash Playground](http://127.0.0.1:8788/). The offline gallery includes [15 Home Villages](examples/villages/), 15 Builder Bases and 30 Clan Capital layouts across all nine districts. Filter by district and level to find a base. Builder Base and Clan Capital layouts were reconstructed from public images. Terrain, traps, walls and building levels are estimates. Game assets and extracted tables stay on your machine.

## Simulation and replays

For the Home Village, the worker loads the native combat engine once and advances each battle tick by tick. Live and scheduled attacks share the same simulation code. Export a completed attack to inspect the village and replay its commands. The Python and C interfaces also support headless batch runs, stepping and optional state capture for strategy search and reinforcement learning. [Resident engine guide](tools/clash-replay/README.md)

This checkout contains the bridge sources and worker executable. The full runtime uses a locally supplied `libclash_sim.so`, `libg.so`, Android libraries and matching game data.

[Run a catalog layout through the API and open its replay](docs/catalog-replay.md). See the [reproducible benchmarks](docs/performance.md) for cold start, warm latency, throughput and worker memory.

<details>
<summary>Internal projects and history</summary>

| Project | Role |
| --- | --- |
| Clash Layout DB | Our catalog holds about 5,000 layouts, organized by Town Hall level and base type. It supplied the [15 Home Village layouts](examples/villages/) bundled with Clash Playground. |
| Clash Layout Resolver | This internal tool uses a signed-in game session to retrieve layouts from share links. The connected resolver is separate from the simulator. This repository includes only the [offline tools for processing saved layouts](tools/share-link-resolver/). |
| Visual Layout Resolver | We use computer vision to reconstruct villages from screenshots without connecting to the game. This is how we built the [15 Builder Base and 30 Clan Capital layouts](tools/village-viewer/web/public-plans.json). |
| Attack strategy scripts | Our scripts run only in offline simulations. We’re developing strategies for about 80 army compositions to test troop placement and spell timing. Watch RC Walk Root Riders at Town Hall 17 in [isometric view](docs/images/clash-playground-attack.gif) or [top-down view](docs/images/clash-playground-top-down.png). |
| Clash of Clans | Our research project documents combat mechanics, file formats and game assets. We keep reference data for each client version we study. |
| Clash RL | We train a reinforcement learning model on simulated battles to explore AI-assisted coaching. The full training pipeline and model weights remain private. |

We started with a deterministic C++ simulator. Each new unit or defense added rules to reimplement and validate, and small timing differences could change the result of an attack. The C++ engine, viewer and screenshot are available in the [archive branch](https://github.com/NathanNT/clash-battle-engine/tree/archive).

</details>

## Contributing

We welcome bug reports, translations, documentation fixes and improvements to the simulator or Playground.

1. **Report a bug or suggest a feature.** Check [existing issues](https://github.com/NathanNT/clash-battle-engine/issues) or [open a new one](https://github.com/NathanNT/clash-battle-engine/issues/new). For a bug, include your OS, the mode you used, steps to reproduce it and the expected and actual results.
2. **Propose a change.** [Fork the repository](https://github.com/NathanNT/clash-battle-engine/fork), create a branch in your fork and push your changes there. On GitHub, choose **Compare & pull request** and set the target to `NathanNT/clash-battle-engine:main`. Explain the change and link any related issue.
3. **Explain how you checked it.** For documentation, check the links in the languages you edited. For code, run the relevant [Playground tests](tools/village-viewer/README.md#test) or [reference battle](tools/clash-replay/README.md#first-combat) and mention anything you couldn't test.

Keep APKs, proprietary game libraries, extracted assets and personal data out of issues and pull requests. A small example using a [bundled village](examples/villages/) is ideal for reporting a battle discrepancy.

---

This material is unofficial and is not endorsed by Supercell. For more information, see [Supercell’s Fan Content Policy](https://supercell.com/en/fan-content-policy/).

[Full disclaimer](DISCLAIMER.md) · [MIT license for original code](LICENSE)
