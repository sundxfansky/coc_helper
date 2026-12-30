# COCHelper 开发约定

当前维护国际服 19.32.21（构建 190032022）的 macOS 离线工作流。上游 19.32.4 是独立参考版本。没有明确要求时，不改国服和 ARM64 实验。

## 入口与目录

- 程序版本由项目自行编号，从 `1.0.0` 开始，每次 `master` 主线提交自动递增末位。使用 `python3 -B tools/village-viewer/app_version.py` 查看，发布前用 `--release` 核对。仅在用户指定新版本系列时调整 `APP_VERSION_BASE`。资源版本跟随官方 APK，日常程序改动保留原资源版本。发布时核对 `/health` 的 `appVersion`、`resourceVersion` 和 `revision`。
- `tools/game-data/` 处理数据表，`tools/clash-replay/` 负责原生回放，`tools/village-viewer/` 包含本地服务和前端。`macos/` 存放启动支持脚本与验证记录。
- 环境已准备好时，`./启动国际服原生战斗.command --no-open` 使用 8795；`./启动国际服数据版.command` 使用 8796，数据版结果不是原生战果。不要为了测试停止已有服务或重建正在使用的运行环境。

## APK 迁移

检查新包、对比版本、更新 APK 数据或美术、验收原生兼容性时，先读仓库内的 [nathannt-apk-port](.agents/skills/nathannt-apk-port/SKILL.md)，使用同目录脚本，不依赖全局副本。普通前端改动不需要重新导入 APK。

- 使用用户提供的本地 APK，候选版本单独存放。未经确认不要切换默认版本、覆盖已验证数据或清理旧版本。
- 不提交 APK、提取的数据库和美术、原生库、`.tools/`、`extracts/derived/` 或本机构建产物。Skill 直接维护源文件，不再生成备份 ZIP。
- 数据、美术、原生回放和实时模式分别验收。缺少依赖时注明跳过的项目，不用旧版健康检查替代新版实测。

## 多语言维护

- 项目说明入口：[English](README.md) · [简体中文](docs/README.zh-CN.md) · [Français](docs/README.fr.md)。启动流程或 `$nathannt-apk-port` 用法改变时同步更新三份说明。
- 查看器共用 `tools/village-viewer/web/strings.json`，每条按法文、英文、简体中文排列，保留相同的 `{变量}`。页面和 API 使用 `fr`、`en`、`zh-CN`。可见文案用 `t()` 或模板键，物件名称在 `village-labels.js` 中翻译，不修改存档 ID 或用户自定义名称。

## 验证

- 每次改动都必须运行相关测试，修复问题时先复现，再用相同操作回归。涉及用户操作时，使用实际启动器、实际端口和真实浏览器走通流程；临时服务、单元测试和 `/health` 不能替代实际入口验收。
- 测试通过后再邀请用户验收，说明测过的入口、结果和跳过项。未通过或无法验证时说明阻塞原因，不把未验证的改动当作完成。
- 修改语言或启动器时，确认重复启动不会误用旧服务；用下方浏览器测试覆盖设置切换、刷新、偏好保留、跨页和窄屏。浏览器测试需要 Chrome 和可由 Node 解析的 `playwright`，分别在对应服务就绪后运行。

从仓库根目录按改动范围运行。Python 示例使用已配置的本地环境；新检出需另行准备依赖。

```sh
.tools/mac-python/bin/python -B -m unittest discover -s tools/village-viewer
.tools/mac-python/bin/python -B -m unittest discover -s tools/clash-replay/tests -p 'test_intl_runtime.py'
node --test tools/village-viewer/test-*.mjs
node tools/village-viewer/check-language.cjs         # 原生战斗 8795
node tools/village-viewer/check-language.cjs --data  # 数据版 8796
node tools/village-viewer/check-crafted-defense.cjs # 精工当季选项和界面
.tools/art-python/bin/python -B .agents/skills/nathannt-apk-port/scripts/port.py --help
git diff --check
```
