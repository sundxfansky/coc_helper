# COCHelper · 本机入口

**主入口：双击 [启动国际服原生战斗.command](启动国际服原生战斗.command)**。访问 [127.0.0.1:8795](http://127.0.0.1:8795/)，首次启动请等待 Docker 和回放自检通过。国际服 19.32.18，支持主村庄实时下兵、计划攻击、回放、建筑与兵种动画。不要与旧目录的 8794 页面混用。浏览器存储按端口隔离，旧页面保存的阵型或回放请先导出 JSON，再在新页面导入。

| 其他入口 | 作用 |
| --- | --- |
| `启动国际服数据版.command` | 8796，国际服 19.32.18 数据编辑与近似对照 |
| `检查国际服Docker.command` | 原生环境检查；完整测试会重新构建对应版本，运行前先关闭本目录原生服务 |

- 主程序在 `tools/`，启动和验证文档在 `macos/`，阵型在 `examples/villages/`。本地已有的游戏数据、Python 环境、Docker 工具和资源在隐藏目录 `.tools/`、`extracts/derived/`；不要只复制 Git 已跟踪的文件。Finder 中按 `⌘⇧.` 显示隐藏文件。
- 原生服务使用本机 Android NDK 和独立 Colima 目录 `~/.local/share/cochelper/vm`。Docker 镜像内只保留运行国际服 x86_64 回放所需的 Android API 34 用户态归档；项目不含 Android SDK、系统镜像或模拟器。前台运行时按 Ctrl+C 关 Web，关闭本目录服务后可用 `./检查国际服Docker.command stop` 关专属 VM。不要移动运行中的 VM。
- 当前整理范围只保留国际服 19.32.18。国服生成数据、APK 全量验证副本、Android SDK/模拟器和旧调试副本已从 COCHelper 移除；源代码及历史说明仍保留。
- 换包时向 Codex 说「使用 `$nathannt-apk-port` 在 COCHelper 迁移我提供的新版 APK，保留旧版」。[项目 Skill](.agents/skills/nathannt-apk-port/SKILL.md) 随仓库更新，无需解压或全局安装。首次检出需自行准备 APK 和[本地依赖](.agents/skills/nathannt-apk-port/references/porting.md)，启动器依赖的运行资源不包含在 Git 中。详见[贴图说明](macos/NathanNT贴图说明.md)和[原生验证](macos/Docker国际服验证.md)。下方上游文档中 19.32.4 属于原始参考版本。

---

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
  · <a href="docs/README.fr.md">Français</a>
</p>

Build a base in the **Clash Playground** [village editor](tools/village-viewer/README.md#build-and-test-a-village), test it with a live or planned attack, then watch the [animated replay](tools/village-viewer/README.md#battle-animations) to see where troops broke through. All three modes use the native game engine with the updated 19.32.4 bridge. [Builder Base](tools/village-viewer/README.md#builder-base) and [Clan Capital](tools/village-viewer/README.md#clan-capital) support is experimental.

## Run locally

**国际服 19.32.18（原生主村庄战斗）** 双击 `启动国际服原生战斗.command`，打开 [NathanNT 本地战斗界面](http://127.0.0.1:8795/)。支持计划下兵、实时操作、回放拖动与 JSON 战果核对。详见[使用和验证说明](macos/Docker国际服验证.md)。

**国际服 19.32.18（本地数据模式）：** [战斗适配与实测](macos/国际服战斗适配层.md) · `serve.py --intl-database` 支持阵型编辑、18 本对照和单兵种战斗记录，使用 CoC-AI，不是游戏原生战果。

**国服 19.100.1（本地数据模式）：** [启动与验证说明](macos/国服验证.md) · `serve.py --cn-database` 支持主村庄编辑和 18 本建筑血量对照，不运行国服原生战斗库。

**macOS (local port):** [中文使用说明](macos/README.md) · Home layout editing, plus optional TH18 comparisons using CoC-AI. This does not run the original Android engine on macOS.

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
