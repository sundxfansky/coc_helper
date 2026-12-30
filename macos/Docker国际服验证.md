> **当前版本**　[国际服 19.32.21 验证与启动](国际服19.32.21验证.md)。以下为历史版本记录。

# Mac Docker 验证记录 · 国际服 19.32.18

2026 年 12 月 14 日，在 Apple Silicon 本机实测。Colima 使用 VZ 运行 ARM64 Linux 虚拟机，QEMU 执行 `linux/amd64` 容器中的 x86-64 指令。Docker CLI、Colima 与 Lima 安放在项目 `.tools/docker-local`，专用虚拟机的本地状态在 `~/.local/share/cochelper/vm`。两颗虚拟 CPU、2 GiB 内存、12 GiB 稀疏数据盘。未切换系统 Docker 上下文。检测容器无网络，文件系统和输入目录只读。没有启动完整游戏客户端。

## 打开 19.32.18 原生战斗界面

双击项目根目录的 `启动国际服原生战斗.command`。脚本会启动专用 Docker 环境，运行一次参考战斗，成功后打开 [NathanNT 本地界面](http://127.0.0.1:8795/)。右侧 Attack 标有“19.32.18 · 原生”。窄窗口下点击右侧 Attack 展开。终端按 Ctrl+C 可以停止 Web 服务。`./启动国际服原生战斗.command --no-open` 可在终端启动而不打开浏览器。

- **实时下兵**　选择 Live 和配兵，点击 Prepare attack。侦察期间选择兵种，在地图边缘的可部署区域点击或长按。首次有效下兵可提前开战。可以暂停、继续、调速或提前结束。一次允许一场实时战斗。
- **计划下兵**　选择 Planned 和兵种，设置数量和时间，点击地图添加指令，点击 Start replay。未用尽的兵力可能使引擎在 180 秒上限仍未结算，界面显示 Test window complete 时只表示到达测试时限。
- **回放**　战斗结束后点击 Replay commands，或用 Download JSON 保存带版本和战果的记录。通过 Open replay 载入[本次 7 本实测文件](builds/nathannt/190032019/th7-live.json)。拖动时间轴会暂停播放，点击 Resume 继续。回放结束后也可以倒退。只输出最终结果的模式不保存时间轴。

本机 Chrome 实测部署 12 个野蛮人和 12 个弓箭手。自然结算、直接重放、下载后重新载入均得到 0 星、8% 摧毁率、第 2336 tick 结束。详见[界面截图](builds/nathannt/190032019/viewer.png)和[战果记录](builds/nathannt/190032019/viewer-test.json)。`matchesRecording` 比对这三项数值，不能验证与官方服务器逐帧一致。原始无战果文档仍可导入，但没有可供比对的预期值。

当前验证范围为主村庄。早期验证使用几何标记；当前本地版已接入[建筑、驻塔人物和兵种动画](NathanNT贴图说明.md)。场景沿用 19.32.4 示例中的日历和全局配置，建筑与兵种数据取自 19.32.18。原有数据版继续使用 8796。

## 19.32.18 主村庄原生回放

双击项目根目录的 `检查国际服Docker.command`。脚本按需启动专用虚拟机，核对输入，编译独立的 `190032019` 桥和 Worker，再运行完整测试。可查看[本次验证报告](builds/nathannt/190032019/verification.json)。现有的 `8796` 页面保持原来的数据模式，未接入这条原生运行路径。

```sh
./检查国际服Docker.command
./检查国际服Docker.command --replay examples/reference-19.32.4/attack.json
./检查国际服Docker.command baseline
./检查国际服Docker.command stop
```

- `--replay` 读取可信的本地主村庄原生文档，独立启动三次，核对星数、摧毁率、结束 tick 和状态。也接受 `format` 为 `clash-playground-replay`、`version` 为 1、`build` 为 `19.32.18` 的封装文件。其 `document` 存放原生文档，若附带 `result`，会逐一比对 `stars`、`destruction` 和 `finalTick`。仅有阵型的文件缺少进攻、日历、全局状态等信息，无法直接用作回放。
- `baseline` 用原版 19.32.4 桥检测本机新版库，预期返回 20。`stop` 关闭专用虚拟机。
- 用本机 NDK `28.2.13676358` 的 macOS 编译器构建。`clash_sim.py --worker-dir` 可显式指定 `--client-build 190032019`，默认值保持 `190032005`。`--bundle` 和上游 Web 版的默认流程仍绑定旧包。

## 本次实测

| 检查 | 结果 |
| --- | --- |
| 国际服 19.32.18，内部内容版本 19.32.15 | 6 个 x86-64 库和 124 个数据文件摘要匹配，桥报告构建 190032019 |
| 原生表初始化 | 发布 122 张表，引用链接成功，Worker 返回 0 |
| 上游 19.32.4 单建筑样本 | 3 次冷启动均为 3 星、100%、1316 tick，空指令为 0 星、0%，空指令未触发战斗结算 |
| 实时命令 | 第 8 tick 下兵，200 tick 取得单位坐标、血量与目标，最终战果与回放一致，重置恢复初始建筑 |
| TH7 至 TH19 的 15 张阵型 | 各部署 8 条一级飞龙，每场 11250 tick，均已结算。TH7 及两张 TH19 加开帧采样，计分不变，建筑 ID 与等级逐项匹配 |
| TH9 混编 | 8 条飞龙和 2 个野蛮人，未施法 65%，施放狂暴 67%，均 1 星。第 120 tick 施法，121 tick 采集到法术 |
| 异常输入 | 英雄殿堂缺少 `numHeroes` 返回 6，后续正常请求仍可使用同一 Worker |

这些阵型取自项目 `examples/villages`，仅使用坐标和类型，按对应大本等级、其余建筑和陷阱一级、无驻防英雄构造。按第 1 至第 8 秒每秒部署一条飞龙。模板中的全局配置和日历来自 19.32.4。结果用于检查调用链、确定性和帧数据，无法据此推算满防阵型的实战胜率。尚无独立记录了战果的 19.32.18 同版本样本。英雄技能、援军、攻城机器、夜世界、部落都城及完整图形渲染未验收。

## Python 调用

在专用虚拟机运行时，从项目根目录执行以下代码。批量验证可复用同一个 `ReplayPool`，每个 Worker 只初始化一次数据表。

```sh
source .tools/docker-probe/env.sh
PYTHONPATH=tools/clash-replay .tools/mac-python/bin/python -B - <<'PYTHON'
from clash_sim import ReplayPool
from intl_runtime import prepare_worker
from verify_intl import REFERENCE, load_case
command, metadata = prepare_worker()
doc, _ = load_case(REFERENCE)
with ReplayPool(1, worker_command=command) as pool:
    print(pool.run(doc, actor_ticks=[0, 200, 500], actor_health=True))
PYTHON
```

## 上游 19.32.4 对照记录

[原版桥的单独报告](builds/nathannt/docker-190032019.json)记录了加载 19.32.18 时返回 20 的过程。旧版 Worker 自身退出码为 1。

- 使用 Android SDK 的 `system-images;android-34;default;x86_64` 镜像和项目 `bionic-files.txt` 生成本地 `.tools/docker-probe/api34.tar`，共 219 个条目。离线镜像不含开机生成的 `ld.config.txt`，测试使用独立的最小链接配置。补充配置前后均得到同样的拒绝。重建命令为 `.tools/mac-python/bin/python -B tools/clash-replay/tests/build_docker_api34.py`，只接受已核验的本机 SDK 镜像。
- 对 6 个国际服 x86-64 库和 124 个数据文件逐个检查摘要，Android 动态链接器为 `libg.so` 列出 215 条依赖。容器通过项目接口 `replay_client_build()` 读到 `190032005`。目标 APK 构建为 `190032019`。上游桥和 Worker 的摘要与 [上游基线](builds/nathannt/upstream-check.json) 一致。
- [Worker 初始化](../tools/clash-replay/standalone_replay.c#L299) 调用了 `load_engine`，动态加载成功后进入兼容性判断并返回 `Unexpected x86-64 replay library for /intl/libg.so.`，状态 `SIM_NOT_READY`。这里尚未执行表初始化、部署或回放。该结果无法验证后续步骤的兼容性。
