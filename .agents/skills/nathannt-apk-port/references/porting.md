# 版本适配与验收清单

## 1. 本地环境与版本身份

从项目根运行。脚本使用 Python 3.11+ 的 `hashlib.file_digest`。美术环境默认使用 `.tools/art-python/bin/python`（可设置 `ART_PYTHON`），建议 Python 3.12，需安装 Pillow、NumPy、opencv-python-headless、texture2ddecoder、zstandard、flatbuffers。`port.py` 自动给导入子进程加入 `.tools/art/studio`（SC Studio `be656dcd12ac88d1ca7986c8985dacb812bf9506`）。查看器使用 `.tools/mac-python/bin/python`，含 jsonschema，可通过 `VIEWER_PYTHON` 覆盖。`aapt2` 自动从 PATH 或 Android SDK `build-tools` 查找，亦可设置 `AAPT2`。建议留几 GB 临时空间。脚本要求本地分支 `intl_art.py --inputs ... --output ...`，不要套用上游未经适配的脚本。

当前流程仅迁移国际服。读取 AndroidManifest 的包名、versionCode 和 versionName；`assets/fingerprint.json` 的 version 和 sha 是另一组身份。对照同一份 APK 的 SHA-256、压缩 CSV、`logic/effects_logic.scindex` 和包内 `.scattachment` 的指纹，对每种 ABI 的 `.so` 单独取 SHA-256。`notBundledAttachments` 可能包含正常延迟资源，不能当作提取失败数量；缺少必要素材时报告具体导出名。缺基包、缺指纹、拆分包不完整时索取用户的完整 APK，不能用另一版本的资源凑数。

如果出现 `assets/optional-client-overlay/`，还需 Android SDK 的 `apksigner`（可设置 `APKSIGNER`）和 Java。仓库脚本要求 APK 的 v2 或 v3 签名通过验证，单一签名证书与本地国际服参考包一致。独立覆盖层按 manifest、隐藏元数据和实际附件头交叉核对并记录 SHA-256。主指纹表中列出的附件仍需匹配其 SHA-1。未知目录项、未声明的附件和签名不匹配都会中止导入。

| 国际服 APK / versionCode | 内容版本 | logic / client | 实体 / 物理行 | effects / 查看器类型 | 验证范围 |
|---|---|---|---|---|---|
| 19.32.18 / 190032019 | 19.32.15 | 95 / 26 | 8715 / 22129 | 4027 / 57 | 数据、渲染、独立 x86_64 回放与实时模式 |
| 19.32.21 / 190032022 | 19.32.20 | 95 / 26 | 8715 / 22129 | 4027 / 57 | 现用版本。数据、美术、Season4、x86_64 原生回放与实时模式已在 Mac 验收 |

上游 19.32.4 / 190032005 的 `PROVENANCE`、原版样例和启动方式是独立对照，不全局替换。阅读 `macos/NathanNT原生基线.md` 时注意它是早期记录；后续状态看 `macos/Docker国际服验证.md`、`macos/NathanNT贴图说明.md` 和实际验收文件。

## 2. 数据输入与差异处理

1. `port.py run` 将已登记的 19.32.18 和 19.32.21 交给 `tools/clash-replay/prepare_intl.py` 严格重建，其余包走独立候选逻辑：`tools/game-data/decode_logic.py` 解码；`prepare_game.prepare_database` 调用 `export_combat_data.py`、`build_game_database.py` 生成 `inputs/game_database/`；`inspect_scindex` 读效果记录。`inputs.lock.json` 锁定完整文件树。锁是检测意外篡改的本地基线，不是独立信任根。
2. 查 `inventory.json` 的 `tableDiff`（原始表）、`libraryDiff`、`inputDiff`（已处理文件）、`schemaChanges`（变化表的前两行）。旧版 `inputs.json` 只能比较已收录的库和文件。`compare.py` 使用当前部署的 `.tools/intl-inputs/190032022/inputs.json`、`.tools/release-baselines/190032022/{inventory,verified}.json` 和 `--baseline-art extracts/derived/village-viewer/apk-190032022` 对比；小 JSON 仅存版本摘要/验收数据，不复制素材；也比较主村配置、单位动作、建筑状态、待机、驻守人物、精工、弹道与静态图清单。对新增/移除/改名的内容逐项核对，而非只看总数。`uncompared` 表示有一方没做该层。先 `verify` 候选目录；若对照完整旧版运行目录，也先对旧版执行 `verify`。部署基准由 `compare.py` 直接读取，不是运行目录。校验树忽略 Finder 自动生成的 `.DS_Store`，仍拒绝符号链接。
3. 候选 `inputs/assets/{logic,csv}` 保留解码后的表，`effects.candidate.csv` 单列。已适配的运行目录另有 `assets/logic/effects.csv`，以及 `logic/decos.csv`、`csv/particle_emitters.csv` 两个仅表头的占位文件。这三个路径不同可能只是运行时转换。确认新表没有同名冲突、效果 ID 唯一且引用正确，再为新版本建立独立准备入口、输入清单及固定摘要；不可把 `candidateOnly` 目录直接喂给原生 worker。不要改动原始数据库。表结构变更查 `tools/game-data/{csv_schema,build_game_database}.py`；profile 不符先修实际 GlobalID/字段映射再重新导入，不移除 `check_source`、`check_international` 或 `parse_profile` 的发布校验。
4. 搜索上一版耦合点并为新构建增加独立配置。`tools/village-viewer/game_version.py` 管身份；`armies.py`、`battle_catalogue.py`、`offline_host.py`、`local_replay.py` 和 `intl_layout.py` 管数据来源、主村定义、别名和回放版本。保留原始阵型，只把几何位置重新绑定到新库，检查建筑、陷阱、英雄旗名称/ID，不能继承旧 HP。

```sh
rg -n '190032022|19\.32\.21|INTL_190032022' tools macos -g '*.py' -g '*.c' -g '*.h' -g '*.js' -g '*.zsh' -g '*.command'
rg -n '190032022|19\.32\.21' ./*.command
```

## 3. 美术和画面

阅读 `macos/NathanNT贴图说明.md`。脚本自动导入国际服整个包，**不要**对新版本使用默认 `intl_art.py APK` 或 `--scenery-only`，它们服务于旧版目录。美术子进程对比 `inputs.json` 的 APK 摘要，写新目录及 `art.lock.json`；`audit_art.py` 校验 PNG、图集尺寸/引用、地形、城墙、弹道；`viewer_check.py` 在独立进程用候选数据库实际调用 `sprite_report.placements` 和 `crafted_defenses._season_choices()`，不启动服务器。

- 附件头逻辑路径 → SC6/SCTX、ASTC → 时间轴、层矩阵与裁剪。`art/rendered-sprites/` 含建筑、独立底座、完整塔、空塔、图标等；`reference-sprites/` 含地景和城墙。上版 1763 静态图、591 个已支持主村等级精确命中、20 级城墙。`outsideViewerStyles` 的 Grand Warden Altar、Royal Champion Altar 是上版范围外对象；关注新增项。新增 `ExportNameBase` 需核实它是地面细节还是重复阴影。
- `battle-clips/index.json` 主战斗图集与 `scenery-extra.json` 待机/人物必须分开生成，合并时相同哈希去重，勿覆盖主索引。上版 4177 张主图集、100365 帧、185 个单位 ID、910 个等级组合；建筑废墟 211、转向 44、激活 6。19.32.18 与 19.32.21 的 Season4 全量重建有村庄待机 180 组、8979 帧，合并 4357 张。公共部分 176 组、8835 帧，地狱蜡烛四阶段各 36 帧。旧 Season5 摘要为 181 组、9127 帧，混合季节的增量导出应单列。新增单位检查 `animations.csv`、方向、攻击帧与锚点；不要循环播放装填或库存动画。
- 装备按 `character_items.csv` 的 `IconSWF` 和 `IconExportName` 从同一 APK 导出到 `art/reference-sprites/ui/`。对有 `idle` 标签的导出优先使用待机帧，完整 UI 动画另存到 `art/equipment/`。验收核对 `equipment/index.json`、原包及表摘要、图片完整性和查看器图标解析。19.32.18、19.32.21 各有 45 件未标记废弃的装备，含废弃条目共 64 条，51 个不同图标，另有 3 个未被表引用的同类导出。旧解析目录没有装备索引时，`compare.py` 只比双方都有的层，Atlas 可从对应原包单独补图，不得改动旧锁。
- `DefenderCharacter` 是动画组而非兵种 ID。`DefenderCount`、`DefenderZ` 逐级空白继承首行，区分离塔出战单位。上版箭塔 21、法师塔 17、炸弹塔 13、多管箭塔 5（每塔三人）、超级法师塔 2。`layered/` 全图与 `tower-bodies/` 空塔尺寸相同但像素不同。关闭动画时人物仍在，冻结、被毁时人物随塔。核对 `settings.crew` 和 `actors[crew/...]` 的待机、攻击及朝向。
- 依当前版本明确标注的 `seasonal_defense` 活动季（不能默认选表中最后一季，安装包可能预置未来季）、`seasonal_defense_archetypes`、`seasonal_defense_modules`、`special_abilities` 的 `OverrideSWF` 与 `OverrideExportName` 取精工图。19.32.21 延续项目的 Season4 配置。地狱蜡烛、猎手塔、蛋糕投掷器各四阶段共 12 图；Season5 虽随包发布但不是当前选项，三模块各扣 1 级再相加，阈值 9/18/27；18 本最高第三阶、19 本第四阶；火箭炮四阶为 `capital_mortar_lvl5`，勿拼接阶段号。新季核对门槛、模块 ID、中文名和清空恢复平台。
- `shots.json` 依据投射物定义、方向组和旋转标志生成，某些方向组另有默认图，必须同时保留。上版 547/555；6 个 `dummy_particle`、2 个 `merged_archer_scattershot_projectile_lvl1` 无独立图。核查新增缺图，报告 3D、粒子或混合模式限制，不用网络素材代替。

## 4. 原生与网页是单独门槛

- 对照 `macos/国际服战斗适配层.md`、`macos/Docker国际服验证.md`、`tools/clash-replay/{clash_sim,intl_runtime,verify_intl}.py`。确认目标构建有匹配的 x86_64 库、支持该构建的桥和 worker。只有兼容的受支持接口才能运行；ABI、表注册、文档或桥不匹配即报告阻塞。不要只改白名单、版本号或哈希来冒充兼容，也不要执行未知来源的库。原生缺失不妨碍保留数据和美术结果。
- 给新版增加独立的 `macos/builds/nathannt/<code>`、版本固定输入、`inputsSha256`、启动和验证入口；`macos/intl_docker.zsh` 使用工作区和构建号隔离 Colima 挂载。不要停止或重配用户当前 VM；需要另开时用隔离实例。Mac 运行控制端；Docker 为 `linux/amd64`、无网络、只读输入。现有 `./检查国际服Docker.command` 会重新编译并写入 **19.32.21** 专用目录，不能用于尚未接入的候选包。核对 guest、桥 build、engine/worker 摘要、注册表、三次冷启动一致、空指令零摧毁、不同本数、混编、实时与回放相符、reset 恢复。另用同构建已知录制验证 stars/destruction/finalTick。上游 19.32.4 样例是跨版本控制，不能充当新版已知结果。
- 已有实跑报告可离线匹配，**不等于这次重新跑过**。旧报告没有 `inputsSha256` 时仅接受完全一致的 19.32.18 固定清单。脚本不会将 `nativeBattleVerified` 置真：

```sh
"$PY" -B "$S/native_check.py" "$RUN" macos/builds/nathannt/190032022/verification.json --runtime .tools/intl-inputs/190032022
```

- 参考 `serve_intl.py`，先在新进程选 `game_version.VIEWER_RELEASE` 再 import `serve`。将 `BATTLE_CLIPS`、`REFERENCE_SPRITES`、`Sprites`、`shots.json`、配兵和布局指向同版；`serve.py`、`web/{viewer,inference,settings}.js` 的 native build 条件和 `web/strings.json` 的名称同步检查。启动在空闲的 `127.0.0.1` 端口，不抢已有端口（COCHelper 原生 8795）。只有 worker 冒烟通过后，才验 `/health` 的 build、version、engine、live 和 workers。仅数据模式明确禁用原生功能。
- 新版若增添单位、建筑、精工模块或提示，检查 `web/village-labels.js` 和 `web/strings.json`（法文、英文、简体中文）。切换 `?lang=zh-CN`、`?lang=en`、`?lang=fr` 检查展示；保持游戏内部名称、ID 和存档格式不变。
- 浏览器实际验证：等距视图待机/开关动画、精工选中立即变图、塔顶人物和底座、瞄准与弹道、受损/摧毁、实时下兵、计划回放、暂停拖动、导入导出。上版示例 `?layout=th18-9117ac9f11d4cb08` 的 (23,44) 法师塔和 (23,27) 精工，`?layout=th19-2f03efe41b696c5f` 的 (25,20) 精工。旧版 `macos/builds/nathannt/190032019/th7-live.json` 为 0 星、8%、tick 2336，只用于旧版。用户同意切换前保留旧启动器、服务、数据和素材，回退时只关本次候选服务，使用旧入口。

```sh
.tools/mac-python/bin/python -B -m unittest discover -s tools/village-viewer
.tools/mac-python/bin/python -B -m unittest discover -s tools/clash-replay/tests -p 'test_intl_runtime.py'
node --test tools/village-viewer/test-*.mjs
git diff --check
```
