# NathanNT 原生战斗基线 · 2026-12-14

> 本文保留上游 19.32.4 原始基线。2026 年 12 月 14 日新增的 [19.32.18 独立桥与原生实测](Docker国际服验证.md) 已通过主村庄回放、实时部署和阵型检查。

目标：仅验证上游原生战斗。不安装、不启动游戏客户端，也不以其他引擎得分代替。上游 `main` 与本机基线均为 `30999be5e4d70864c7029a18db1f1be6a563ea52`。本次用 `git archive` 在临时目录还原该提交的 `tools` 相关源码和参考样本，未使用工作区改写过的加载器。

## 代码链路

1. [准备数据](../tools/clash-replay/prepare_game.py)：匹配整包和内容指纹，准备表、游戏数据库和 Android x86-64 运行目录。`game_database` 服务于数据查询和组装；它不是独立执行器。战斗本身还需要运行目录中的 `assets`、`libg.so` 和依赖。
2. [Python API](../tools/clash-replay/clash_sim.py)：`ReplayPool` 持有一个或多个常驻进程。整局计算用 `run`，交互推进用 `session`。验证原始样本无需先启动网页或搭建游戏登录、匹配服务。
3. [常驻进程](../tools/clash-replay/replay_worker.c) 与 [项目 C 接口](../tools/clash-replay/clash_sim.h)：`replay-worker` 在目标环境中运行，通过标准输入输出接收请求/返回记录。`libclash_sim.so` 是上游项目编出的桥，`clash_initialize` 与 `clash_run` 应在桥中查验，不能以游戏库是否导出这两个名字判断其兼容性。
4. [独立桥](../tools/clash-replay/standalone_replay.c) 与 [版本化战斗文档](../tools/clash-replay/replay_document.c)：前者面向特定 x86-64 构建，后者按客户端版本编译。资料中提到的旧 ARM64 客户端辅助验证并非现行独立运行途径。

## 直接实验

[结构化检查结果](builds/nathannt/upstream-check.json) · [原始 C 源码编出的桥](builds/nathannt/libclash_sim.so) · [常驻进程](builds/nathannt/replay-worker)

- 在 Apple Silicon 上用本机 NDK 28.2、按上游 `build_worker` 的目标与标志交叉编译，仅选择 macOS 的 clang 路径。两个产物均为 Android x86-64，和先前同 NDK 本机产物逐字节相同。桥导出 22 个项目接口，覆盖 Worker 需要的全部 15 个。非上游推荐的 r30 发布二进制，未执行游戏逻辑。
- 对两个本机 APK 分别在空缓存运行原始 `prepare_game.py`，都在整包身份检查时退出 1。另用编译器对原始 `replay_document.c` 做分版本语法检查（单独编译时补标准头 `string.h`），`190032005` 通过，`190032019` 和 `191000001` 均明确报 `Unsupported replay client build`。这是两次独立测试，不能通过改整包哈希解决。

| 样本 | 版本 | 内置内容 | x86-64 核心库 | 当前判断 |
|---|---|---|---|---|
| 上游参考 | 19.32.4 / 190032005 | 19.32.2 | 按上游规定的 6 库 | 缺对应本地包及运行环境 |
| 本机国际服 | 19.32.18 / 190032019 | 19.32.15 | 4 个相同，`libg.so`、`libscid_sdk.so` 不同 | CPU 架构有，版本绑定不匹配 |
| 本机国服 | 19.100.1 / 191000001 | 19.100.1 | 无 | 版本和架构均不同 |

## 下一次验收

- [上游包说明](../tools/village-viewer/README.md#start-the-full-application)：国际服 Universal 19.32.4，SHA-256 `99b5441d2a85602801d3eedb14f37240641716f6e295c1c8a8dac5809d210bb0`。当前检查的下载目录和项目中未见匹配包。
- Mac 可以作为 Python 控制端。现有本机 SDK 仅安装了 API 35 ARM64 镜像；上游独立运行需要离线 Android x86-64，或 Linux x86-64 主机及配套 Android Bionic 运行环境。安装在 Mac 上的 NDK 仅负责交叉编译，不能代替执行环境。
- 用 [verify_reference.py](../tools/clash-replay/verify_reference.py) 和原仓库的 [attack.json](../examples/reference-19.32.4/attack.json) 实跑三次，均须匹配 [result.json](../examples/reference-19.32.4/result.json) 的 `3 星、100%、finalTick=1316`；再执行空指令，须为零星、零摧毁。**这里是验收标准，不是已得到的战果。** 此后再分开验证新构建的适配，不把旧版样本当作新版的真实参考。
