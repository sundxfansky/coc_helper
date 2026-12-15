# Clash Playground · Mac 本地版

基于 NathanNT/clash-battle-engine `30999be` 的本地移植。使用原项目的阵型、画布、编辑器和项目格式；近似计算单独调用 CoC-AI `77a8bd8`，不使用原版游戏战斗库。**不是私服，也不是官方战果验证器。**

国服 19.100.1 请看 [国服验证](国服验证.md)。下文介绍的是未启用国服数值的基础版。

## 在这台 Mac 上使用

1. 双击本目录的 `Clash Playground.app`。它用 Swift / AppKit / WebKit 显示界面，在 `127.0.0.1:8790` 启动本地 Python 服务。关闭最后一个窗口会停止由应用自己启动的服务。若已有同版服务，会复用而不停止它。
2. 默认是 18 本 Defense #31。**编辑阵型**进入原项目的 Village editor。调整建筑后点击 **Test** 返回当前布局；此时尚未计算。保存、导出可在编辑器内完成。应用和浏览器的本地存储相互独立，跨端请使用 JSON。
3. 点击顶部 **18 本近似验证**，自动进行 A/B 比较。选配兵、方向、重复次数，或展开时间表改动作，再点击 **运行对照**。导出的 JSON 包含当前阵型、动作、时间线、每次战果哈希和引擎哈希。左上菜单 ⌘L 可返回阵型库。
4. 也可双击仓库根目录的 `启动 Mac 版.command` 或运行 `/usr/bin/python3 -B macos/server.py`，浏览器打开 `http://127.0.0.1:8790/`。服务只监听回环地址。使用命令行启动时按 Ctrl+C 停止。

## 能力边界

- 内置 15 个 7–19 本主村庄，支持浏览、编辑、导入导出本地编辑项目。没有游戏资源包，建筑用几何标记呈现；非大本营建筑的编辑等级 1 是格式占位，不是实际等级。没有夜世界、都城、原版战斗画面或联网功能。
- 仅 18 本可近似对照。复用当前建筑、墙和陷阱位置；按同类型同坐标匹配样本朝向，其余设为 0°。采用 CoC-AI 预设属性和模式，不含守方英雄、援军；忽略空英雄旗。并非所有主村庄对象都能映射到该引擎。不支持的种类、数量超限、越界或重叠会拒绝计算，不会暗中回退到默认阵型。
- `验证结果.csv` 来自打包版的实际服务。两个内置 18 本阵型 × 三种配兵 × 四个方向，加上调换金矿与法师塔的两组实验，每组执行三次，共 78 场。每组的战果和时间线哈希一致，无拒绝或未到达动作。结果只证明当前模型可复现，不能推断实战胜率。
- 例：#31、投掷者与天使、西侧进攻，交换第一座金矿和第一座法师塔后从 100% 三星变成 85% 一星。对照输入见 `test_mac.py` 的 `test_edit`。

## 原项目宿主移植情况

原版 `serve.py` 的 Python 宿主已能在 Mac 加载。`tools/clash-replay/clash_sim.py` 增加 macOS SDK / NDK 路径选择，`macos/upstream.py` 用于检查原版宿主依赖。检测默认不接触设备，不启用任何工作进程。仓库根目录运行：

```sh
.tools/mac-python/bin/python -B macos/upstream.py
```

此机检测到 SDK 的 ADB 和 `arm64-v8a` 镜像。仓库的 `replay-worker` 是 Android x86-64 ELF，而不是 macOS Mach-O；上游另需专用离线 x86-64 Android 环境、版本 19.32.4 的运行包和匹配的游戏数据库。本机缺少相应运行包和数据库，未启动、未验证这条计算路径。检查命令与原宿主使用单独的 Python 3.12 环境（`jsonschema==4.25.1`）；Mac 应用本身不依赖该环境。

## 重建和测试

从仓库根目录运行。打包依赖 Xcode 命令行工具、Swift、Rust/Cargo 和本地 `.tools/model-deps` 中的两个 Rust 依赖（仅用于近似模型）；运行已打包的本地应用只需要本机 `/usr/bin/python3`（此机为 3.9.6）。应用是 arm64 本地临时签名版本，不是公证分发包。修改界面或服务后重新构建并重启应用。生成的 `.app` 与 `bin/` 不入 Git。

```sh
macos/build.sh
(cd macos && /usr/bin/python3 -B -m unittest -v test_mac)
(cd tools/village-viewer && ../../.tools/mac-python/bin/python -B -m unittest discover)
(cd tools/village-viewer && node --test test-*.mjs)
```

本机结果：Mac 端 4 个用例通过，上游 Python 56 通过、16 跳过，JavaScript 138 通过。`App.swift` 管理窗口和服务生命期；`server.py` 通过 `tools/village-viewer/offline_host.py` 接入上游画布与编辑格式；`lab.py`、`lab.html` 和 `src/main.rs` 改自本地 BattleLab，Rust 直接链接现有 `coc-engine`。
