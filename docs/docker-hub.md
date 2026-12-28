# 两个 Docker 镜像的发布和升级

适用于国际服 19.32.18，构建 190032019。[dddddongyang/cochelper](https://hub.docker.com/r/dddddongyang/cochelper) 提供程序和运行资源两份公开镜像，均可免登录拉取。完整游戏资源与程序独立管理。下表列出各类标签的用途，实际已发布版本请看[标签页](https://hub.docker.com/r/dddddongyang/cochelper/tags)。

| 标签 | 用途 | 什么时候更新 |
| --- | --- | --- |
| `app-19.32.18` | 日常跟踪的程序，含前端、Python 服务和运行依赖 | 通过检查的 `master` 推送 |
| `app-<40 位提交号>` | 同一个程序镜像的提交标签，用于指定版本 | 随程序一起发布 |
| `runtime-19.32.18-40f9ae7c7bb4` | 资源导入器和已验证的 ZIP，含数据库、美术、API 34 文件、x86-64 运行库和适配层 | 只在受信机器上单独发布 |

## 立即运行和本地开发

准备 Docker 和支持 `linux/amd64` 的 Compose 环境。Apple Silicon 需要 x86-64 模拟。程序和资源有三种搭配方式。

**首次启动**。只需下载 [compose.hub.yaml](../compose.hub.yaml) 或使用 `master` 根目录下的同名文件。在空目录运行以下命令即可下载配置和两个公开镜像。已有配置时跳过第一行。

```sh
curl -fsSLO https://raw.githubusercontent.com/sundxfansky/coc_helper/master/compose.hub.yaml
docker compose -f compose.hub.yaml up -d --wait --wait-timeout 300
docker compose -f compose.hub.yaml ps -a
```

**本地已有原始 ZIP**。将 [compose.hub.yaml](../compose.hub.yaml) 和 [compose.zip.yaml](../compose.zip.yaml) 放在 `COCHelper-Runtime-19.32.18.zip` 旁。导入器使用与查看器相同的程序镜像，只读挂载 ZIP 并核对 SHA-256。也可用 `COCHELPER_RUNTIME_ZIP` 指定文件路径。

```sh
export COCHELPER_REPOSITORY=dddddongyang/cochelper
docker compose -f compose.hub.yaml -f compose.zip.yaml up -d --wait --wait-timeout 300
```

**本地已有完整资源镜像**。先加载离线包，再指定本地资源仓库。此模式禁用资源拉取，程序仍从公开仓库获取。

```sh
docker load -i runtime-19.32.18-40f9ae7c7bb4.tar.gz
export COCHELPER_REPOSITORY=dddddongyang/cochelper
export COCHELPER_RUNTIME_REPOSITORY=local/cochelper
export COCHELPER_RUNTIME_PULL_POLICY=never
docker compose -f compose.hub.yaml up -d --wait --wait-timeout 300
```

要切换仓库可设置 `COCHELPER_REPOSITORY=账号/仓库名` 并导出。程序和资源分开托管时另设 `COCHELPER_RUNTIME_REPOSITORY`。私有仓库先用 `docker login` 登录。从离线模式切回公开仓库时，执行 `unset COCHELPER_RUNTIME_PULL_POLICY COCHELPER_RUNTIME_REPOSITORY COCHELPER_REPOSITORY`。

下列命令默认使用两个公开镜像。ZIP 模式请在所有命令的 `-f compose.hub.yaml` 后保留 `-f compose.zip.yaml`。离线镜像模式请保留环境变量。

访问 [http://127.0.0.1:8795](http://127.0.0.1:8795/?lang=zh-CN)。端口已占用时，在启动前设置 `export COCHELPER_PORT=18795` 并使用对应端口。两套环境并行时，另加 `-p cochelper-dev`，后续命令使用相同的项目名。启动时 `prepare` 校验 ZIP，首次导入到专用卷，完成后显示 `Exited (0)`。程序 `viewer` 应为 `healthy`，资源卷只读，配兵卷单独持久化。浏览器中的阵型和回放请另行导出。停服用 `docker compose -f compose.hub.yaml down`，保留卷时不要加 `-v`。

**要改代码**，请在源码根目录叠加 [compose.dev.yaml](../compose.dev.yaml)。本地 `tools/` 会以只读方式覆盖镜像内的同名目录。Docker 引擎需要能访问这个目录。改网页后刷新，改 Python 后重启。

```sh
docker compose -f compose.hub.yaml -f compose.dev.yaml up -d --wait --wait-timeout 300
docker compose -f compose.hub.yaml -f compose.dev.yaml restart viewer
```

**要只更新程序**，运行下面两条命令。开发模式下保留两个 `-f`，以便继续使用本地代码。要指定程序版本，预先设置 `export COCHELPER_APP_TAG=app-完整提交号`。恢复跟踪用 `unset COCHELPER_APP_TAG`。

```sh
docker compose -f compose.hub.yaml pull viewer
docker compose -f compose.hub.yaml up -d --no-deps --wait --wait-timeout 300 viewer
```

**要沿用 Mac 一键部署**，仅需拉取资源镜像。下面的命令从停止状态的容器复制 ZIP，校验完整 SHA-256 后写入仓库根目录，遇到同名文件会停止。再双击 `一键部署.command`。自编译原生适配层仍需 NDK。

```sh
runtime_repo="${COCHELPER_RUNTIME_REPOSITORY:-${COCHELPER_REPOSITORY:-dddddongyang/cochelper}}"
if [ "${COCHELPER_RUNTIME_PULL_POLICY:-missing}" != never ]; then
  docker pull --platform linux/amd64 "$runtime_repo:runtime-19.32.18-40f9ae7c7bb4"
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

## 首次发布

使用自己的仓库名替换下面的示例。公开仓库允许所有人拉取其中的镜像，标签之间不能分配不同的读取权限。需要不同访问范围时使用独立仓库或本地资源。不要把已有完整资源的私有仓库直接调成公开。参见 [Docker Hub 仓库访问管理](https://docs.docker.com/docker-hub/repos/manage/access/)。

**仅发布程序**。在干净的源码目录使用 Docker 和 Python 3.9+。首次推送可使用已有的 Docker 登录。该模式会匿名核对公开仓库名和可见性，推送认证由 Docker 负责。

```sh
export COCHELPER_REPOSITORY=yourname/cochelper
python3 -B tools/deploy/images.py build-app "$COCHELPER_REPOSITORY" --revision "$(git rev-parse HEAD)"
docker login
python3 -B tools/deploy/images.py push-app "$COCHELPER_REPOSITORY" --visibility public --use-docker-login
```

也可省略 `--use-docker-login`，按终端隐藏提示输入 Docker Hub 读写令牌。组织仓库另加 `--username 个人用户名`。在令牌模式下，`--visibility public --create-public` 可在仓库不存在时新建公开仓库，已有仓库的可见性保持不变。选择 `--visibility private` 时只允许私有目标。令牌不得写进 Git、命令行或聊天。

**完整运行资源**包含游戏库、美术、数据库和 Android 系统文件。程序的 MIT 许可不覆盖这些第三方文件。请先核对分发权限，参考 [Supercell 粉丝内容政策](https://supercell.com/en/fan-content-policy/) 和 [Android SDK 许可](https://developer.android.com/studio/terms)。未确认时使用上面的本地 ZIP 或本地资源镜像。

在持有已验证 ZIP 的可信机器上，`build-runtime` 默认从源码根目录读取原包，也可使用 `--zip /path/to/file.zip`。构建和安装校验完整 SHA-256。仅在有权再分发时运行对应的发布命令。

```sh
python3 -B tools/deploy/images.py build-runtime "$COCHELPER_REPOSITORY"
python3 -B tools/deploy/images.py push-runtime "$COCHELPER_REPOSITORY" --visibility public
```

若两个镜像都已构建，`push-release` 按资源、程序提交、程序更新标签的顺序发布。公开发布完整资源需显式选择 `--visibility public`。使用已加载的离线镜像时加 `--source local/cochelper`。程序发布不需要读取完整资源。

如果 Docker 虚拟机无法连接 Docker Hub，而宿主机可以联网，可在宿主机安装 [crane](https://github.com/google/go-containerregistry/tree/main/cmd/crane) 并给发布命令加上 `--via-crane`。此模式会把验证过的镜像按 ID 暂存为 tar，再通过宿主机上传。请预留约 1 GiB 临时空间。仓库可见性检查和令牌使用方式保持一致。

## 让 master 自动发布程序

在自己的 GitHub 仓库的 **Settings → Secrets and variables → Actions** 中设置以下配置。只给可信维护者写入 `master` 和修改发布工作流的权限。

| 类型 | 名称 | 值 |
| --- | --- | --- |
| Variable | `DOCKERHUB_REPOSITORY` | 仓库名，例如 `dddddongyang/cochelper` |
| Variable | `DOCKERHUB_VISIBILITY` | 可设为 `public` 或 `private`，默认 `auto` 按实际仓库发布程序 |
| Variable | `DOCKERHUB_USERNAME` | 组织仓库需要填写实际登录用户，个人仓库默认使用命名空间 |
| Secret | `DOCKERHUB_TOKEN` | 单独的 Docker Hub 读写令牌 |

每次推送到 `master`，[工作流](../.github/workflows/publish-app.yml)执行源码测试、构建并检查程序镜像，然后发布。没有配置仓库名时只测试和构建。GitHub Actions 无需原始 ZIP、运行库或 VPS 的 SSH 密钥。不要把资源提交到 Git。全量原生战斗须在持有私有资源的环境中验收。

## 把已安装的 VPS 接入更新

适用于原版 `COCHelper-VPS-19.32.18-amd64` 离线安装，也兼容独立的 `9c52535` 前端补丁。原始的 `compose.yaml`、网关、配兵卷和资源卷必须保留。脚本遇到自定义配置会停下，先核对差异。使用 Python 3.9+ 和支持 [`!override`](https://docs.docker.com/reference/compose-file/merge/#replace-value) 的 Docker Compose 2.24.4 或更高版本。

第一次接入时请先结束战斗并导出未保存的回放，旧服务没有实时状态标记。用受信 SSH 连接将 [hub_vps.py](../tools/deploy/hub_vps.py) 和 [cochelper-update.service](../tools/deploy/cochelper-update.service) 传到 VPS 的安装目录。下面的示例使用默认 SSH 端口，非默认端口可在 `scp` 中加 `-P 端口`。

```sh
scp tools/deploy/hub_vps.py tools/deploy/cochelper-update.service root@vps:COCHelper-VPS-19.32.18-amd64/
```

在 VPS 上进入安装目录，使用 `--use-installed-runtime` 复用原版 ZIP 和资源卷。首次接入会读取并核验本地文件，仅拉程序和重建 `viewer`。服务切换时会短暂中断。Lucky 继续指向原来的 `127.0.0.1:8795`，保持原有 Host 和 Origin 配置。请保留反代的访问控制，查看器自身没有登录功能。

```sh
cd ~/COCHelper-VPS-19.32.18-amd64
python3 hub_vps.py migrate --repository dddddongyang/cochelper --use-installed-runtime
python3 hub_vps.py status
```

完整资源也从远程仓库读取时，首次接入可省略 `--use-installed-runtime`。资源在不同仓库时改用 `--runtime-repository 账号/仓库名`。仅当仓库私有时需要预先用只读令牌执行 `docker login`。更新器记住首次选定的来源。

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
