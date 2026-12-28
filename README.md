# COCHelper

**English** · [简体中文](docs/README.zh-CN.md) · [Français](docs/README.fr.md)

COCHelper lets you edit village layouts and test attacks offline on a Mac or your own Linux VPS. This branch targets the **international 19.32.18 Home Village**. The upstream documentation below describes a separate 19.32.4 reference build.

| Mode | Start from the repository root | What you need |
| --- | --- | --- |
| [Offline preview](http://127.0.0.1:8788/?lang=en) | `python3 tools/village-viewer/preview.py` | Python 3.11+; no APK or Docker required |
| [Native battles](http://127.0.0.1:8795/?lang=en) | `./启动国际服原生战斗.command` | Prepared local game data, native runtime and Docker; [setup notes](macos/Docker国际服验证.md) |
| [Data mode](http://127.0.0.1:8796/?lang=en) | `./启动国际服数据版.command` | Local data; TH18 estimates are not native results |

Choose **Settings → Language → 简体中文 → Apply** to switch the viewer and both editors to Simplified Chinese. The browser remembers the selection. A `?lang=en`, `?lang=fr` or `?lang=zh-CN` URL overrides it for that page. Changing the language reloads the page; finish an active battle first.

The launchers reuse a running server only if its game build matches and it supports both Simplified Chinese and layout links. If the port is in use, wait for startup to finish. For an outdated COCHelper server, save your work, press **Ctrl+C** in its original terminal and launch again. Refreshing a tab does not update the server.

## Use the two Docker images locally

Download [compose.hub.yaml](compose.hub.yaml) and [compose.zip.yaml](compose.zip.yaml) to the directory containing your verified `COCHelper-Runtime-19.32.18.zip`. The public [program image](https://hub.docker.com/r/dddddongyang/cochelper) can be pulled without signing in. Docker must support `linux/amd64`.

```sh
export COCHELPER_REPOSITORY=dddddongyang/cochelper
docker compose -f compose.hub.yaml -f compose.zip.yaml up -d --wait --wait-timeout 300
```

Already have the runtime image from the offline package? Run `docker load -i runtime-19.32.18-40f9ae7c7bb4.tar.gz`, set `export COCHELPER_RUNTIME_REPOSITORY=local/cochelper COCHELPER_RUNTIME_PULL_POLICY=never` and omit `-f compose.zip.yaml`. You can also omit the ZIP overlay when your registry provides the matching runtime tag. Authenticate with `docker login` for private images. See the [publishing guide](docs/docker-hub.md).

Open [the viewer](http://127.0.0.1:8795/?lang=en). If needed, set `export COCHELPER_PORT=18795` before starting. The importer exits after verifying the volume. The application mounts it read-only. Armies have a separate volume. Add `-f compose.dev.yaml` after the other Compose files in a source checkout to mount your local code. Refresh for web changes and restart the viewer for Python changes.

With the repository and token configured, pushes to `master` test and publish only the program. Distribute third-party runtime files only with appropriate permission. Existing VPS installations can use `hub_vps.py migrate --repository dddddongyang/cochelper --use-installed-runtime` to keep their verified ZIP, resource volume and gateway.

## Private VPS deployment with Docker

The VPS runs the native 8795 viewer with both editors, planned and live attacks and replays. Use a trusted Linux x86-64 VPS with Docker Engine (28+ recommended), Compose with `up --wait`, an SSH account with Docker access and port 8795 free. Allow roughly 2 CPUs, 2 GiB of available memory and 4 GiB of free disk space.

1. Keep the private `COCHelper-VPS-19.32.18-amd64.tar` next to [部署到VPS.command](部署到VPS.command) on the Mac. Run `./部署到VPS.command user@vps 22` or double-click it. An SSH alias also works. The port is optional. The first upload is about 861 MiB. Reconnecting with the same package skips the transfer. If you already have a tunnel, use `./部署到VPS.command --no-tunnel user@vps 22` to deploy and check the service without opening a second one.
2. Keep the terminal open and visit [the viewer](http://127.0.0.1:18795/?lang=en). Ctrl+C closes the tunnel and leaves the VPS running. Reconnect directly with `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18795:127.0.0.1:8795 user@vps`. The viewer has no login. Keep [port publishing](https://docs.docker.com/engine/network/port-publishing/) on loopback and use [SSH forwarding](https://man.openbsd.org/ssh.1#L).
3. On the VPS, run `docker compose ps -a`, `docker compose logs --tail 50` or `docker compose stop` in `~/COCHelper-VPS-19.32.18-amd64`. Expect `prepare` to exit successfully and `viewer` and `gateway` to stay healthy. Armies persist in `cochelper_armies`. Avoid `down -v` to keep the volumes. Layouts and caches are browser- and port-specific. Export your own layouts and replays separately.

To build the package, export the private runtime ZIP from the Mac panel below and leave it in the repository root. Run `python3 -B tools/deploy/pack_vps.py` on a Docker Compose machine capable of building linux/amd64 images. The first build downloads the base images and Python dependencies. Alternatively, with the source and ZIP on the VPS, run `docker compose build` followed by `docker compose up -d --wait`. For manual offline installation, unpack just the outer tar on the VPS and run `./start.sh` inside its folder. Keep the archive private and out of Git and registries.

## Look up a layout link

On 8795 or 8796, expand **Layout link**, paste an official `OpenLayout` URL, app link or ID and select **Look up**. Try `TH19:HV:AAAAVwAAAAH9ssxtQwLJs4UGBw1hyx6N`. **Export JSON** in this panel saves the source snapshot, not the generated levels. The link is an identifier, not a map. No login or game server is used.

The browser defaults to **Local library**. **GitHub samples · NathanNT** fetches only published examples by file key; it is not a general resolver. **Custom HTTPS service** requires a trusted service you have permission to use. Click **Fetch online** to send `GET <endpoint>?id=<URL-encoded layout ID>` without credentials or redirects. Use an endpoint without query parameters. It must allow CORS for the viewer origin, return a matching snapshot or coordinate JSON directly (2 MB, 12 s), or respond with 404. The local API still works offline. Successful downloads can be reopened locally; manually imported snapshots take priority over downloaded copies.

For a missing ID, **Add matching JSON** accepts a saved resolver record, a JCL with `source_resolution`, or a coordinate file (up to 2 MB). Successful imports are cached per browser and port. To share a snapshot across ports, put the exported file under `extracts/derived/layout-resolution-catalog/layouts/` without renaming it. The local `POST /api/layout-link` API accepts `{"link":"…"}` and an optional `snapshot` object. It returns a `document` on success or HTTP 404 with `status: unresolved` when coordinates are missing.

Coordinate format: `{"layoutId":"TH…","objects":[{"global_id":1000001,"x":20,"y":20}]}`. Use the exact ID and the top-left tile of each object on the 50×50 board (buildable tiles 3–46), including exactly one Town Hall. A matching ID does not prove the file came from the game.

**Screenshot drafts (beta, 8795 only).** If a valid link has no snapshot, use **Open in game** or open it on your phone. Capture a clear isometric edit view of the entire buildable area. Choose **Import screenshot · Beta** on the home page. Click the top, right and bottom corners of the 44×44 buildable diamond, excluding the outer rim. Check the grid and Town Hall level, then **Scan**. Lower thresholds allow more false matches. If needed, place the Town Hall by clicking the center of its footprint. Correct the draft in the editor or export editor JSON.

Matching uses local APK artwork. The screenshot stays in the browser and no game session is read. Occlusion, hidden traps, similar levels and animations can cause errors. Drafts are not saved to the link cache and are not official coordinates. `node tools/village-viewer/check-photo-layout.cjs` tests a viewer-rendered screenshot, not accuracy on game screenshots.

## Deploy on Apple Silicon

* On the configured Mac, open `一键部署.command` and choose **Transfer to another Mac → Export ZIP**. Keep `COCHelper-Runtime-19.32.18.zip` private. It excludes saved layouts, armies and replays. Export these separately.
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
  · <a href="docs/README.zh-CN.md">简体中文</a>
  · <a href="docs/README.fr.md">Français</a>
</p>

Build a base in the **Clash Playground** [village editor](tools/village-viewer/README.md#build-and-test-a-village), test it with a live or planned attack, then watch the [animated replay](tools/village-viewer/README.md#battle-animations) to see where troops broke through. All three modes use the native game engine with the updated 19.32.4 bridge. [Builder Base](tools/village-viewer/README.md#builder-base) and [Clan Capital](tools/village-viewer/README.md#clan-capital) support is experimental.

## Run locally

### Offline preview

Use the [preview](tools/village-viewer/README.md#explore-the-villages) to explore the 15 bundled Home Village layouts from Town Hall 7 through 19. It only requires Python 3.11 or later.

```sh
python3 tools/village-viewer/preview.py
```

### Editors and battles

Follow the [full app setup](tools/village-viewer/README.md#start-the-full-application) for Linux or Windows. Once the local game database is ready, you can start the editors, Builder Base and Clan Capital with `python3 tools/village-viewer/serve.py`.

To simulate a battle, follow the [engine quickstart](tools/clash-replay/README.md#first-combat). It uses the supported APK and Android NDK r30 to compile the bridge locally and verify a reference combat. Start the interface with the prepared runtime.

```sh
# Linux x86-64 or WSL2 with Docker and a local Android userland archive
bash tools/village-viewer/run_linux.sh --resident-runtime /path/to/android-api34-x86_64.tar

# Run the worker in an offline Android x86-64 VM through ADB
bash tools/village-viewer/run_linux.sh --android-serial emulator-5554
```

Open [Clash Playground](http://127.0.0.1:8788/). The offline gallery includes [15 Home Villages](examples/villages/), 15 Builder Bases and 30 Clan Capital layouts across all nine districts. Filter by district and level to find a base. Builder Base and Clan Capital layouts were reconstructed from public images. Terrain, traps, walls and building levels are estimates. The demo uses optional local artwork. Game assets and extracted tables stay on your machine.

## Simulation and replays

For the Home Village, the worker loads the native combat engine once and advances each battle tick by tick. Live and scheduled attacks share the same simulation code. Export a completed attack to inspect the village and replay its commands. The Python and C interfaces also support headless batch runs, stepping and optional state capture for strategy search and reinforcement learning. [Resident engine guide](tools/clash-replay/README.md)

This checkout contains the bridge sources and worker executable. The full runtime uses a locally supplied `libclash_sim.so`, `libg.so`, Android libraries and matching game data.

[Run a catalog layout through the API and open its replay](docs/catalog-replay.md). See the [reproducible benchmarks](docs/performance.md) for cold start, warm latency, throughput and worker memory.

<details>
<summary>Internal projects and history</summary>

| Project | Role |
| --- | --- |
| Clash Layout DB | Our catalog holds about 5,000 village layouts, organized by Town Hall level and base type. The 15 villages in Clash Playground come from this collection. |
| Clash Layout Resolver | Converts a share link into a structured layout. It can also export the opponent’s village as the game loads it for a multiplayer attack, including the actual building positions and levels. |
| Attack strategy scripts | We’re developing attack scripts for about 80 army compositions. Each strategy chooses where to deploy troops and when to cast spells. See the RC Walk Root Riders script in action at Town Hall 17 in [isometric view](docs/images/clash-playground-attack.gif) or [top-down view](docs/images/clash-playground-top-down.png). |
| Clash of Clans | Our research project documents combat mechanics, file formats and game assets. We keep reference data for each client version we study. |
| Clash RL | A reinforcement learning model plays attacks on the engine and uses battle outcomes to learn which actions to take. We plan to release the model. |

We started with a deterministic C++ simulator. Each new unit or defense added rules to reimplement and validate, and small timing differences could change the result of an attack. The C++ engine, viewer and screenshot are available in the [archive branch](https://github.com/NathanNT/clash-battle-engine/tree/archive).

</details>

The original code is [MIT licensed](LICENSE). Clash Playground, the video and the screenshots are unofficial fan content. [Supercell Fan Content Policy](https://supercell.com/en/fan-content-policy/)
