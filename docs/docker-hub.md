# Docker 部署、发布和升级

本分支对应国际服 19.32.21（构建 190032022）。程序和运行资源使用 [GHCR](https://github.com/sundxfansky/coc_helper/pkgs/container/coc_helper) 的独立标签。[19.32.21 资源镜像](https://github.com/users/sundxfansky/packages/container/coc_helper/1871357194) 支持匿名拉取。完整版 `compose.all.yaml` 可以跨游戏版本更新整套镜像。已有 1.0.5 或 1.0.6 完整版先按[一次性迁移](#stack-migration)接入。独立更新器和离线部署沿用原来的同版本更新方式。

**本地构建**　把私有的 `COCHelper-Runtime-19.32.21.zip` 放在仓库根目录。在 8795 空闲的机器上依次执行 `docker compose -p cochelper-193221 build` 和 `docker compose -p cochelper-193221 up -d --wait`。如需本版 ZIP，可按下方 [Mac 导出步骤](#mac-runtime)从资源镜像获取。

| 标签 | 用途 | 什么时候更新 |
| --- | --- | --- |
| `app-19.32.21` | 跟踪兼容官方资源 19.32.21 的最新程序 | 通过检查的 `master` 推送 |
| `app-v1.0.6` | 固定到兼容 19.32.21 的 COCHelper 1.0.6 | 每个新版本有自己的标签 |
| `app-<40 位提交号>` | 同一个程序镜像的提交标签，用于指定版本 | 随程序一起发布 |
| `runtime-19.32.21-4df7de78aa68` | 资源导入器和已验证的 ZIP，含数据库、美术、API 34 文件、x86-64 运行库和适配层 | 首次迁移或资源版本变更时单独发布 |
| `updater-<16 位摘要>` | 单文件部署的更新器，内置 Docker 客户端、Compose 和匹配的配置 | 更新脚本、构建配方或总配置变更时单独发布 |
| `stack-stable`、`stack-<40 位提交号>` | 完整版发布清单，只含程序、资源、更新器的 SHA-256 摘要及版本信息 | 发布流程完成全部检查后更新 |

## 一份 Compose 启动网站和自动更新

在可信的 Linux VPS 上，只需将 [compose.all.yaml](../compose.all.yaml) 原样下载为专用目录中的 `compose.yaml`。三个服务都使用公开镜像，无需克隆代码、上传 ZIP、构建镜像或在宿主机安装 Python。请使用本机 Docker Engine、支持 `--wait` 和 [`!override`](https://docs.docker.com/reference/compose-file/merge/#replace-value) 的 Compose 和能运行 `linux/amd64` 的主机。只有 `updater` 挂载 Docker 套接字，拥有[宿主机管理权限](https://docs.docker.com/engine/security/#docker-daemon-attack-surface)。只允许受信管理员写入部署目录。不要在主目录、源码目录或含有 `.env` 的目录中启动。

**从已有安装切换前**，先执行 `docker compose ls -a` 和 `docker volume ls --filter name=cochelper` 检查项目和数据卷。每个站点只留一个更新器。

- 只启动了旧版 `cochelper-updater-updater-1` 时，执行 `docker stop cochelper-updater-updater-1`，再按下方步骤启动。无需移除旧容器或更改 Lucky。
- 默认双镜像项目同样使用 `cochelper-local_runtime` 和 `cochelper-local_armies`。先备份配兵，等待对战、排队和更新结束，停用旧更新器。已在运行的站点也可以继续使用[独立更新器](#docker-容器自动更新)。
- 使用离线安装的 `cochelper_armies`、其他项目名、自定义端口或独立网关时，请保留原目录，按[独立更新器](#docker-容器自动更新)接入。总配置不会自动迁移其他项目的卷。请勿执行 `down -v`。

**首次部署**时用管理员账号执行以下命令。目录已存在时会停止，避免覆盖现有文件。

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

`prepare` 导入或复核资源后显示 `Exited (0)`。等 `viewer` 显示 `healthy` 后，`updater` 开始检查 GHCR。网站只监听宿主机的 `127.0.0.1:8795`，同主机使用宿主机网络的 Lucky 可继续转发至 `http://127.0.0.1:8795`。如果没有响应，在部署目录运行 `docker compose ps -a` 和 `docker compose logs --tail 50 prepare viewer updater`。

更新器在启动时和此后每 10 分钟检查 GHCR 上的 `stack-stable`。它从同一份清单取得程序、资源和更新器的不可变镜像摘要，核对游戏构建号、版本、提交号和 ZIP 校验值。只有同一个 GHCR 仓库中的镜像可用于更新。允许向上游发布的维护者可以更换拥有 Docker 权限的更新器，只在信任该发布渠道时启用。

- 美术、装备图标、数据库和 `libg.so` 随资源包一起更新。资源包变更时，临时 `prepare` 先把新包导入按 ZIP 摘要命名的独立卷。即使游戏构建号没有变化，原目录也会保留。导入期间旧站继续运行。
- 检查前和切换前都会确认没有实时对战和排队。切换程序或资源会短暂重建 `viewer`，保留原配兵卷并把它挂到对应游戏构建的目录。更新器会核对实际挂载、网页、原生引擎、版本号、提交和工作进程数。
- 更新器变化时，临时管理容器接替旧进程，等待新更新器通过健康检查。只更新更新器时，查看器保持运行。切换失败会尝试恢复上一个组合，并拦下同一失败版本。临时容器结束后自动退出。
- 资源镜像仍需由维护者提前发布并在工作流中登记。单独上传 ZIP 或修改某一个镜像标签不会触发整套升级。旧资源卷保留供回退，升级前为镜像和解压后的资源预留磁盘空间。

<a id="stack-migration"></a>

### 从 1.0.5 或 1.0.6 完整版接入

旧版只检查程序标签，无法自己跨到新通道。以下命令只适用于使用原版完整配置、在专用目录中以 `compose.yaml` 启动的站点。请以原部署管理员身份在实际安装目录执行。先备份配兵，确认没有正在进行的对战、排队和未完成的旧版更新。保留原 `compose.yaml`、`compose.override.yaml` 和 `.cochelper-hub.json`。不要运行 `down -v`。

```sh
(
  set -eu
  cd /opt/cochelper-all
  docker compose ps -a
  curl --noproxy '*' -fsS http://127.0.0.1:8795/health
  test ! -e compose.next.yaml
  curl -fsSL https://raw.githubusercontent.com/sundxfansky/coc_helper/master/compose.all.yaml -o compose.next.yaml
  docker compose -f compose.next.yaml run --rm --no-deps updater migrate
  docker compose logs --tail 30 updater
)
```

`migrate` 用新镜像接管原项目，先固定现有查看器和资源，再替换更新器。它会检查原始配置、项目标识、端口、挂载和旧版状态。遇到自定义配置或有其他更新正在执行时会停止。若因对战忙而退出，空闲后在同一目录重跑 `docker compose -f compose.next.yaml run --rm --no-deps updater migrate`。接入完成后，更新器会自行下载并校验新资源。请等待检查结束再查看状态。使用自定义项目名时沿用原来的 `-p 项目名`。如使用 `compose.all.yaml` 原名启动，日常管理需显式指定 `-f compose.all.yaml -f compose.override.yaml`。

### 版本检查与回退

```sh
cd /opt/cochelper-all
docker compose logs --tail 30 updater
docker compose run --rm --no-deps updater status
curl --noproxy '*' -fsS http://127.0.0.1:8795/health
```

`status` 中的 `current` 是最近通过验证的整套版本，`volume` 是当前资源卷。`previous` 记录上一个组合，`pending` 表示切换尚未完成，`blocked` 标记已撤下的发布。首次跨版本迁移后，前一版使用新更新器搭配旧程序和旧资源。部署界面中已退出的 `prepare` 可能仍显示首次导入的版本，请以 `status` 与运行中查看器的 `/health` 为准。

将命令中的 `status` 换成 `update` 可立即检查，`rollback` 会退回上一个组合并暂时屏蔽撤下的发布，`retry` 可主动重试。切换中断后更新器会读取事务记录并尝试恢复，必要时可手动运行 `update`。使用一次性容器执行这些命令，避免在会被替换的管理进程内执行。用 `docker compose stop updater` 暂停定期检查，`docker compose start updater` 恢复。

保留自动生成的 `compose.override.yaml`、`.cochelper-stack.json` 和原配置。重新启动时在原目录运行 `docker compose up -d --wait --wait-timeout 600`，让 Compose 自动加载覆盖文件。调整检查间隔或对战容量时，在启动命令前加 `COCHELPER_UPDATE_INTERVAL=300 COCHELPER_LIVE_SLOTS=2`，范围分别为 60 到 86400 秒、1 到 8 场。使用总配置时无需安装下文的独立更新器。

## 立即运行和本地开发

准备 Docker 和支持 `linux/amd64` 的 Compose 环境。Apple Silicon 需要 x86-64 模拟。程序和资源有三种搭配方式。

**首次启动**。只需下载 [compose.hub.yaml](../compose.hub.yaml) 或使用 `master` 根目录下的同名文件。在空目录运行以下命令即可下载配置和两个公开镜像。已有配置时跳过第一行。

```sh
curl -fsSLO https://raw.githubusercontent.com/sundxfansky/coc_helper/master/compose.hub.yaml
docker compose -f compose.hub.yaml up -d --wait --wait-timeout 300
docker compose -f compose.hub.yaml ps -a
```

**本地已有原始 ZIP**。将 [compose.hub.yaml](../compose.hub.yaml) 和 [compose.zip.yaml](../compose.zip.yaml) 放在 `COCHelper-Runtime-19.32.21.zip` 旁。导入器使用与查看器相同的程序镜像，只读挂载 ZIP 并核对 SHA-256。也可用 `COCHELPER_RUNTIME_ZIP` 指定文件路径。

```sh
export COCHELPER_REPOSITORY=ghcr.io/sundxfansky/coc_helper
docker compose -f compose.hub.yaml -f compose.zip.yaml up -d --wait --wait-timeout 300
```

**本地已有完整资源镜像**。先加载离线包，再指定本地资源仓库。此模式禁用资源拉取，程序仍从公开仓库获取。

```sh
docker load -i runtime-19.32.21-4df7de78aa68.tar.gz
export COCHELPER_REPOSITORY=ghcr.io/sundxfansky/coc_helper
export COCHELPER_RUNTIME_REPOSITORY=local/cochelper
export COCHELPER_RUNTIME_PULL_POLICY=never
docker compose -f compose.hub.yaml up -d --wait --wait-timeout 300
```

手里已有旧版 `compose.hub.yaml` 时，可在同一目录设置 `export COCHELPER_REPOSITORY=ghcr.io/sundxfansky/coc_helper`，沿用项目名、端口和原来的卷。确认没有进行中的战斗再启动。程序和资源分开托管时另设 `COCHELPER_RUNTIME_REPOSITORY`。私有 GHCR 包先用 `docker login ghcr.io` 登录。从离线模式切回公开仓库时，执行 `unset COCHELPER_RUNTIME_PULL_POLICY COCHELPER_RUNTIME_REPOSITORY COCHELPER_REPOSITORY`。

下列命令默认使用两个公开镜像。ZIP 模式请在所有命令的 `-f compose.hub.yaml` 后保留 `-f compose.zip.yaml`。离线镜像模式请保留环境变量。

访问 [http://127.0.0.1:8795](http://127.0.0.1:8795/?lang=zh-CN)。端口已占用时，在启动前设置 `export COCHELPER_PORT=18795` 并使用对应端口。两套环境并行时，另加 `-p cochelper-dev`，后续命令使用相同的项目名。启动时 `prepare` 校验 ZIP，首次导入到专用卷，完成后显示 `Exited (0)`。程序 `viewer` 应为 `healthy`，资源卷只读，配兵卷单独持久化。浏览器中的阵型和回放请另行导出。停服用 `docker compose -f compose.hub.yaml down`，保留卷时不要加 `-v`。

**要改代码**，请在源码根目录叠加 [compose.dev.yaml](../compose.dev.yaml)。本地 `tools/` 会以只读方式覆盖镜像内的同名目录。Docker 引擎需要能访问这个目录。改网页后刷新，改 Python 后重启。

```sh
docker compose -f compose.hub.yaml -f compose.dev.yaml up -d --wait --wait-timeout 300
docker compose -f compose.hub.yaml -f compose.dev.yaml restart viewer
```

**要只更新程序**，尚未启用自动更新时运行下面两条命令。已接入[容器更新器](#docker-容器自动更新)的站点用下方的 `updater update` 命令，避免绕过已保存的镜像版本。开发模式下保留两个 `-f`，以便继续使用本地代码。请选择与 19.32.21 资源匹配的程序版本，预先设置 `export COCHELPER_APP_TAG=app-v1.0.6` 或 `export COCHELPER_APP_TAG=app-完整提交号`。恢复跟踪用 `unset COCHELPER_APP_TAG`。

```sh
docker compose -f compose.hub.yaml pull viewer
docker compose -f compose.hub.yaml up -d --no-deps --wait --wait-timeout 300 viewer
```

<a id="mac-runtime"></a>

### 在 Mac 上获取运行资源

在已连接 Docker 的终端中进入本版项目根目录。下面的命令从停止状态的容器复制 ZIP，校验完整 SHA-256 后写入仓库根目录，遇到同名文件会停止。再双击 `一键部署.command`。自编译原生适配层仍需 NDK。

```sh
runtime_repo="${COCHELPER_RUNTIME_REPOSITORY:-${COCHELPER_REPOSITORY:-ghcr.io/sundxfansky/coc_helper}}"
if [ "${COCHELPER_RUNTIME_PULL_POLICY:-missing}" != never ]; then
  docker pull --platform linux/amd64 "${runtime_repo}:runtime-19.32.21-4df7de78aa68"
fi
python3 -B tools/deploy/images.py export-runtime "$runtime_repo"
```

## 多用户配置和升级

更新程序镜像后，Docker 版会自动启用游客模式。已有部署可以沿用原资源镜像、配兵卷和 8795 端口。首次切换前请备份配兵卷，保留原浏览器的站点数据。通过 Lucky 访问时继续使用原来的 Host、Origin 和访问控制设置，透传 Cookie 与 Set-Cookie，关闭页面和 API 缓存。HTTPS 入口请让反代按实际协议设置 `X-Forwarded-Proto: https`，这样服务器会给游客 Cookie 加上 `Secure`。

| 功能 | 使用方式和数据归属 |
| --- | --- |
| 游客 | 首次打开页面自动签发有效期一年的 Cookie，打开页面时续期。同一浏览器配置文件中的标签页共用身份。需要分开使用时，请用不同浏览器配置文件。清除 Cookie 会创建新游客，设置中的编号不能用来登录。 |
| 配兵 | 家乡、建筑大师基地和部落都城各自保存，每位游客每种村庄最多 100 套。签名密钥和配兵都在 `armies` 卷里，请一起备份和恢复。 |
| 阵型 | 当前浏览器按游客保存阵型、草稿和防守设置。首次升级时，浏览器会把原有的本地阵型和草稿归给首次访问的游客。 |
| 回放 | 进攻面板的“我的最近回放”保留本浏览器中当前游客最近完成的 10 场计划或实时战斗，支持重新播放、下载和删除。工作室的私有记录按游客隔离。主动生成的分享链接可供持有者查看，分享者可以撤销链接。临时链接和工作室内存记录会在服务重启后失效。 |
| 名额 | 同一游客只能有一场实时战斗或一个排队位置。默认两场并发，最多 16 人排队。按加入顺序自动进入准备阶段，取消后重新加入会排到队尾。普通推演与回放仍可使用额外的进程。 |
| 回收 | 结束战斗、取消排队或离开页面时释放名额。若浏览器未能发送退出请求，连续收不到心跳时，排队 20 秒、准备或运行 60 秒、暂停 300 秒后回收。 |

旧版共享配兵没有游客编号，升级时保留原文件并从游客列表隐藏。管理员确认归属后，可在配兵卷内把选定的 `<配兵编号>.json` 复制到 `guests/<游客完整编号>/armies/`。建筑大师基地和部落都城保留各自的 `builder/` 和 `capital/` 子目录。接收方可在设置中展开游客信息获取完整编号，先保存一套配兵建立对应目录。复制时保留原文件、原文件名和权限，跳过同名目标。不要分发整个卷或其中的 `.signing-key`。

在新版 `compose.hub.yaml` 所在目录的 `.env` 里设置 `COCHELPER_LIVE_SLOTS=2` 可调整同时开战人数，允许 1 到 8。每增加一个名额，程序都会多启动一个原生进程。小内存机器可先调为 1。更改前先看 `/health` 的 `liveBusy`，等它为 `false` 再重建程序容器。

```sh
docker compose -f compose.hub.yaml up -d --no-deps --wait --wait-timeout 300 viewer
curl -fsS http://127.0.0.1:8795/health
```

`liveSlots`、`liveActive`、`liveWaiting` 分别表示容量、已占用和排队数。启动战斗或队列非空时 `liveBusy` 为 `true`，VPS 更新器会暂缓切换程序。使用旧版 VPS 更新器管理的安装目录可以直接沿用默认值，保留其原始 Compose 文件。独立 API 客户端先请求首页并保留 Cookie。排队时 `POST /api/live` 返回 HTTP 202、`id`、`status=queued` 和从 1 开始的 `position`。每秒向 `/api/live/<id>/step` 提交一次空 JSON 对象，直到 HTTP 200 返回可操作的战斗。向同一路径提交 `{"control":"close"}` 可取消。

开发者可以在空闲的双名额 Docker 测试实例运行 `node tools/deploy/check-guests.cjs`。需要本机 Chrome 和 Node 可加载的 Playwright。可用 `COCHELPER_TEST_PORT` 指定本机映射端口。测试会写入一份测试配兵，加 `--expiry` 会额外验证约五分钟的真实断线回收。

## 在 GitHub 发布镜像

程序版本从 [APP_VERSION_BASE](../APP_VERSION_BASE) 记录的 `1.0.0` 起算。每个 `master` 主线提交自动增加一个修订号，合并提交计一次，同一提交重复构建沿用原号。需要按项目安排开始新系列时，把基准改为更高的版本号，例如 `1.1.0`。发布使用完整 Git 历史和干净工作区，可用 `python3 -B tools/village-viewer/app_version.py --release` 核对。未提交的源码会标为 `-dev`，缺少完整历史或用开发挂载覆盖镜像时默认显示 `local`。

在设置页或 `/health` 核对 `appVersion`（程序版本）和 `resourceVersion`（官方 APK 版本）。`revision` 指向程序提交，原生版保留原有的 `version` 和 `build` 资源标识。发布镜像不会直接更新正在运行的服务。

[发布工作流](../.github/workflows/publish-app.yml)只在 `sundxfansky/coc_helper` 的 `master` 上发布。它通过短期 `GITHUB_TOKEN` 写入 GHCR，权限为 `contents: read` 和 `packages: write`。不需要 Docker Hub 凭据。请只给受信维护者修改工作流和推送到该分支的权限。

使用经核验的本地 ZIP 在隔离目录构建资源镜像。此版本的 ZIP SHA-256 为 `4df7de78aa68c232d29a2ac425ad9a0edcfad27190970fb6a47910879ea36bec`。已核验的 GHCR 镜像摘要为 `sha256:90cc4517753868ff5753faed4562334c3aae100aa5b981b6d88cb950eeea77a4`。确认分发授权后才能单独发布资源，合入 `master` 前核对远程摘要与工作流及 Compose 配置一致。日常发布使用 NDK 28.2.13676358 编译并核验 19.32.21 桥接库。先验证 Compose 启动、原生战斗、实时下兵、回放和 19 本驻军，再发布程序镜像与更新标签 `app-19.32.21`。

修改 `tools/deploy/` 中的 `stack_update.py`、`stack_release.py`、`hub_vps.py`、更新器构建文件或 `compose.all.yaml` 后，执行 `python3 -B tools/deploy/updater_tag.py --write` 并提交更新后的总配置。发布工作流校验标签，按需构建 `linux/amd64` 和 `linux/arm64` 更新器，再检查匿名拉取及内置 Compose。网站和资源仍使用 `linux/amd64`。

最后，工作流核对三份镜像的身份，在全新 Compose 项目中验证接入后的固定摘要。检查通过后生成只含标签的清单镜像，先推送 `stack-<提交号>`，核对当前主线，再更新 `stack-stable` 并匿名复查。不要把某个组件的镜像直接标成 `stack-stable`。

### 手动发布到自己的 GHCR 仓库

将示例仓库替换为你有权发布的 GitHub 仓库小写路径。使用已登录的 Docker 会话，或省略 `--use-docker-login`，按隐藏提示输入有发布权限的令牌。不要把令牌写进配置文件、命令历史或聊天。GitHub 新建容器包默认私有，需要匿名拉取时，在 [Package settings](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility) 中将包设为公开。可见性适用于该包的全部标签。

```sh
export COCHELPER_REPOSITORY=ghcr.io/yourname/cochelper
docker login ghcr.io
python3 -B tools/deploy/images.py build-app "$COCHELPER_REPOSITORY" --revision "$(git rev-parse HEAD)" --ndk "$ANDROID_HOME/ndk/28.2.13676358"
python3 -B tools/deploy/images.py push-app "$COCHELPER_REPOSITORY" --use-docker-login
```

### 单独发布完整资源

仅在有权再分发所含第三方库和美术时使用。将已验证的 `COCHelper-Runtime-19.32.21.zip` 放在项目根目录，或用 `--zip` 指定文件。脚本在构建和推送前都会检查资源内容。若程序和资源需要不同访问权限，请分包管理，或用本地 ZIP。

```sh
python3 -B tools/deploy/images.py build-runtime "$COCHELPER_REPOSITORY"
python3 -B tools/deploy/images.py push-runtime "$COCHELPER_REPOSITORY" --use-docker-login --confirm-redistribution
```

同时发布两个镜像时可用 `push-release`，它按资源、程序提交、程序更新标签的顺序推送。Docker 虚拟机离线时，可安装 [crane](https://github.com/google/go-containerregistry/tree/main/cmd/crane) 并加 `--via-crane`，预留约 1 GiB 临时空间。`--visibility` 和 `--create-public` 仅供旧的 Docker Hub 手动发布流程使用。

## Docker 容器自动更新

本节仅供已经有网站、只想增加独立更新器的用户使用。新站点推荐[一份 Compose 启动网站和自动更新](#一份-compose-启动网站和自动更新)。

Linux 部署可单独启动 `cochelper-updater` 项目。推送到 `master` 后，GitHub Actions 通过测试并发布新版。更新容器在启动时和之后每 10 分钟拉取一次 `ghcr.io/sundxfansky/coc_helper:app-19.32.21`。镜像摘要相同时保持原站点运行。发现新版本后只重建 `viewer`，保留配兵卷、资源卷、原端口和实时对战名额。无需在宿主机上安装 Python、Git 或定时服务。

**适用范围**　使用本机 Docker Engine、支持内联 Dockerfile 的 Compose 和独立部署目录。支持原版 [compose.hub.yaml](../compose.hub.yaml) 和带网关的原版离线 VPS 安装，端口为 `127.0.0.1:8795`。新站点先按[首次启动](#立即运行和本地开发)运行网站。已使用 systemd 或前台 `watch` 时，等升级结束再停用旧更新器，保留原有状态文件。开发挂载、自定义覆盖、`.env`、固定版本或第三方镜像需要先检查配置。

**权限**　更新器通过宿主机网络访问本机 8795，使用 Docker 套接字和可写部署目录。能控制 Docker 守护进程的程序具有很高的宿主机权限，详见 [Docker 安全说明](https://docs.docker.com/engine/security/#docker-daemon-attack-surface)。仅在可信的 Linux 主机上使用受信版本的配置和代码。使用管理员独占写入的部署目录，不要在根目录或用户主目录运行。网页容器没有挂载套接字。更新器不监听端口，也不自动替换自己的代码。

**首次启用**　在原来启动网站的目录执行。先保存重要回放，确认本机健康检查返回当前版本且对战和排队均已结束。旧版离线包可能缺少 `liveBusy` 字段。若本机请求失败，请先检查原容器和网关。用 `docker compose ls -a` 查看已有项目和配置路径。

```sh
curl --noproxy '*' -fsS http://127.0.0.1:8795/health
```

源码检出已含 [compose.updater.yaml](../compose.updater.yaml) 和 [tools/deploy/hub_vps.py](../tools/deploy/hub_vps.py)。仅部署镜像的服务器可以在原目录下载这两个文件。请先核对来源，已有文件时跳过下载。

```sh
(
  set -eu
  base=https://raw.githubusercontent.com/sundxfansky/coc_helper/master
  test ! -e compose.updater.yaml && test ! -e tools/deploy/hub_vps.py || exit 1
  mkdir -p tools/deploy
  curl -fsSL "$base/compose.updater.yaml" -o compose.updater.yaml
  curl -fsSL "$base/tools/deploy/hub_vps.py" -o tools/deploy/hub_vps.py
)
```

以下命令单独启动更新器。请勿把更新器文件和网站文件叠加在同一条 Compose 命令中。首次构建会获取两份固定摘要的官方基础镜像，从中复制 Docker 客户端和 Compose 插件。启动后可退出 SSH，Docker 重启时也会恢复更新器，手动停止的实例除外。

```sh
docker compose -f compose.updater.yaml up -d --build
docker compose -f compose.updater.yaml logs -f --tail 30
```

看到 `Verified` 或 `Already running` 后按 Ctrl+C 退出日志。再次检查 `/health` 中的 `appVersion`、`resourceVersion` 和 `revision`。更新时页面会短暂中断。检测到实时对战或排队时跳过本轮。若切换后容器、提交号或页面检查失败，更新器会尝试恢复上一版并屏蔽失败的摘要。`Update deferred` 表示本轮未完成，查看同一条日志中的原因。

| 操作 | 在原部署目录执行 |
| --- | --- |
| 查询当前版本和更新状态 | `docker compose -f compose.updater.yaml run --rm updater status` |
| 立即检查 | `docker compose -f compose.updater.yaml run --rm updater update` |
| 回退并暂时跳过刚撤下的版本 | `docker compose -f compose.updater.yaml run --rm updater rollback` |
| 修复问题后重试已屏蔽的版本 | `docker compose -f compose.updater.yaml run --rm updater retry` |
| 停止自动检查，保留当前站点 | `docker compose -f compose.updater.yaml stop` |
| 重新开启 | `docker compose -f compose.updater.yaml start` |

调整间隔时可执行 `COCHELPER_UPDATE_INTERVAL=300 docker compose -f compose.updater.yaml up -d`，允许 60 到 86400 秒。仅升级更新器本身时，核对并替换上述两个文件，再执行带 `--build` 的启动命令。保留部署目录中的 `.cochelper-hub.json` 和自动生成的覆盖文件。双镜像站点手动重建时同时指定 `-f compose.hub.yaml -f .cochelper-viewer.yaml`，离线站点保留 `compose.override.yaml`。不要用 `down -v` 删除配兵和资源卷。

## 双镜像部署的自动更新

本节供选择在宿主机直接运行 Python 的服务器使用。已启用 Docker 更新器时可跳过。

GitHub Actions 发布程序镜像，服务器需要单独启用检查。此方式适用于 Linux 上用原版 [compose.hub.yaml](../compose.hub.yaml) 直接启动的服务，默认项目名 `cochelper-local`，本机端口 `127.0.0.1:8795`，程序跟踪 `ghcr.io/sundxfansky/coc_helper:app-19.32.21`。使用离线安装包和网关时，请跳到[离线安装](#把已安装的-vps-接入更新)。

将同一版本的 [hub_vps.py](../tools/deploy/hub_vps.py) 和 [cochelper-update.service](../tools/deploy/cochelper-update.service) 放在服务器部署目录下。先保存重要回放，等待战斗和排队结束，再在该目录执行以下命令。示例使用 Python 3.9+ 和支持 `--wait` 的 Docker Compose。

```sh
python3 -I -B hub_vps.py migrate --hub-compose compose.hub.yaml
python3 -I -B hub_vps.py status --hub-compose compose.hub.yaml
```

首次接入会保存当前镜像摘要，随即检查新版。工具从现有容器读取并发名额，保留原来的资源卷、配兵卷和端口。未通过项目、镜像、挂载或配置校验时不会替换现有容器。自定义 `.env`、多文件覆盖、开发目录挂载和手动固定版本需单独评估。若启动时指定了项目名，所有命令及服务的 `ExecStart` 都要追加 `--project 实际项目名`。重新命名过文件时，把参数换成实际文件名。

确认 `pending` 为 `false`、`health.revision` 正确并能通过网站打开村庄后，选择一种方式持续检查。

- 前台运行 `python3 -I -B hub_vps.py watch --hub-compose compose.hub.yaml`。
- 使用 systemd 时，先在服务模板的副本里把 `ConditionPathExists` 和 `WorkingDirectory` 里的 `%h/COCHelper-VPS-19.32.21-amd64` 改为实际部署目录，将 `ExecStart` 改为 `/usr/bin/python3 -I -B hub_vps.py watch --hub-compose compose.hub.yaml`。模板使用 root，脚本和部署目录应由该账户管理。核对没有同名服务冲突后，按下方的 systemd 命令安装和启用。

更新器启动时立即检查，以后每 10 分钟检查一次。实时对局或排队中会暂缓，切换时网页会短暂中断。验证失败会尝试恢复上一版并屏蔽失败的镜像摘要。手动使用下方操作表中的命令时也要追加 `--hub-compose compose.hub.yaml`。请保留 `.cochelper-hub.json` 和 `.cochelper-viewer.yaml`。直接用 Compose 重建时要同时指定 `-f compose.hub.yaml -f .cochelper-viewer.yaml`，否则会绕过已固定的程序版本。

## 把已安装的 VPS 接入更新

适用于原版 `COCHelper-VPS-19.32.21-amd64` 离线安装，也兼容独立的 `9c52535` 前端补丁。原始的 `compose.yaml`、网关、配兵卷和资源卷必须保留。脚本遇到自定义配置会停下，先核对差异。使用 Python 3.9+ 和支持 [`!override`](https://docs.docker.com/reference/compose-file/merge/#replace-value) 的 Docker Compose 2.24.4 或更高版本。

第一次接入时请先结束战斗并导出未保存的回放，旧服务没有实时状态标记。用受信 SSH 连接将 [hub_vps.py](../tools/deploy/hub_vps.py) 和 [cochelper-update.service](../tools/deploy/cochelper-update.service) 传到 VPS 的安装目录。下面的示例使用默认 SSH 端口，非默认端口可在 `scp` 中加 `-P 端口`。

```sh
scp tools/deploy/hub_vps.py tools/deploy/cochelper-update.service root@vps:COCHelper-VPS-19.32.21-amd64/
```

在 VPS 上进入安装目录，使用 `--use-installed-runtime` 复用原版 ZIP 和资源卷。首次接入会读取并核验本地文件，仅拉程序和重建 `viewer`。服务切换时会短暂中断。Lucky 继续指向原来的 `127.0.0.1:8795`，保持原有 Host 和 Origin 配置。请保留反代的访问控制，查看器自身没有登录功能。

```sh
cd ~/COCHelper-VPS-19.32.21-amd64
python3 hub_vps.py migrate --repository ghcr.io/sundxfansky/coc_helper --use-installed-runtime
python3 hub_vps.py status
```

完整资源也从远程仓库读取时，首次接入可省略 `--use-installed-runtime`。资源在不同仓库时改用 `--runtime-repository 账号/仓库名`。仅当仓库私有时需要预先用只读令牌执行 `docker login`。更新器记住首次选定的来源。已绑定旧仓库的 VPS 不会自动切换，重复运行 `migrate` 也不会覆盖该设置。

确认状态中 `pending` 为 `false`，`health.revision` 对应预期提交并在实际反代地址打开村庄。需要持续检查时，以下示例适用于 root 的默认安装目录和 systemd。其他用户可以先用 `python3 hub_vps.py watch` 在前台运行。请让更新器与登录 Docker 的用户保持一致。

```sh
install -m 0644 cochelper-update.service /etc/systemd/system/cochelper-update.service
systemctl daemon-reload
systemctl enable --now cochelper-update.service
journalctl -u cochelper-update.service -n 30 --no-pager
```

更新器启动时检查一次，之后每 10 分钟检查。新版有实时战斗、暂停或准备中的对局时会暂缓。只拉取程序标签，摘要未变化时不重建。切换前保留上一版镜像。容器自检完成后，更新器经原网关复查构建、提交号、页面和脚本。失败时自动回退，并跳过同一故障摘要。中途断电后，下次执行会优先恢复原版本。

| 操作 | VPS 安装目录下的命令 |
| --- | --- |
| 查看状态 | `python3 hub_vps.py status` |
| 立即检查 | `python3 hub_vps.py update` |
| 回到上一版，并暂时屏蔽刚撤下的摘要 | `python3 hub_vps.py rollback` |
| 重新尝试当前被屏蔽的版本 | `python3 hub_vps.py retry` |
| 关闭持续检查，保留正在运行的服务 | `systemctl disable --now cochelper-update.service` |

保留 `.cochelper-hub.json`、`compose.override.yaml` 和原始安装文件。接入后使用默认的 `docker compose` 命令，显式指定单独的 `-f compose.yaml` 或重跑旧安装包会绕过更新配置。不要再叠加旧的前端补丁。需要长期停在某一版时，先关闭持续检查再回滚。资源变更另行迁移，程序自动更新不会替换游戏数据。
