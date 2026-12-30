# COCHelper

[English](../README.md) · **简体中文** · [Français](README.fr.md)

**[首次部署 Linux VPS（含自动更新）](#vps-quickstart)** · [从 1.0.5 或 1.0.6 完整版迁移](docker-hub.md#stack-migration)

COCHelper 基于 NathanNT Clash Battle Engine，可在 Mac 本机或自己的 Linux VPS 上编辑阵型、验证战斗。当前重点是**国际服 19.32.21（构建 190032022）的家乡村庄**。上游 19.32.4 是另一个参考版本，两者的数据库、运行库和战果不能混用。

**升级到 19.32.21**　构建 `190032022` 的包内内容版本是 `19.32.20`。请成套使用本次导出的数据库、贴图、x86-64 库和适配层。保留 19.32.18 的独立目录和配兵备份。用仓库内的 `nathannt-apk-port` 解析时，新候选目录不会自动切换运行版本。详见[本机验证记录](../macos/国际服19.32.21验证.md)。

原生战斗的部署栏会显示英雄佩戴的装备。暴风战斧从 3 次开始，成功触发后显示剩余次数，耗尽变灰。一次性主动装备与被动装备分别显示状态。

**[19.32.21 运行资源](https://github.com/users/sundxfansky/packages/container/coc_helper/1871357194)** 已在 GHCR 公开。Mac 版可直接[从资源镜像导出经校验的 ZIP](docker-hub.md#mac-runtime)。完整版 Compose 支持跨游戏版本自动升级，独立的 `compose.updater.yaml` 只跟踪同一游戏版本的程序。

<a id="vps-quickstart"></a>

## Linux VPS 首次部署与自动更新

只需一份 [compose.all.yaml](../compose.all.yaml) 即可安装网站、游戏资源和更新器。Docker 会从 GHCR 匿名拉取公开镜像。新服务器无需克隆仓库、上传 APK 或 ZIP，也无需执行 `migrate`。

### 1. 检查服务器

使用能运行 `linux/amd64` 的可信 Linux 服务器，确认 8795 端口空闲，已安装 `curl`、本机 Docker Engine 和支持 `--wait`、[`!override`](https://docs.docker.com/reference/compose-file/merge/#replace-value) 的 [Compose 插件](https://docs.docker.com/compose/install/linux/)。请用管理员账号操作。只有更新器需要通过 Docker 套接字[管理宿主机](https://docs.docker.com/engine/security/#docker-daemon-attack-surface)。

```sh
docker version
docker compose version
docker compose ls -a
docker volume ls --filter name=cochelper
```

如果已有 COCHelper 项目或数据卷，请先看[已有站点切换说明](docker-hub.md#一份-compose-启动网站和自动更新)，保留原配置和数据卷。每个站点只运行一个更新器。

### 2. 在新服务器上安装

通过 SSH 登录 VPS 后，整段复制执行。目录已存在时命令会停止，避免覆盖旧配置。首次启动需要下载并校验资源。

```sh
(
  set -eu
  mkdir -m 700 /opt/cochelper-all
  cd /opt/cochelper-all
  curl -fsSL https://raw.githubusercontent.com/sundxfansky/coc_helper/master/compose.all.yaml -o compose.yaml
  docker compose up -d --wait --wait-timeout 600
  docker compose ps -a
  curl --noproxy '*' -fsS http://127.0.0.1:8795/health
)
```

### 3. 确认启动并访问网站

- `prepare` 导入完成后显示 `Exited (0)` 属于正常情况。`viewer` 和 `updater` 都应显示 `healthy`。
- `/health` 返回 `"live": true` 和 `"engine": "libg"` 表示原生实时战斗已启用。`appVersion` 是程序版本，`resourceVersion` 是游戏资源版本。
- **用 Lucky 反代**　网站只监听 VPS 本机地址。同机 Lucky 使用宿主机网络时，将反代目标设为 `http://127.0.0.1:8795`，在反代侧启用 HTTPS 和访问控制，无需向公网开放 8795。
- **用 SSH 直接访问**　在自己的电脑上执行 `ssh -N -L 127.0.0.1:18795:127.0.0.1:8795 user@vps`，将 `user@vps` 换成实际账号和主机。保持终端打开，访问[简体中文界面](http://127.0.0.1:18795/?lang=zh-CN)。

### 查看更新状态与排查问题

```sh
cd /opt/cochelper-all
docker compose logs --tail 50 prepare viewer updater
docker compose run --rm --no-deps updater status
```

更新器启动时和此后每 10 分钟检查 GHCR 的 `stack-stable`，自动更新程序、美术、装备贴图、游戏数据库、`libg.so` 和更新器自身。新资源会先在独立卷校验，配兵沿用原卷。对战和排队期间暂缓切换，失败时尝试回滚。更新器自身升级由临时容器接替完成。

保留 `compose.yaml`、`compose.override.yaml` 和 `.cochelper-stack.json`。再次启动时，在 `/opt/cochelper-all` 执行 `docker compose up -d --wait --wait-timeout 600`。请勿执行 `down -v`，以免删除数据卷。详见[迁移与回退](docker-hub.md#stack-migration)。

## 用两个 Docker 镜像启动和开发

在空目录下载 [compose.hub.yaml](../compose.hub.yaml)，或直接使用本分支根目录的文件。Docker Compose 会从 [GitHub 容器仓库（GHCR）](https://github.com/sundxfansky/coc_helper/pkgs/container/coc_helper) 匿名拉取程序和运行资源。需要支持 `linux/amd64` 的 Docker 环境，无需另备 APK 或 ZIP。

```sh
docker compose -f compose.hub.yaml up -d --wait --wait-timeout 300
```

已有原始 `COCHelper-Runtime-19.32.21.zip` 时，把它和 [compose.zip.yaml](../compose.zip.yaml) 放在配置文件旁，在 `up` 前加 `-f compose.zip.yaml` 就可复用。使用离线镜像、切换仓库和更新程序的步骤见[发布和升级指南](docker-hub.md)。

打开[村庄](http://127.0.0.1:8795/?lang=zh-CN)。端口占用时可在启动前设置 `export COCHELPER_PORT=18795`，再访问对应端口。导入器校验资源卷后退出，程序只读挂载，配兵保存在独立卷。开发时在源码目录把 `-f compose.dev.yaml` 加在其他 Compose 文件后面，前端改完刷新，Python 改完重启 `viewer`。

推送到 `master` 并通过测试后，GitHub Actions 会把程序发布到 GHCR。资源使用独立标签，更新程序时复用。Docker Hub 已暂停更新。从离线 VPS 安装首次接入时，可用 `python3 hub_vps.py migrate --repository ghcr.io/sundxfansky/coc_helper --use-installed-runtime` 保留 ZIP、资源卷和网关。

已有网站只需[单独加装更新器](docker-hub.md#docker-容器自动更新)时，把 [Compose 文件](../compose.updater.yaml) 和[更新脚本](../tools/deploy/hub_vps.py) 按原路径放进现有 Linux 部署目录，在该目录执行 `docker compose -f compose.updater.yaml up -d --build`。独立容器启动时立即检查 GHCR，以后每 10 分钟检查一次。对战和排队期间暂缓，保留资源卷和配兵卷。切换时网页会短暂中断。更新器有 Docker 管理权限，只在可信服务器上启用。已启用旧版 systemd 更新服务时请先停用旧服务。

### 多人共用 Docker 版

首次访问自动生成游客身份，编号可在**设置**中查看。同一浏览器配置文件下的标签页共用一个游客。服务器为每位游客分别保存配兵，当前浏览器保存阵型、草稿和**我的最近回放**中的 10 场战斗。清除 Cookie 或更换浏览器会得到新身份，请提前导出重要文件。原有共享配兵保留在卷里，由管理员确认归属后再分配。

默认两人可同时实时战斗。每位游客最多占一个战斗或排队名额，轮到时会自动进入准备阶段，也可点击**取消排队**。新版 `compose.hub.yaml` 支持用 `COCHELPER_LIVE_SLOTS` 设置 1 到 8 个实时名额，另留一个进程用于计划推演和回放。游客身份无法验证真实用户，请保留反代的访问控制。Mac 个人版启动方式不变。详见[多用户配置和升级](docker-hub.md#多用户配置和升级)。

## 在自己的 VPS 上用 Docker 部署

部署的是国际服 **8795 原生战斗版**，含村庄编辑器、配兵、计划进攻、实时下兵和回放。建议 Linux x86_64、2 核、至少 2 GiB 可用内存、4 GiB 空闲磁盘。VPS 需已安装支持 `docker compose up --wait` 的 Compose 插件，建议 Docker Engine 28 或更新版本。SSH 用户需能运行 Docker。请先确认服务器可信且 8795 空闲。

1. 在 Mac 上将私有的 `COCHelper-VPS-19.32.21-amd64.tar` 放在 [部署到VPS.command](../部署到VPS.command) 旁边，保持原样。安装包包含程序镜像和私有运行 ZIP。不要提交到 Git、公开分享或上传到镜像仓库。
2. 双击启动器，输入 SSH 别名或 `用户名@主机`，端口可选。也可在仓库根目录运行 `./部署到VPS.command user@vps 22`。SSH 在终端完成认证。启动器会核对目标、传输文件、校验摘要并启动服务。相同安装包再次连接时跳过上传，遇到其他部署或不同的包会停止。已有隧道时用 `./部署到VPS.command --no-tunnel user@vps 22` 只部署并检查服务，避免重复占用本机端口。
3. 保持终端打开，在本机访问 [简体中文界面](http://127.0.0.1:18795/?lang=zh-CN)。按 Ctrl+C 只断开隧道。VPS 上服务持续运行，后续可用 `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18795:127.0.0.1:8795 user@vps` 直接连接。非默认 SSH 端口可加 `-p 端口号`。

**生成离线包或直接部署源码**。如果只有源码，先用下方 Mac 面板导出 `COCHelper-Runtime-19.32.21.zip` 并放到仓库根目录。构建机需有 Docker Compose 和可用的 linux/amd64 构建环境，首次构建会下载官方基础镜像和 Python 依赖。生成离线包时运行 `python3 -B tools/deploy/pack_vps.py`。如果源码和私有 ZIP 已经在 VPS 上，则直接运行 `docker compose build` 再运行 `docker compose up -d --wait`。已有离线包也可在 VPS 上解开外层 tar，进入生成的目录执行 `./start.sh`，无需在 VPS 上拉取镜像或安装 Python、NDK。

**管理与数据**。在 VPS 的 `~/COCHelper-VPS-19.32.21-amd64` 下用 `docker compose ps -a` 看状态，`docker compose logs --tail 50` 排查，`docker compose stop` 停服。导入容器 `prepare` 成功后退出，`viewer` 和 `gateway` 应为 healthy。运行资源只读，配兵保存在 `cochelper_armies` 卷，保留数据时不要用 `down -v`。村庄、链接缓存和最近回放跟随游客、浏览器及站点地址，需长期保留的回放请下载。原 Mac 数据不会自动迁移。

此入口供个人通过 [SSH 隧道](https://man.openbsd.org/ssh.1#L) 使用。VPS 的 Nginx 只[发布到回环地址](https://docs.docker.com/engine/network/port-publishing/)，原生查看器使用独立内部网络，容器不挂载 Docker 套接字。服务没有用户登录，不要把 8795 映射到公网。

## Apple Silicon Mac 一键部署

1. **旧 Mac**：在已配置的 19.32.21 项目中双击 `一键部署.command`，选「导出换机包 → 导出 ZIP」。根目录生成私有的 `COCHelper-Runtime-19.32.21.zip`，同名文件不会被覆盖。仅供自己的设备和 VPS 私下使用。阵型、配兵和回放需要另存。
2. **新 Mac**：准备同版本源码和 Homebrew。打开面板需要 Python 3.9+（可用 Apple Command Line Tools 的 Python）。将可信的 ZIP 原样放在 `一键部署.command` 旁，**不要解压**。双击启动器，选择「本机部署 → 一键部署」。首次联网按需通过 Homebrew 安装 Python 3.12、Docker CLI、Colima、Lima，通过 pip 安装 jsonschema，并初始化专用虚拟机。
3. **部署完成**：点击「打开战斗界面」。运行中保留终端；Ctrl+C 关闭面板及它启动的查看器，不会关闭原已运行的服务。再次双击会复用面板。部署日志可从面板复制、下载，历史文件在 `.tools/deploy/logs/`。资源仅补缺失目录，不覆盖已有数据；如果本地资源残缺，请在新的源码目录导入，不要删除正在使用的目录。

换机包只含 19.32.21 的运行数据、美术、API 34 归档和已固定摘要的 x86-64 适配层。导入后没有 NDK 也能启动 8795；自编译和 `检查国际服Docker.command` 完整验证仍需 NDK 28.2.13676358。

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

在 8795 完成原生战斗后，打开**回放工作室**，可以拖动时间轴、并排对比两次进攻，或在副本中调整指令。请用 19.32.21 换机包中的桥接库，或使用 NDK 28.2.13676358 重新编译。

原生版和数据版的**设置**底部会显示两个版本。**程序版本**从 `1.0.0` 开始，`master` 主线每新增一次提交，末位加一。**资源版本**跟随官方 APK，当前为 `19.32.21`。访问 `/health` 可查看 `appVersion`、`resourceVersion` 和完整提交号 `revision`。

启动器复用服务前，会检查程序版本、提交号、资源版本、简体中文、阵型链接和新版界面。原生版还会检查回放工作室的播放页面和英雄头像操作。如果提示端口已占用，先确认服务是否还在启动。若是旧版 COCHelper，请保存进度，在原终端按 **Ctrl+C** 停止服务，再双击启动器。仅刷新浏览器不会更新后端代码。

**8795 实时战斗中的英雄**　点带闪电的头像释放技能。技能用完后，存活英雄仍有血条。英雄倒地后头像变灰，选中[复苏法术](https://supercell.com/en/games/clashofclans/blog/release-notes/august-update-3/)再点闪动的头像即可复苏。[暴风雪战斧](https://supercell.com/en/games/clashofclans/blog/news/fire-up-the-forge-its-time-for-the-craft-event/)每场最多使用三次，倒计时包含暴风雪持续时间和结束后的两秒冷却。旧离线包缺少精确倒地坐标时会使用最后观测到的位置。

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

## 上游参考版本 · 19.32.4

以下为上游项目的独立说明。使用本项目的国际服 19.32.21 时，请按上面的 Mac 或 Docker 入口操作。

<h1 align="center">
  <img src="../tools/village-viewer/web/playground-logo.svg" width="56" height="56" align="absmiddle" alt="">
  Clash Battle Engine
</h1>

<p align="center">
  <picture>
    <source media="(max-width: 720px)" srcset="images/clash-playground-attack-mobile.gif">
    <img src="images/clash-playground-attack.gif" width="100%" alt="Clash Playground 回放一场对阵 17 级大本营的三星进攻，采用飞盾战神前戏配合树根骑士的打法">
  </picture>
</p>

<p align="center">
  <a href="media/clash-playground-v1-demo.gif"><strong>完整演示（GIF）</strong></a>
  · <a href="media/clash-playground-v1-en.mp4" title="英文有声演示，1 分钟，21 MB">1080p MP4</a>
  · <a href="#在本地运行">快速开始</a>
  · <a href="#参与贡献">参与贡献</a>
  · <a href="../README.md">English</a>
  · <a href="README.fr.md">Français</a>
</p>

在 **Clash Playground** 的[村庄编辑器](../tools/village-viewer/README.zh-CN.md#创建和测试村庄)中设计阵型，实时指挥进攻或提前编排部署顺序，再通过[战斗动画回放](../tools/village-viewer/README.zh-CN.md#战斗动画)查看部队从哪里突破了防线。三种模式均通过更新后的 19.32.4 桥接层调用游戏原生引擎。[建筑大师基地](../tools/village-viewer/README.zh-CN.md#建筑大师基地)和[部落都城](../tools/village-viewer/README.zh-CN.md#部落都城)仍处于实验阶段。

## 在本地运行

### 离线预览

在仓库根目录下使用 Python 3.11 或更高版本启动预览。Windows 用户请将 `python3` 替换为 `py -3`。

```sh
python3 tools/village-viewer/preview.py
```

服务启动后，可打开[17 本部落战阵型 #132（等距视图）](http://127.0.0.1:8788/?layout=th17-76f4e8ad7e7993e8)或[19 本防御阵型 #10（俯视图）](http://127.0.0.1:8788/?layout=th19-2f03efe41b696c5f&view=plan)。点击建筑即可查看详情。将页面加入书签，下次就能直接回到同一个村庄和视图。

[预览模式](../tools/village-viewer/README.zh-CN.md#浏览村庄)用几何图形标记建筑等对象，内置 15 个家乡村庄，涵盖 7 至 19 级大本营。[完整演示](media/clash-playground-v1-demo.gif)展示了加载可选本地美术资源后的战斗效果。

### 编辑阵型和模拟战斗

1. 选择[运行环境](../tools/village-viewer/README.zh-CN.md#启动完整应用)，确认 APK 版本受支持。在 Linux 或 WSL2 上，可使用 Docker 和本地 Android 用户空间归档包。也可以通过 ADB 连接离线的 Android x86-64 虚拟机。
2. 按照[引擎快速入门](../tools/clash-replay/README.zh-CN.md#首次模拟战斗)的步骤，使用 Android NDK r30 编译桥接层并准备游戏数据库。连续运行三次[基准战斗](../examples/reference-19.32.4/result.json)，每次的预期结果都是 **3 星、摧毁率 100%、战斗在第 1316 个逻辑帧结束**。
3. 如果预览服务还在运行，请按 `Ctrl+C` 停止服务，释放端口 8788。

**只使用编辑器**。准备好数据库后，请在同一个 Python 环境中依次运行以下两条命令。

```sh
python3 -m pip install jsonschema==4.25.1
python3 tools/village-viewer/serve.py
```

**使用编辑器并模拟战斗**。请使用下方的 Linux 命令之一，或参阅 [Windows 运行说明](../tools/village-viewer/README.zh-CN.md#android-x86-64-虚拟机)。如果缺少 `jsonschema`，Linux 启动器会自动安装。

```sh
# 在 Linux x86-64 或 WSL2 上使用 Docker 和本地 Android 用户空间归档包
bash tools/village-viewer/run_linux.sh --resident-runtime /path/to/android-api34-x86_64.tar

# 通过 ADB 在离线的 Android x86-64 虚拟机中运行工作进程
bash tools/village-viewer/run_linux.sh --android-serial emulator-5554
```

打开 [Clash Playground](http://127.0.0.1:8788/)。离线阵型库含 [15 个家乡村庄](../examples/villages/)、15 个建筑大师基地和 30 个部落都城阵型，覆盖全部 9 个都城区。可按都城区和等级筛选阵型。建筑大师基地和部落都城的阵型根据公开图片重建，地形、陷阱、城墙和建筑等级均为估计值。游戏资源和提取的数据表都保存在本机。

## 模拟与回放

家乡模式的工作进程只需加载一次原生战斗引擎，之后便可逐个逻辑帧推进每场战斗。实时指挥和预先编排的进攻共用同一套模拟代码。战斗结束后，可以导出记录，查看村庄状态并重放操作。Python 和 C 接口还支持无界面批量模拟、单步推进和按需采集状态，便于开展策略搜索和强化学习实验。详见[常驻模拟引擎指南](../tools/clash-replay/README.zh-CN.md)。

仓库提供桥接层源码和工作进程可执行文件。完整运行环境还需要你在本地提供 `libclash_sim.so`、`libg.so`、Android 系统库及配套的游戏数据。

[示例：通过 API 模拟进攻并打开回放](catalog-replay.zh-CN.md)。[性能基准测试](performance.zh-CN.md)列出了冷启动耗时、预热后的请求延迟、吞吐量和工作进程内存占用，并说明如何复现测试。

<details>
<summary>内部项目与开发历程</summary>

| 项目 | 用途 |
| --- | --- |
| Clash Layout DB | 阵型库收录约 5,000 个阵型，按大本营等级和阵型类型分类。Clash Playground 自带的 [15 个家乡阵型](../examples/villages/)选自该库。 |
| Clash Layout Resolver | 这个内部工具通过已登录的游戏会话获取分享链接中的阵型数据。联网解析工具与模拟器相互独立。本仓库只包含[处理已保存阵型的离线工具](../tools/share-link-resolver/)。 |
| Visual Layout Resolver | 我们利用计算机视觉从截图重建阵型，无需连接游戏。[15 个建筑大师基地和 30 个部落都城阵型](../tools/village-viewer/web/public-plans.json)就是用这种方式制作的。 |
| 进攻策略脚本 | 脚本仅用于离线模拟。我们正在为约 80 种配兵方案开发策略，测试下兵位置和法术施放时机。可以从[等距视角](images/clash-playground-attack.gif)或[俯视视角](images/clash-playground-top-down.png)观看飞盾战神配合树根骑士进攻 17 本阵型。 |
| Clash of Clans | 研究项目记录战斗机制、文件格式和游戏资源。我们为研究过的每个客户端版本保留参考数据。 |
| Clash RL | 我们利用模拟战斗训练强化学习模型，探索 AI 辅助教学。完整的训练流程和模型权重暂未公开。 |

项目最初使用自行开发的确定性 C++ 模拟器。每增加一种兵种或防御设施，就要重新实现并验证相应规则。即使时序只有细微差异，也可能改变战斗结果。早期的 C++ 引擎、查看器和截图保存在 [archive 分支](https://github.com/NathanNT/clash-battle-engine/tree/archive)。

</details>

## 参与贡献

欢迎反馈问题、贡献翻译、修正文档，或改进模拟器和 Clash Playground。

1. **反馈问题或提出建议。** 先查看[已有的议题](https://github.com/NathanNT/clash-battle-engine/issues)，也可以[新建议题](https://github.com/NathanNT/clash-battle-engine/issues/new)。报告问题时，请注明操作系统、使用的模式、复现步骤、预期结果和实际结果。
2. **提交改动。** [将仓库派生到你的账号](https://github.com/NathanNT/clash-battle-engine/fork)（Fork），在自己的仓库中新建分支并将改动推送到该分支。在 GitHub 上点击 **Compare & pull request**，将目标设为 `NathanNT/clash-battle-engine:main`。请说明改动内容，并附上相关议题的链接（如有）。
3. **说明验证方式。** 修改文档后，请检查所改语言版本中的链接。修改代码后，请按需运行 [Playground 测试](../tools/village-viewer/README.zh-CN.md#测试)或[基准战斗](../tools/clash-replay/README.zh-CN.md#首次模拟战斗)，并注明未能测试的部分。

请勿在议题或拉取请求中上传 APK、游戏专有库、提取的游戏资源或个人信息。反馈模拟结果差异时，建议使用[内置村庄](../examples/villages/)提供最小复现示例。

---

本项目为非官方项目，未获 Supercell 认可。详情请参阅 [Supercell 粉丝内容政策](https://supercell.com/en/fan-content-policy/)。

[完整免责声明](DISCLAIMER.zh-CN.md) · [原创代码的 MIT 许可证](../LICENSE)
