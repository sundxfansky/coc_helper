> **当前版本**　[国际服 19.32.21 验证与启动](国际服19.32.21验证.md)。以下为历史版本记录。

# NathanNT 查看器：本地贴图

## 国际服 19.32.18 原生战斗版

运行项目根目录的 `启动国际服原生战斗.command`，浏览器打开 `http://127.0.0.1:8795/`。选择等距视图和“Animations”查看动作。设置中选择自动场景或主村庄即可显示草地、森林和海岸。平面视图保留简图，网格仍可手动打开。原生版使用独立目录 `extracts/derived/village-viewer/apk-190032019/`，无需联网或安装游戏客户端。下文的数据版资源目录另行使用。

| 目录或文件 | 内容 |
| --- | --- |
| `rendered-sprites/buildings/`、`buildings2/` | 建筑、陷阱、墙体连接图。`town_hall_lvl17_t5.png` 来自本地包。 |
| `rendered-sprites/ui/` | APK 内的头像和图标。 |
| `reference-sprites/landscapes/`、`reference-sprites/walls/manifest.json` | 主村地形、背景和墙体锚点。 |
| `battle-clips/index.json` | `actors` 使用 `兵种 ID/等级` 索引，`buildings` 记录转向、废墟和大本营激活片段。`sheets` 给出同目录 PNG 的帧大小、帧率和资源名。 |
| `battle-clips/scenery-extra.json` | 村庄待机图集，单独加载；按建筑名/等级、地狱塔模式或精工名/外观阶段匹配。 |
| `rendered-sprites/buildings_cc/` | 精工火箭炮的四个阶段。另两种精工外观在 `rendered-sprites/buildings/`。 |
| `shots.json` | 投射物编号对应的 SC 名称、方向导出名和旋转标志。 |
| `report.json` | 静态文件清单和提取异常。文件数量与使用同一张图的等级或投射物数不同。 |

### 塔顶驻守单位与独立底座

国际服 19.32.18 主村的 `DefenderCharacter` 是 `animations.csv` 的动画组名，不等于可下兵的角色 ID。按等级读取 `DefenderCount` 和 `DefenderZ`，空白字段沿用该建筑首行；只处理驻塔人物，不把 `DefenceTroopCharacter` 指定的出战单位画在屋顶。覆盖箭塔 21 级、法师塔 17 级、炸弹塔 13 级、多管箭塔 5 级、超级法师塔 2 级，共 58 个等级。多管箭塔为三人，其余每塔一人。

- `rendered-sprites/layered/` 是带人物或独立底座的完整静态图。平面视图、检查器、动画关闭或图集尚未解码时都用它。`tower-bodies/` 同尺寸，只在可以绘制全部驻塔人物时替换完整图。`building_bases.sc` 还补充超级法师塔的岩石底座和部分大本营、兵营、攻城机器工坊、战宠小屋的地面细节。
- `battle-clips/scenery-extra.json` 的 `settings[建筑/等级].crew` 保存站位和动画引用，`actors[crew/动画组]` 复用 APK 的方向图集。站位从原始高度和画面坐标换算，攻击动作按可归属的投射物或光束估算。法师和超级法师的待机素材为单帧，不在待机时循环施法。塔和驻守人物一同冻结或移除，不产生独立战斗单位。
- 在 18 本 `?layout=th18-9117ac9f11d4cb08` 可看到以上五类塔，普通法师塔示例在 (23, 44)。实测截图在 `macos/builds/nathannt/190032019/apk-tower-crews.png`。下面的 `--scenery-only` 也会重新生成这些图层。

### 建筑待机和精工

等距视图在开始战斗前也会播放建筑动画。关闭 Animations、切换平面、开启减少动态效果或隐藏页面会停止待机刷新。进入战斗后按战斗时间取帧，瞄准、激活、战损等状态优先。静态首帧仍用于缺图回退、左栏和点选。当前 `scenery-extra.json` 有 22 类、181 组、9,127 帧，部分等级没有可见的待机变化；非全部游戏特效。不会轮播库存、炮口方向或装填状态。

在 `?layout=th18-9117ac9f11d4cb08` 中点选 (23, 27) 的精工站，或在 `?layout=th19-2f03efe41b696c5f` 中点选 (25, 20)。在左栏 `Crafted defense` 选择后，地图和检查器同步变图。`Visual stage` 是外观阶段，不是平台等级。三项模块分别减去初始的 1 级再求和，达到 9、18、27 时切换到第二、三、四阶段。18 本三项最高各 7 级，19 本可各 10 级。选择 `Empty station` 恢复平台。

提取依据是同一包的 `seasonal_defense → seasonal_defense_archetypes → special_abilities`，按 19.32.18 明确配置的当前 Season4 读取；包内 Season5 是预置未来数据，不能按表格最后一季选择。当前三项为地狱蜡烛、英雄猎杀台和生日蛋糕，每项四阶段；Season5 的火箭炮、迷你亡灵巢和哥布林投掷器不是 19.32.18 当前选项。仅更新这部分时，可在下面的导入命令中加 `--scenery-only`，保留原有战斗索引，之后重启 8795。

### 换新版 APK

使用仓库内的 [Codex Skill `$nathannt-apk-port`](../.agents/skills/nathannt-apk-port/SKILL.md)。给出新版 APK 路径后，在独立的 `.tools/apk-ports/<versionCode>-<摘要前12位>/` 重建、校验并对照上版。19.32.18 的本地对比基准由 `.tools/release-baselines/190032019/` 中的两个摘要和现有运行数据、贴图组成，不随 Git 分发。新版本不会复用 8795 或修改原有目录。`inputs/`、`art/` 通过不代表原生 Worker 已兼容；原生验证按独立构建进行。下节默认命令只用于原来的 19.32.18，不能拿来切换版本。

### 重建本地资源

现有资源已生成。需要重建时，从项目根目录运行以下命令。先退出 8795 服务，保留同一 APK 生成的 `.tools/intl-inputs/190032019`。本机可直接使用已有的 `.tools/art-python/bin/python` 和 `.tools/art/studio`。在其他机器上可用 Python 3.12 环境安装 `numpy opencv-python-headless pillow texture2ddecoder zstandard flatbuffers`，并在 `.tools/art/studio` 放置 SC Studio 源码。当前使用的版本为 `be656dcd12ac88d1ca7986c8985dacb812bf9506`，只调用其 `sc_studio.document` 读取模块。

```sh
PYTHONPATH=.tools/art/studio .tools/art-python/bin/python -B tools/village-viewer/intl_art.py "$HOME/Downloads/Clash_of_Clans_v19.32.18_WeYrKc2VU2BGqLqO.apk"
.tools/mac-python/bin/python -B tools/village-viewer/sprite_report.py .tools/intl-inputs/190032019/game_database --rendered-sprites extracts/derived/village-viewer/apk-190032019/rendered-sprites
./启动国际服原生战斗.command --no-open
```

导入器先比对 APK 的 SHA-256，再从 `assets/base-attachments` 中按附件头的逻辑路径读取 SC6 和 SCTX，解码 ASTC，按照时间轴和变换矩阵合成各层。所有导出图像仅留在本地的忽略目录。静态图按首帧导出，投射物跳过透明帧。转向取样为 24 个角度，部分投射物按飞行方向选择静态帧。战斗轨迹由原生引擎提供，动作切换由查看器根据采样推断。3D 英雄、部分特效和混合模式仍有差异。6 条 `dummy_particle` 和 2 条 `merged_archer_scattershot_projectile_lvl1` 未匹配到独立贴图，沿用查看器原有显示。

## Mac 数据版


运行项目根目录的 `启动国际服数据版.command` 或 `启动国服数据版.command`。在左侧选 17 本，使用等距视图。双击启动器会复用已运行的服务；更换图片后须先停止对应服务再启动。已打包的旧 Mac App 不会自动拾取源码改动。

原作者的 `README.md` 和 `tools/village-viewer/README.md` 说明演示使用可选本地美术；`.gitignore` 排除了 `extracts/derived/`。演示 GIF 不是可直接加载的贴图包。Mac 数据版已把原有的 Sprites 索引接到场景、编辑器、景观和动画资源接口，无需启动 APK。动画资源接口不生成战斗轨迹。

## 放置位置

以下均相对项目的 `extracts/derived/village-viewer/`。请使用自己提供或获授权的图片。

| 相对路径 | 用途 |
|---|---|
| `rendered-sprites/buildings/town_hall_lvl17_t5.png` | 17 本静态图。数据模式下优先，建议透明背景。也可用 `--rendered-sprites` 指定另一根目录。 |
| `reference-sprites/buildings/town_hall_lvl17_t5.png` | 本次从用户所附截图左栏裁切的低分辨率示例。丢入上一行同名高清图即可覆盖，无须删除示例。 |
| `assets/images/home/buildings/town-hall/normal/level-17.png` | 等级图库备用路径，根目录由 `--sprite-archive` 指定；缺等级时可能使用相邻等级。 |
| `reference-sprites/walls/manifest.json` 和同目录图片 | 墙体连接、拐角；仅放单格图不能定义各种连接姿态。 |
| `reference-sprites/landscapes/home.png` 和 `home-detail.png` | 成对加载的场景装饰；基本菱形草地由网页绘制。 |
| `reference-sprites/ui/`、`reference-sprites/actors/` | 完整版的图标和角色静态图。离线数据版不提供完整下兵面板。 |
| `battle-clips/index.json` 与索引对应的帧图集 | 完整版动画；也可用 `actors-extra.json`、`scenery-extra.json`、`models-extra.json`。 |

## 生成主村静态图匹配表

在项目根目录执行：

```sh
.tools/mac-python/bin/python -B tools/village-viewer/sprite_report.py .tools/intl-inputs/190032019/game_database
.tools/mac-python/bin/python -B tools/village-viewer/sprite_report.py .tools/CoC-CN-19.100.1/game_database
```

结果为贴图目录下的 `home-sprites-190032019.csv` 和 `home-sprites-191000001.csv`。只列数据版支持的主村摆放物件，不包括动画、兵种、战损状态或完整墙体变体。`missing` 表示未匹配，`export`、`reference`、`archive`、`neighbor` 分别为指定渲染图、参考图、等级图库、邻近等级。统计按文件名匹配，不表示已解码检查每张图片。各版本可通过不同的 `--rendered-sprites` 指向各自的图库。

名称来自对应版本的 `game_database`：用当前等级的 `SWF`（为空则取首行）文件主名作为目录，`ExportName` 或 `ExportNameDefault` 作为文件主名。`sc/buildings.sc` 是逻辑引用，不意味着 APK 有这个同名文件。`game_database/assets/fingerprint-catalogue.jsonl` 仅为清单。
