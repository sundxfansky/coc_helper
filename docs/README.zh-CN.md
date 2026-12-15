# COCHelper

[English](../README.md) · **简体中文** · [Français](README.fr.md)

COCHelper 是基于 NathanNT Clash Battle Engine 的 macOS 离线阵型编辑和战斗验证工具。当前重点是**国际服 19.32.18（构建 190032019）的家乡村庄**。上游 19.32.4 是另一个参考版本，两者的数据库、运行库和战果不能混用。

## 第一次打开

只想查看阵型时，用 Python 3.11 或更高版本在仓库根目录运行：

```sh
python3 tools/village-viewer/preview.py
```

打开 [简体中文离线预览](http://127.0.0.1:8788/?lang=zh-CN)，可浏览 15 个示例阵型，切换等距和俯视视图，点击物件查看详情。预览不需要 APK 或 Docker，也不提供原生战斗。完整功能需另行准备本地环境。

## 切换界面语言

点击齿轮，选择 **Settings → Language → 简体中文 → Apply**。浏览器会记住选择，主页、村庄编辑器和配兵编辑器共用该设置。默认语言为英文；网址中的 `?lang=zh-CN`、`?lang=en` 或 `?lang=fr` 优先于已保存的选择，不会直接改写偏好。切换语言会重新加载页面，请先结束战斗并保存修改。

## 在已配置的 Mac 上运行

| 模式 | 项目根目录入口 | 用途 |
| --- | --- | --- |
| [原生战斗 · 8795](http://127.0.0.1:8795/?lang=zh-CN) | [启动国际服原生战斗.command](../启动国际服原生战斗.command) | 计划进攻、实时下兵、回放与战果核对 |
| [数据版 · 8796](http://127.0.0.1:8796/?lang=zh-CN) | [启动国际服数据版.command](../启动国际服数据版.command) | 编辑阵型和 18 本近似对照，不是原生战果 |
| 运行环境检查 | [检查国际服Docker.command](../检查国际服Docker.command) | 完整测试会重新构建，运行前先关闭本目录的原生服务 |

双击启动器后，等待 Docker 和参考战斗自检完成。浏览器存储按端口隔离；从旧目录的 8794 或其他端口迁移阵型、回放时，请先导出 JSON，再到新页面导入。

启动器只复用游戏版本匹配且能显示简体中文的服务。如果提示端口已占用，先确认服务是否还在启动。若是旧版 COCHelper，请保存进度，在原终端按 **Ctrl+C** 停止服务，再双击启动器。仅刷新浏览器不会更新后端代码。

- **编辑和进攻**：在村庄编辑器选择建筑、等级和朝向，在配兵编辑器中添加兵种、英雄及装备。计划模式先安排下兵时间和位置；实时模式点击「准备进攻」进入侦察，首次下兵或侦察结束后开战。
- **回放和显示**：战斗结束后可下载 JSON，再用「打开回放」载入记录。「等距」视图中的「动画」控制建筑和单位动画；贴图须在本机准备好。详见[贴图说明](../macos/NathanNT贴图说明.md)和[战斗验证记录](../macos/Docker国际服验证.md)。
- **环境与数据**：运行输入、Python 环境和美术位于 `.tools/` 和 `extracts/derived/`，不随 Git 分发。原生运行环境依赖 Android NDK、API 34 用户态归档和 Docker，不需要启动完整模拟器。独立 Colima 虚拟机位于 `~/.local/share/cochelper/vm`。先按 Ctrl+C 关闭本项目服务，再按需运行 `./检查国际服Docker.command stop` 停止专用虚拟机。

## 用 Codex 迁移新版国际服 APK

[项目 Skill](../.agents/skills/nathannt-apk-port/SKILL.md) 位于 `.agents/skills/nathannt-apk-port/`，随源码一起更新和回滚，无需解压或全局安装。换电脑时，克隆仓库并准备[本地依赖](../.agents/skills/nathannt-apk-port/references/porting.md)。在 Codex 中打开仓库根目录，提供本地 APK 路径，然后输入：

> 使用 `$nathannt-apk-port`，适配我提供的新版国际服 APK，保留旧版本，并完成数据、美术和原生战斗兼容性验证。

候选版本放在 `.tools/apk-ports/` 中，不直接替换当前版本。首次导入没有上一版基准时，跳过版本对比。请分别检查数据、美术、原生回放和实时战斗的验收结果；贴图正常不代表原生引擎兼容。维护约定见 [AGENTS.md](../AGENTS.md)。

## 相关资料

[示例阵型](../examples/villages/) · [数据版说明](../macos/国际服战斗适配层.md) · [查看器与 API（英文）](../tools/village-viewer/README.md) · [上游原生引擎（英文）](../tools/clash-replay/README.md)

上游代码使用 [MIT 许可证](../LICENSE)。本项目为非官方工具，与 Supercell 无隶属关系。
