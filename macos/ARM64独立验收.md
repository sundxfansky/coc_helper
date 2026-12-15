# 独立 ARM64 战斗验收 · 国服 19.100.1

新增：[191000001 输入适配、逐步战斗记录和独立计分复核](国服战斗适配层.md)（模型，不是游戏原生结果）。

**当前能用的是独立运行器和 CoC-AI 对照模型。国服原生仍未得到战果。** 两者共用 Python → Android ARM64 Worker → `clash_sim.h`，但后端不同。测试用专用离线 `WorkerOnly35`，未安装、启动游戏，也没有连接账号或改动其他模拟器。Mac 负责调度，Android ELF 在虚拟机执行。

## 对照 NathanNT 原实现：国服输入准备与双目录实测

上游 `30999be` 在 [prepare_game.py](../tools/clash-replay/prepare_game.py#L61) 中准备游戏库和运行用表格；[clash_sim.py](../tools/clash-replay/clash_sim.py#L73) 将项目的 `standalone_replay.c` 编译成独立适配库，再链接 Worker。原作者固定的是国际服 19.32.4 x86-64，**不是从 APK 提取 `libclash_sim.so`**。[clash_initialize](../tools/clash-replay/standalone_replay.c#L299) 先加载游戏库、确认版本，再注册表格并准备回放接口。`game_database` 是整理好的数据，不代替这个运行步骤。

### 可复用的本地输入

[prepare_cn_runtime.py](../tools/clash-replay/prepare_cn_runtime.py) 固定本机国服 19.100.1 的 APK 摘要、版本及内容指纹，复用上游的解表、索引读取与运行目录写入。已生成 [inputs.json](../.tools/cn-inputs/191000001/inputs.json)，包含文件 SHA-256 和 35 个库的包内 `DT_NEEDED` 关系；关系为空只表示没有声明依赖包里的另一个库，不排除系统库或运行期加载。写入目录只保留 `libg.so` 及其包内依赖。`libscid_sdk.so` 还声明依赖 `libc++_shared.so`，已包含。

| 项目 | 结果 |
|---|---|
| 原版运行资源生成器 | 国服索引有 4,689 个效果 ID，原版要求 4,027 个，会报 `The logic effect identities are incomplete.` |
| 国服分支 | 按国服版本、输入文件摘要、内容指纹、条数和全部 ID/名称映射摘要单独校验。不改变默认国际服检查。 |
| `assets/` | 194 张逻辑表、46 张客户端表、1 张从索引整理的效果表、2 张沿用上游的仅表头占位表（装饰和粒子）。共 243 个文件。 |
| `lib/` | 8 个国服原始 ARM64 库。与 243 个表文件合计 251 个，逐个核验了生成后的摘要。 |

`inputs.json` 只描述本机输入，不能充当独立提供者的可信运行清单。效果表的 ID 转换沿用上游方法，尚未验证国服引擎如何解释；占位表不代表已恢复装饰或粒子数据。请勿分发本地库或运行素材。

### 测试结果与复现

[加载测试](../tools/clash-replay/tests/check_cn_bundle.py) 使用“独立可执行文件 → 链接的测试共享库 → 系统加载器”的结构，只复现上游的加载边界，不调用私有游戏方法、不做战果模拟。对照库与国服库在不同进程中加载。程序先抽查三张表可读；不能把这个步骤视为游戏已注册表格。

- [逐库结果及 15 秒复测](builds/cn/native/bundle-check-each.json)：7 个依赖各自在新进程内 `dlopen` 成功，两种目录下对照库都能初始化。
- [25 秒实测](builds/cn/native/bundle-check.json)：仅放 8 个相关库与放入全部 35 个 ARM64 库时，`libg.so` 两次均未在时限内返回。35 个库在目录中可用，并不表示逐个运行过其余 27 个库。资源准备故障已修复，但加载调用未返回，不能归因于表格、单个 SDK 或特定保护机制。
- [国服预检](builds/cn/native/cn-inputs-preflight.json)：识别并确认了本机原始库，缺国服适配器、受信运行清单和独立参考战斗，未提交战斗。

```sh
# 从仓库根目录执行，APK 为本机原始国服归档的路径。准备步骤不会启动设备，目标目录必须不存在。
PY=.tools/mac-python/bin/python
"$PY" -B tools/clash-replay/prepare_cn_runtime.py --apk "$APK" --output .tools/cn-inputs/191000001-new
# 需先构建对照库并启动项目专用离线 AVD；不会安装客户端
"$PY" -B tools/clash-replay/tests/check_cn_bundle.py --apk "$APK" --serial emulator-5582 --seconds 25
```

## 复现实验

以下命令从 `outputs/clash-battle-engine` 执行。使用本机 Python 3.12、Rust `aarch64-linux-android`、NDK 28.2；对照构建依赖相邻的 CoC-AI 源码、已有 Mac CLI 和国服 HP 配置。`SERIAL` 只指向已启动、离线、未装游戏的专用 AVD。

```sh
PY=.tools/mac-python/bin/python
SDK="$HOME/Library/Android/sdk"
NDK="$SDK/ndk/28.2.13676358"
SERIAL=emulator-5582
OUT=macos/builds/cn/native
"$PY" -B tools/clash-replay/clash_sim.py --worker-dir "$OUT/arm64-v8a" --abi arm64-v8a --ndk "$NDK"
"$PY" -B -m unittest discover -s tools/clash-replay/tests
"$PY" -B tools/clash-replay/tests/check_arm_worker.py --ndk "$NDK" --adb "$SDK/platform-tools/adb" --serial "$SERIAL"
ANDROID_NDK_HOME="$NDK" macos/build_arm_control.sh
"$PY" -B macos/verify_arm_control.py --serial "$SERIAL"
```

- [完整接口检查](builds/cn/native/arm64-test.json)：原有交互/观察路径需要 15 个入口；测试库只验证通信，计算请求有意返回 501。x86-64 仍使用原实现，两个二进制与同一 NDK 的旧产物逐字节相同。
- [对照结果](builds/cn/native/arm64-control.json)：两个 18 本阵型 × 三个预设 × 四个方向。每组在同一进程依次执行进攻、进攻、空指令、进攻。72 次进攻的星数、摧毁率、结束步与 Mac 对照一致，24 次空指令均为零星零摧毁。`androidBatchMs` 仅统计提交、计算、收取和核对 96 局结果，不含编译、上传或 Mac 基准。只使用国服建筑和墙血量，模型每步 100 ms；不能把步数直接当作国服时钟。
- `control/lib/libclash_sim.so` 仅用于对照。它带有 `clash_control_only` 标记，只接受测试参数。运行器不会在缺少国服后端时选择它。

## 原始国服库的加载试验

`APK` 指向本机的国服 19.100.1 归档文件。脚本核对整个文件的 SHA-256，只在临时目录提取 ARM64 库及其声明的随包依赖，不安装应用。省略 `--serial` 和 `--d8` 时只做本机链接检查和依赖清点。运行时加载会执行库自己的初始化代码，只在隔离设备上测试可信输入。

```sh
"$PY" -B tools/clash-replay/tests/check_score_link.py --ndk "$NDK" \
  --apk "$APK" --serial "$SERIAL" --d8 "$SDK/build-tools/36.0.0/d8" --seconds 20
```

[20 秒报告](builds/cn/native/score-link.json)包含构建、耗时、退出码以及所有 8 个库的摘要。`--d8` 编译本项目的 `LoadLibrary.java`，只调用 `System.load`，不包含游戏的 Java 类。C 探针仅在 `dlopen` 成功后检查项目公开的两个符号，不调用战斗函数。`loaded` 仅表示观察到加载成功返回；未返回时，不能据此确定库内部原因或判断接口是否存在。

将 `--seconds` 调至 60 后[复测](builds/cn/native/score-link-60s.json)：

| 输入 | 结果 | 能确定的事实 |
|---|---|---|
| 对照库 | NDK 链接、C 加载、ART 加载均成功 | C 进程能看到两个公开入口，环境可以加载正常的 ARM64 提供者 |
| 单独的 `libg.so` | NDK 链接报符号表错误，Android 动态加载首先缺少 `libscid_sdk.so` | 构建时直接链接和运行时加载是两条不同路径 |
| `libg.so` 与 7 个原始随包依赖 | C 进程 60.087 秒，ART 进程 60.032 秒，均达到时限，由测试工具结束 | 两次均已进入加载调用，没有看到成功返回。未到查询公开接口、初始化战斗、提交输入的阶段 |

不能从超时推断哪一个依赖有问题，也不能据此断言必须启动完整 APK。后续需要匹配该构建、具有明确独立初始化约定的后端。另见[两接口协议实测](builds/cn/native/score-protocol.json)：误将对照库用于国服参数时拒绝初始化（409），交互命令被拒绝（400）。

## 最小 Android 宿主：验证上下文、调用线程和依赖

为区分“缺少应用上下文”和“加载未返回”，新增只含本项目测试代码的 [Android Instrumentation 宿主](../tools/clash-replay/tests/android_host/Check.java)。使用独立包名 `local.worker.loadcheck`，只测试自己，不声明任何权限，不包含游戏 DEX、界面、资源或账号。脚本将校验过的原始库、测试 JNI 和对照库放进临时测试包。仅在指定工作目录的离线 `WorkerOnly35` 上安装此测试包，每次测量都启用新的测试进程，最后卸载测试包并删除临时文件。测试不会安装原版游戏。复现命令：

```sh
# 仅在本机读文件，不连接模拟器
"$PY" -B tools/clash-replay/tests/check_score_exports.py --apk "$APK"
# 需先构建对照库、启动专用 AVD，并配置 JDK 21、SDK 36、Build Tools 36.0.0、NDK 28.2
export JAVA_HOME=$(/usr/libexec/java_home)
"$PY" -B tools/clash-replay/tests/check_android_host.py --apk "$APK" --serial "$SERIAL" --seconds 12
"$PY" -B tools/clash-replay/tests/check_android_host.py --apk "$APK" --serial "$SERIAL" --seconds 25 --preload
```

| 实验 | 对照库 `libclash_sim.so` | 国服 `libg.so` |
|---|---|---|
| [常规应用上下文](builds/cn/native/app-host.json)，Java 和 C，主线程和工作线程交叉测试 | 4 次都能加载、找到两个公开入口，并完成对照初始化 | 4 次都达到 12 秒上限，进程仍在，未观察到加载返回 |
| [先加载依赖](builds/cn/native/app-host-preload.json)，Java 和 C | 2 次初始化成功 | 两次均在同一进程中先完成 7 个依赖的 `dlopen`，随后目标加载到达 25 秒上限，进程仍在 |
| [本地公开接口检查](builds/cn/native/score-exports.json) | 两个导出都能读到 | 35 个 ARM64 库没有检出对应导出或以空字符结尾的接口名。读取 `libg.so` 符号表有警告，不能据此断言所有运行时行为 |

报告的时限覆盖整个测试过程，`aliveAtTimeout` 在测试工具强制关闭临时进程之前记录。`beforeDlopen:libg.so` 与 `afterDlopen:libg.so` 分开上报。失败样本停在前者或 `beforeJavaLoad`，未到 `beforeNativeCheck`，也没有进入战斗计算。七个依赖均能加载不等于各自 SDK 初始化完成。当前证据不能将等待归因于特定组件。

**纠正一个接口假设**：`clash_initialize` 和 `clash_run` 在本项目 [standalone_replay.c](../tools/clash-replay/standalone_replay.c#L299) 中实现，并不是要求原游戏库导出的函数。上面的检查只回答“是否已有能直接供 Worker 使用的实现”，不是对游戏库本身的验收。即使原库可以加载，仍需要对应国服构建的独立初始化说明及可用战斗 API，或者已经实现这两个入口的受信适配库。对照库的成功不证明国服可以计算。

## 国服后端的验收条件

现有资料的[预检结果](builds/cn/native/cn-preflight.json)为退出码 2。确认国服 `libg.so` 的架构和摘要正确，但没有匹配的 ARM64 适配库、受信运行清单和独立参考战斗。目录中的 `assets/logic` 和 194 张重建表不等于通过适配库验证的运行资源。

```sh
CN=.tools/CoC-CN-19.100.1
"$PY" -B tools/clash-replay/arm_score.py --bundle "$CN" \
  --game-library "$CN/lib/arm64-v8a/libg.so" --reference "$CN/reference.json"
```

拿到匹配构建的可信实现后，改用独立目录 `BUNDLE`，不要修改原始数据目录：

```sh
"$PY" -B tools/clash-replay/arm_score.py --bundle "$BUNDLE" \
  --manifest-sha256 "$TRUSTED_SHA256" --game-library "$CN/lib/arm64-v8a/libg.so" \
  --reference "$REFERENCE" --serial "$SERIAL"
```

- `manifest.json` 包含 `identity`（精确取值见预检报告）和 `files`（运行相对路径 → 小写 SHA-256），至少列出 `lib/libclash_sim.so`、`lib/libg.so`、实际需要的同版依赖和 `assets/` 内的资源。`--game-library` 允许复用本地原库，仍按清单和已知摘要校验。清单摘要须从可信来源独立获取，哈希本身不证明后端正确。
- 适配库按 [clash_sim.h](../tools/clash-replay/clash_sim.h) 实现 `clash_initialize(library, assets)` 和 `clash_run(document, length, NULL, 0, result)`。只返回最终结果，不请求画面或实时会话。
- `reference.json` 包含相同的 `identity`、独立获取的 `document` 和期望 `result`。这里的文档封装是本项目候选接口，不是已确认的腾讯协议：`level`、`attacker`、`defender` 为对象，`cmd` 为非空指令数组，其余字段由适配器约定。`result` 必须给出整数 `stars`、`destruction`、`finalTick`，按同一参考的时间单位核对。不能用测试后端自己生成期望值。
- 无 `--serial` 只做本地预检，`preflight` 只代表文件与输入检查通过。`executed` 表示进入计算；只有 3 次进攻均与参考吻合、空操作无伤害且全部 `scoreFinalized` 才会有 `referenceMatched: true`。单个样本通过也不证明所有场景与国服一致。

## 原生路径的整局与分步核对

2026-12-14：[上游和本机输入清点](builds/cn/native/full-191000001/availability.json)核对了远端 `main` 和 `archive` 两个提交的 C、C++、Python、Markdown 文件中是否有国服构建号、版本或包名，查看了 GitHub Releases 列表，在本机国服 APK 的 7,646 个条目名中查找回放、参考文件和项目适配库名称。未找到现成匹配。文件名检查不证明其他文件内部没有相关数据，也不推断私有发布情况。

**实际国服状态**：[本机预检](builds/cn/native/full-191000001/preflight.json)退出 2，`libg.so` 的构建哈希匹配，但本地输入目录只有原库依赖与表格。没有同构建独立调用接口的实现、对应可信清单及独立战局样本。没有启动游戏、执行国服战斗或写入国服轨迹。只向已有的项目 C 接口发出请求；未把模型当成原生实现，也未将 `inputs.json` 改名冒充可信清单。

**已实测的部分**：[协议测试](builds/cn/native/full-191000001/abi-test.json)在空白、断网的 ARM64 `WorkerOnly35` 中用一次性[合成计数器](../tools/clash-replay/tests/trace_contract.c)检查原 Worker 的 `ACTORS → RUN → LOAD → LIVE → RESET → LIVE → CLOSE` 传输和字段转换。它只接收精确的测试字节、不接收游戏路径。采样 0、3、4、8、16，指令从第 3 步入队；重复通过 2 次，拒绝模型进入完整模式。`gameLibraryLoaded` 和 `battleVerified` 均为 `false`。[缺失与不完整提供者回归](builds/cn/native/full-191000001/worker-test.json)另有记录。

### 运行约定

- [arm_score.py](../tools/clash-replay/arm_score.py) 的 `--trace` 选项启用[过程核对](../tools/clash-replay/arm_trace.py)。`--reference` 仍接受 `identity`、`document`、`result`，要求来自另一独立来源的 SHA-256；哈希可固定内容，本身不证明来源。`document` 包含 `level.buildings`、`attacker`、`defender`、`end_tick` 和非空 `cmd`。原文档只提交给整局接口；分步接口用 `cmd=[]` 加载相同场景，按当前 tick 分组提交原指令，不把预期分数或预期帧传入执行器。
- 使用项目时钟（16 ms）和坐标（每格 512 单位），尚非对国服内部时钟的实证。固定首帧、独立参考的终局 tick、每个指令时刻及其后一 tick，其他帧通常每 8 tick，必要时按 Worker 容量降采样。不是每 tick 全量观测。有意选择所有命令在结算前执行、实际产生部队和伤害的非平凡参考局。出现未送达指令、回执拒绝、空操作造成血量变化、时钟或目标漂移、重置残留、Worker 重启等均拒绝发布轨迹。`commandApplied=null` 只表示未立即观察到效果，不计为已确认命中。
- `frames` 包含 `tick`、`health`、`actors`，按对象 ID 排序；建筑 HP 为普通数值，单位 HP 为百分之一。`actorExits` 是整局报告的退场事件；`scores` 是分步报告的 `[tick,stars,destruction]`。上游界面按其自身规则计算的 `upstreamViewerEstimate` 单独记录，不能覆盖引擎分数，也不是国服舍入规则的证明。`referenceMatched` 仅表示最终分数及本模式的内部核对通过。只有外部参考还含有同一采样计划的完整 `frames` 且逐帧一致，才会设置 `independentFramesMatched=true`。未提供 `frames` 时仍可生成待核对记录，不能据此认定原生等效。

```sh
PY=.tools/mac-python/bin/python
SDK="$HOME/Library/Android/sdk"
NDK="$SDK/ndk/28.2.13676358"
FULL=macos/builds/cn/native/full-191000001
"$PY" -B tools/clash-replay/clash_sim.py --abi arm64-v8a --ndk "$NDK" --worker-dir "$FULL"
"$PY" -B -m unittest discover -s tools/clash-replay/tests
# 以下协议测试需要离线专用 AVD 和本地已有的模型库（仅用于拒绝测试）
"$PY" -B tools/clash-replay/tests/check_arm_trace.py --ndk "$NDK" --serial "$SERIAL"
# 仅在具有同版、可信、实现完整 clash_sim.h 所需入口的外部运行目录和独立样本后使用。
# 省略 --serial 时只校验文件和采样计划，不连接设备、不创建轨迹。
"$PY" -B tools/clash-replay/arm_score.py --worker "$FULL/replay-worker" \
  --bundle "$BUNDLE" --manifest-sha256 "$MANIFEST_PIN" \
  --reference "$REFERENCE" --reference-sha256 "$REFERENCE_PIN" \
  --trace "$FULL/cn-trace.json" --serial "$SERIAL"
```

## 2026-12-14：区分加载耗时与等待，检查主线程事件循环

[采样程序](../tools/clash-replay/tests/loader_budget.c)只在隔离进程调用标准 `dlopen`，不读取游戏内存、不调用私有方法、不启动游戏。使用 `CLOCK_MONOTONIC` 计时，另取调用线程和全进程 CPU 时钟、`getrusage` 峰值 RSS 与页错误计数。调用线程时钟是从线程创建时起的累计值，并非 `dlopen` 自身耗时。设备端设置硬期限，主机端另设超时。进程被超时工具终止不代表库崩溃。

- [第一轮主线程 20 秒采样](builds/cn/native/full-191000001/load-budget.json)：0.102 至 19.515 秒之间，调用线程累计 CPU 时间保持 40,445 μs，峰值 RSS 保持 52,896 KiB。加载未返回。该轮为加入事件循环之前的探针版本。
- [第二轮双模式对照](builds/cn/native/full-191000001/load-budget-loop.json)：同一二进制、同一离线 ARM64 API 35 设备、同一国服 191000001 输入集，各用独立进程。负对照文件缺失，两种模式均收到加载错误；同包 `libscid_sdk.so` 均成功加载。`libg.so` 两种模式均在 12 秒截止。主线程直接加载时，1.507 到 11.515 秒调用线程 CPU 时间增量为 0；工作线程加载时，主线程执行原生 `ALooper_pollOnce`，到 11.661 秒已有 450 次轮询返回，1.523 至 11.661 秒加载线程 CPU 时间增量仍为 0。两个区间的峰值 RSS 和主缺页计数都没有增长。
- 结论仅限上述环境：未观察到加载线程持续计算，保持原生主循环运转也不足以让加载完成。不能据此区分具体等待原因、推断保护机制，或证明必须启动 APK。记录的是加载行为，不是原生战果；本轮没有战斗文档进入引擎。已清理临时目录并关闭该专用设备。

复现第二轮：启动离线专用 `WorkerOnly35` 后，从仓库根目录调用（脚本校验 AVD 路径、游戏未安装、输入清单摘要与全部文件哈希）：

```sh
.tools/mac-python/bin/python -B tools/clash-replay/tests/check_loader_budget.py --serial emulator-5582 --seconds 12
.tools/mac-python/bin/python -B -m unittest discover -s tools/clash-replay/tests -p test_loader_budget.py
```

## 2026-12-14：包内是否有独立战果可作对照

[只读扫描](../tools/clash-replay/tests/check_cn_reference.py) / [本机构建统计](builds/cn/native/full-191000001/reference-search.json) / [合成样本测试](../tools/clash-replay/tests/test_cn_reference.py)。本次固定完整 APK 与输入清单 SHA-256，逐表核对 243 个运行时 CSV（240 个解码表，另有 2 个占位表头和 1 个生成的效果索引表）。不启动 APK，不记录布局或指令内容。

- 1,710 个 JSON 中解析了 1,707 个，554 个有非空顶层建筑列表。499 个 JSON 在包内指纹表有条目且 SHA-1 匹配；指纹表另有 77 项 JSON 不在此包。3 个未能解析的文件只查找了明文字段名，未匹配命令或结束时刻。只在保存的 NPC 村庄中匹配到星数字段，在两个 UI 文件中匹配到摧毁率相关字段，不能跨文件拼接成战果。没有匹配项目参考格式的文件，也没有在同一对象中找到星数、摧毁率、终局 tick 三类字段。范围限已列出的字段别名和已解析的内容，不排除其他编码或结构。
- 按 `Name` 合并续行后，276 个 NPC 中有 20 个同时具备布局、固定军队和教学步骤。446 次步骤引用都可以解析到 `deploy_steps.csv` 中，共 271 种步骤。20 组都包含暂停，14 组还需等待对象被摧毁。**这些条件依赖运行进度，不能仅按 Duration 累加出实际下兵 tick**，也未提供对应结算值。
- 200 个进攻试炼关卡均有布局和 NPC 引用，但没有指向上述 20 组脚本。300 组预览中 295 组带有角色或法术时间字段。能确定预览时间不等于能确定实战命令及其结局。未将任何数据写为 `reference.json` 或原生轨迹。

从仓库根目录复现（原始 APK 仅只读；标准输出为统计）：

```sh
.tools/mac-python/bin/python -B tools/clash-replay/tests/check_cn_reference.py --apk "$HOME"/Downloads/10040714*19.100.1*.apk
.tools/mac-python/bin/python -B -m unittest discover -s tools/clash-replay/tests
```

## 2026-12-14：完整执行复核与继续条件

- 复查上游 Git 引用：`main` 和 `archive` 未变。另在临时裸仓库核验唯一的 `refs/pull/1/head`（`561c756d8af588a3736c4d296fb5a4ce4f7c9db8`），与 `main` 的合并基点为其自身，没有未合入的适配代码。这不是从 README 演示中取得的国服参考局。
- 工作目录内 7 份 `libclash_sim.so` 路径及摘要与[之前的清点](builds/cn/native/full-191000001/blocker-audit.json)逐一相同，没有发现新的 `reference.json`。以同一 ARM64 Worker 和原始输入重跑下列命令，退出 2，结果与[已保存的预检](builds/cn/native/full-191000001/preflight.json)一致；执行前后均无 `cn-trace.json`。此次退出发生在主机预检，**不是** Android 端加载超时或模拟器上打出零星。

```sh
OUT=macos/builds/cn/native/full-191000001
.tools/mac-python/bin/python -B tools/clash-replay/arm_score.py \
  --bundle .tools/cn-inputs/191000001 --worker "$OUT/replay-worker" \
  --reference .tools/CoC-CN-19.100.1/reference.json --trace "$OUT/cn-trace.json"
```

开发要继续，需要构建 191000001 可独立使用的战斗接口（如获授权的 SDK 和调用说明，或对应 ARM64 实现）；验证等价性还需独立记录的同版输入、命令时间和结算结果。清单与摘要用于锁定输入，不是实现本身。上述两项都不由改动预检条件解决。
