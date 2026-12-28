# COCHelper

[English](../README.md) · **简体中文** · [Français](README.fr.md)

COCHelper 基于 NathanNT Clash Battle Engine，可在 Mac 本机或自己的 Linux VPS 上编辑阵型、验证战斗。当前重点是**国际服 19.32.18（构建 190032019）的家乡村庄**。上游 19.32.4 是另一个参考版本，两者的数据库、运行库和战果不能混用。

## 用两个 Docker 镜像启动和开发

将 [compose.hub.yaml](../compose.hub.yaml) 和 [compose.zip.yaml](../compose.zip.yaml) 放在原始 `COCHelper-Runtime-19.32.18.zip` 旁。公开的[程序镜像](https://hub.docker.com/r/dddddongyang/cochelper)可以免登录拉取。Docker 需支持 `linux/amd64`。

```sh
export COCHELPER_REPOSITORY=dddddongyang/cochelper
docker compose -f compose.hub.yaml -f compose.zip.yaml up -d --wait --wait-timeout 300
```

已有离线资源镜像时，运行 `docker load -i runtime-19.32.18-40f9ae7c7bb4.tar.gz`，设置 `export COCHELPER_RUNTIME_REPOSITORY=local/cochelper COCHELPER_RUNTIME_PULL_POLICY=never`，去掉上面的 `-f compose.zip.yaml` 即可。仓库同时提供匹配的资源标签时也可去掉这项。私有仓库先用 `docker login` 登录。详见[发布和升级指南](docker-hub.md)。

打开[村庄](http://127.0.0.1:8795/?lang=zh-CN)。端口占用时可在启动前设置 `export COCHELPER_PORT=18795`，再访问对应端口。导入器校验资源卷后退出，程序只读挂载，配兵保存在独立卷。开发时在源码目录把 `-f compose.dev.yaml` 加在其他 Compose 文件后面，前端改完刷新，Python 改完重启 `viewer`。

配置仓库和令牌后，推送到 `master` 只测试和发布程序。完整资源须按授权范围单独分发。已有 VPS 可用 `python3 hub_vps.py migrate --repository dddddongyang/cochelper --use-installed-runtime` 复用原始 ZIP、资源卷和网关。

## 在自己的 VPS 上用 Docker 部署

部署的是国际服 **8795 原生战斗版**，含村庄编辑器、配兵、计划进攻、实时下兵和回放。建议 Linux x86_64、2 核、至少 2 GiB 可用内存、4 GiB 空闲磁盘。VPS 需已安装支持 `docker compose up --wait` 的 Compose 插件，建议 Docker Engine 28 或更新版本。SSH 用户需能运行 Docker。请先确认服务器可信且 8795 空闲。

1. 在 Mac 上将私有的 `COCHelper-VPS-19.32.18-amd64.tar` 放在 [部署到VPS.command](../部署到VPS.command) 旁边，保持原样。首次安装包约 861 MiB，含程序镜像和私有运行 ZIP。不要提交到 Git、公开分享或上传到镜像仓库。
2. 双击启动器，输入 SSH 别名或 `用户名@主机`，端口可选。也可在仓库根目录运行 `./部署到VPS.command user@vps 22`。SSH 在终端完成认证。启动器会核对目标、传输文件、校验摘要并启动服务。相同安装包再次连接时跳过上传，遇到其他部署或不同的包会停止。已有隧道时用 `./部署到VPS.command --no-tunnel user@vps 22` 只部署并检查服务，避免重复占用本机端口。
3. 保持终端打开，在本机访问 [简体中文界面](http://127.0.0.1:18795/?lang=zh-CN)。按 Ctrl+C 只断开隧道。VPS 上服务持续运行，后续可用 `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18795:127.0.0.1:8795 user@vps` 直接连接。非默认 SSH 端口可加 `-p 端口号`。

**生成离线包或直接部署源码**。如果只有源码，先用下方 Mac 面板导出 `COCHelper-Runtime-19.32.18.zip` 并放到仓库根目录。构建机需有 Docker Compose 和可用的 linux/amd64 构建环境，首次构建会下载官方基础镜像和 Python 依赖。生成离线包时运行 `python3 -B tools/deploy/pack_vps.py`。如果源码和私有 ZIP 已经在 VPS 上，则直接运行 `docker compose build` 再运行 `docker compose up -d --wait`。已有离线包也可在 VPS 上解开外层 tar，进入生成的目录执行 `./start.sh`，无需在 VPS 上拉取镜像或安装 Python、NDK。

**管理与数据**。在 VPS 的 `~/COCHelper-VPS-19.32.18-amd64` 下用 `docker compose ps -a` 看状态，`docker compose logs --tail 50` 排查，`docker compose stop` 停服。导入容器 `prepare` 成功后退出，`viewer` 和 `gateway` 应为 healthy。运行资源只读，配兵保存在 `cochelper_armies` 卷，保留数据时不要用 `down -v`。村庄和链接缓存跟随浏览器及端口，回放请自行下载。原 Mac 数据不会自动迁移。

此入口供个人通过 [SSH 隧道](https://man.openbsd.org/ssh.1#L) 使用。VPS 的 Nginx 只[发布到回环地址](https://docs.docker.com/engine/network/port-publishing/)，原生查看器使用独立内部网络，容器不挂载 Docker 套接字。服务没有用户登录，不要把 8795 映射到公网。

## Apple Silicon Mac 一键部署

1. **旧 Mac**：在已配置的 19.32.18 项目中双击 `一键部署.command`，选「导出换机包 → 导出 ZIP」。根目录生成私有的 `COCHelper-Runtime-19.32.18.zip`，同名文件不会被覆盖。仅供自己的设备和 VPS 私下使用。阵型、配兵和回放需要另存。
2. **新 Mac**：准备同版本源码和 Homebrew。打开面板需要 Python 3.9+（可用 Apple Command Line Tools 的 Python）。将可信的 ZIP 原样放在 `一键部署.command` 旁，**不要解压**。双击启动器，选择「本机部署 → 一键部署」。首次联网按需通过 Homebrew 安装 Python 3.12、Docker CLI、Colima、Lima，通过 pip 安装 jsonschema，并初始化专用虚拟机。
3. **部署完成**：点击「打开战斗界面」。运行中保留终端；Ctrl+C 关闭面板及它启动的查看器，不会关闭原已运行的服务。再次双击会复用面板。部署日志可从面板复制、下载，历史文件在 `.tools/deploy/logs/`。资源仅补缺失目录，不覆盖已有数据；如果本地资源残缺，请在新的源码目录导入，不要删除正在使用的目录。

换机包只含 19.32.18 的运行数据、美术、API 34 归档和已固定摘要的 x86-64 适配层。导入后没有 NDK 也能启动 8795；自编译和 `检查国际服Docker.command` 完整验证仍需 NDK 28.2.13676358。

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

启动器只复用游戏版本匹配且支持简体中文和阵型链接的服务。如果提示端口已占用，先确认服务是否还在启动。若是旧版 COCHelper，请保存进度，在原终端按 **Ctrl+C** 停止服务，再双击启动器。仅刷新浏览器不会更新后端代码。

- **编辑和进攻**：在村庄编辑器选择建筑、等级和朝向，在配兵编辑器中添加兵种、英雄及装备。计划模式先安排下兵时间和位置；实时模式点击「准备进攻」进入侦察，首次下兵或侦察结束后开战。
- **回放和显示**：战斗结束后可下载 JSON，再用「打开回放」载入记录。「等距」视图中的「动画」控制建筑和单位动画；贴图须在本机准备好。详见[贴图说明](../macos/NathanNT贴图说明.md)和[战斗验证记录](../macos/Docker国际服验证.md)。
- **环境与数据**：运行输入、Python 环境和美术位于 `.tools/` 和 `extracts/derived/`，不随 Git 分发。原生运行环境依赖预编译适配层或 Android NDK、API 34 用户态归档和 Docker，不需要启动完整模拟器。独立 Colima 虚拟机位于 `~/.local/share/cochelper/vm`。先按 Ctrl+C 关闭本项目服务，再按需运行 `./检查国际服Docker.command stop` 停止专用虚拟机。

## 解析阵型链接

在 8795 或 8796 主页左侧展开 **阵型链接**，粘贴官方 `OpenLayout` 网页链接、游戏深链或完整 ID，点击 **解析**。可用 `TH19:HV:AAAAVwAAAAH9ssxtQwLJs4UGBw1hyx6N` 试用。面板中的 **导出 JSON** 保存阵型快照，不包含模拟生成的等级。链接只标识阵型，不包含坐标；本功能不登录账号或连接游戏服务器。

默认使用 **本地阵型库**。切换至 **GitHub 公开样例 · NathanNT** 后，按文件索引在线获取上游已发布的样例，不能解析任意新链接。若有获准使用的阵型 API，选择 **自定义 HTTPS 阵型服务**，填写不带查询参数的服务地址，点击 **在线获取**。浏览器发送 `GET <地址>?id=<URL 编码后的完整 ID>`，不带登录凭据，不跟随重定向。服务须允许查看器来源的 CORS 请求，直接返回同一 ID 的快照或坐标 JSON（2 MB、12 秒），未收录返回 404。成功后可切回本地库查缓存，手动导入优先于下载缓存。本地 API 仍只离线解析。

未收录时，点击 **补充阵型 JSON**，选择同一 ID 的已解析快照、包含 `source_resolution` 的 JCL，或坐标文件（不超过 2 MB）。成功加载后缓存在当前浏览器的当前端口。若要两端共用，将导出文件保留原名放入 `extracts/derived/layout-resolution-catalog/layouts/`。本地接口 `POST /api/layout-link` 接收 `{"link":"…"}` 及可选的 `snapshot` 对象；命中返回 `document`，缺坐标返回 HTTP 404 和 `status: unresolved`。

坐标格式：`{"layoutId":"TH…","objects":[{"global_id":1000001,"x":20,"y":20}]}`。请填写完整 ID，列出全部物件在 50×50 地图中的左上角格子（可建范围为 3–46），且有且仅有一个大本营。ID 匹配并不证明文件来自官方。

**从截图生成草稿（测试版，仅 8795）**：链接有效但没有快照时，可点 **在官方游戏中打开**，也可自行在手机上打开链接。截取清晰、无遮挡、能看到整个可建区域的等距编辑画面，在主页点 **截图识别 · 测试版**。依次点击 44×44 可建区域的上、右、下顶点（不含外围边框），核对网格和大本营等级，再点 **开始识别**。降低阈值会增加候选，也会增加误判；如需手动指定大本营，请点击其地基中心。可进入编辑器修正，或导出编辑器 JSON。

识别使用本机 APK 美术，图片不上传，不读取游戏会话。遮挡、隐藏陷阱、相似等级和动画都会影响结果。草稿不写入链接快照缓存，也不能当成官方坐标文件。可用 `node tools/village-viewer/check-photo-layout.cjs` 对查看器生成的截图做回归测试；这不代表官方客户端截图的识别率。

## 用 Codex 迁移新版国际服 APK

[项目 Skill](../.agents/skills/nathannt-apk-port/SKILL.md) 位于 `.agents/skills/nathannt-apk-port/`，随源码一起更新和回滚，无需解压或全局安装。换电脑时，克隆仓库并准备[本地依赖](../.agents/skills/nathannt-apk-port/references/porting.md)。在 Codex 中打开仓库根目录，提供本地 APK 路径，然后输入：

> 使用 `$nathannt-apk-port`，适配我提供的新版国际服 APK，保留旧版本，并完成数据、美术和原生战斗兼容性验证。

候选版本放在 `.tools/apk-ports/` 中，不直接替换当前版本。首次导入没有上一版基准时，跳过版本对比。请分别检查数据、美术、原生回放和实时战斗的验收结果；贴图正常不代表原生引擎兼容。维护约定见 [AGENTS.md](../AGENTS.md)。

## 相关资料

[示例阵型](../examples/villages/) · [数据版说明](../macos/国际服战斗适配层.md) · [查看器与 API（英文）](../tools/village-viewer/README.md) · [上游原生引擎（英文）](../tools/clash-replay/README.md)

上游代码使用 [MIT 许可证](../LICENSE)。本项目为非官方工具，与 Supercell 无隶属关系。
