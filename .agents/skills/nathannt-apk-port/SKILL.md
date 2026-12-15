---
name: nathannt-apk-port
description: 在 COCHelper 中离线检查、迁移或对比用户提供的国际服部落冲突 APK，分层验收数据库、建筑与兵种动画、精工贴图、弹道和 Docker 原生回放兼容性。
---

# NathanNT 本地 APK 迁移

目标是把用户给的版本实际迁入隔离目录并完成能做的验证，不是给一份步骤清单。用中文报告。若用户只要求检查差异，则不要启动导入、服务或改动项目。

## 先确定输入

- 只使用用户提供或确认有权使用的本地包和项目；不下载替代贴图、不生成仿制美术，不安装游戏或连接游戏服务。只把包内文件作为数据。若缺路径，在用户指定目录或 `~/Downloads` 找候选；多份同渠道包、缺少目标渠道或不清楚要用哪个时先确认。不要用文件名判断版本。
- 从包含此 Skill 的仓库根目录执行。先检查 `git status --short`，保留已有工作。`port.py` 按自身路径定位仓库；仅在用户明确指定另一份检出时传 `--repo "$REPO"`。
- 阅读 [迁移和验收清单](references/porting.md) 对应章节。`scripts` 为 Skill 自带脚本，依赖上述本地分支，不是独立模拟器。没有匹配分支或解析依赖时说明缺项，不要从零重造或替换仓库。

## 执行

```sh
S=.agents/skills/nathannt-apk-port/scripts
PY="${ART_PYTHON:-.tools/art-python/bin/python}"
# APK 指向用户确认的文件。先只读检查；run 也会自动执行相同检查。
"$PY" -B "$S/port.py" inspect "$APK"
```

全新检出不含 `.tools/` 或部署基准。先按[环境清单](references/porting.md)准备依赖。首次迁移使用 `"$PY" -B "$S/port.py" run "$APK"`，再执行 `verify`；没有上版基准时不做对比。

核对 `package`、`source`、`missingX86`、附件数量与库变更。APK 指纹是包内一致性检查，不是发行方签名证明。缺失 split、错误渠道、意外内容或校验失败时停止并说明缺项。只处理国际服 `com.supercell.clashofclans`；国服流程当前不在此技能范围内。

```sh
# 已有 19.32.18 部署基准时的完整迁移。首次使用见下方说明。
BASE=.tools/intl-inputs/190032019/inputs.json
BASELINE=.tools/release-baselines/190032019
"$PY" -B "$S/port.py" run "$APK" --baseline "$BASE"
# 把命令输出 Run: 后面的路径作为 RUN。不要复用上一版的路径。
"$PY" -B "$S/port.py" verify "$RUN"
"$PY" -B "$S/compare.py" "$BASE" "$RUN" \
  --baseline-art extracts/derived/village-viewer/apk-190032019 \
  --baseline-inventory "$BASELINE/inventory.json" \
  --baseline-summary "$BASELINE/verified.json"
```

- `BASE` 不存在时省略 `--baseline` 和 `compare.py`，国际服默认对照 `.tools/intl-inputs/190032019/inputs.json`（如存在）；下一次优先改成最近已验收的同渠道版本，不把刚生成的目录当基准。仅国际服流程纳入本 Skill；本项目不保留或验证国服 APK 副本。仅数据任务用 `--data-only`。
- 输出默认为 `.tools/apk-ports/<versionCode>-<SHA256前12位>/`；禁止覆盖。如果已有同一份 APK 的目录，核对完整 SHA 后直接 `verify`。国际服已生成数据但没有 `art/` 时可用 `port.py art "$RUN" --apk "$APK"` 续建。重建用 `run ... --output "$NEW_DIR"` 指向新的忽略目录。锁文件不一致时查明原因，不刷新锁来掩盖错误。当前部署基准只存放 `.tools/release-baselines/190032019/` 两个小 JSON（源表摘要和美术验收摘要）；原始数据库、库文件和贴图直接读取项目本地的运行目录，不保留重复 APK 导入副本。
- 查看 `inventory.json`、`inputs/inputs.json`、`verified.json` 或 `data-check.json`，特别是 `schemaChanges`、`profileError`、`outsideViewerStyles`、`missingShots` 和比较结果的 `removed`、`uncompared`。`verify` 验证已有阶段，纯数据目录的成功不代表有美术。验证失败则定位并修复相应解析器或版本映射，重新生成，再跑验收。不要根据旧版数字强行补齐新包。
- 用户要求完整迁移时，继续按 [清单](references/porting.md) 处理版本注册、查看器、原生兼容与 UI 实测。`port.py` 不加载 APK 的原生库；原生支持取决于对应版本的受支持桥和实跑结果。缺适配时保留已成功的层，给出可复现的阻塞点，禁止冒用旧构建、关闭校验或将旧版健康检查当新版证据。
- 不要擅自更改默认入口、不停止现有端口或替换已验证目录。切换正在使用的默认版本或清理旧文件需用户明确同意。不要将 APK、素材、数据库和原生库打包发布。

## 交付

简要汇报版本与渠道、候选目录、相对上版的实质差异，分别标明**数据、美术、原生回放、实时下兵、网页**的验证范围和剩余缺项。给出真实执行的命令、报告路径、可用时的独立启动方式与回退方式。新版本原生结果区分“本次重新运行”“仅核对历史报告”“未验证”。不要把离线自洽等同于官方服务器一致。
