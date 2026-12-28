# 两个 Docker 镜像的发布和升级

适用于国际服 19.32.18，构建 190032019。两个镜像共用一个私有仓库，使用独立标签。示例仓库名为 `yourname/cochelper`，请按实际账号或组织替换。

| 标签 | 用途 | 什么时候更新 |
| --- | --- | --- |
| `app-19.32.18` | 日常跟踪的程序，含前端、Python 服务和运行依赖 | 通过检查的 `master` 推送 |
| `app-<40 位提交号>` | 同一个程序镜像的提交标签，用于指定版本 | 随程序一起发布 |
| `runtime-19.32.18-40f9ae7c7bb4` | 资源导入器和已验证的私有 ZIP，含数据库、美术、API 34 文件、x86-64 运行库和适配层 | 只在受信机器上单独发布 |

## 立即运行和本地开发

有仓库读取权限的开发者只需 Docker、Compose 和 [compose.hub.yaml](../compose.hub.yaml)。请用自己的账号登录，使用有权访问的仓库。镜像平台是 `linux/amd64`，Apple Silicon 需开启 x86-64 模拟。Docker 的端口映射需要能转发到本机。

```sh
docker login -u yourname
export COCHELPER_REPOSITORY=yourname/cochelper
docker compose -f compose.hub.yaml up -d --wait --wait-timeout 300
docker compose -f compose.hub.yaml ps -a
```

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
docker pull --platform linux/amd64 "$COCHELPER_REPOSITORY:runtime-19.32.18-40f9ae7c7bb4"
python3 -B tools/deploy/images.py export-runtime "$COCHELPER_REPOSITORY"
```

## 首次发布

先在 Docker Hub 创建**私有**仓库，按需授权其他开发者读取两个镜像。两者共享仓库权限。资源只分发给有权使用的人。上传令牌和 VPS 只读令牌应分开管理，避免写进 Git、命令行或聊天。参见 [Docker Hub 仓库管理](https://docs.docker.com/docker-hub/repos/manage/)和[访问令牌](https://docs.docker.com/security/access-tokens/)。

在有 Docker 和 Python 3.9+ 的可信机器上，从干净的代码提交及已验证的原始 ZIP 构建。ZIP 默认放在仓库根目录，可用 `--zip /path/to/file.zip` 指定。资源标签固定到原始 ZIP 的 SHA-256 前 12 位，打包和安装时核对完整摘要。不同的 ZIP 即使文件名一致也会被拒绝。替换游戏版本时，应重新验收并更新版本、摘要和镜像标签。

```sh
export COCHELPER_REPOSITORY=yourname/cochelper
python3 -B tools/deploy/images.py build-runtime "$COCHELPER_REPOSITORY"
python3 -B tools/deploy/images.py build-app "$COCHELPER_REPOSITORY" --revision "$(git rev-parse HEAD)"
python3 -B tools/deploy/images.py push-release "$COCHELPER_REPOSITORY"
```

发布时在终端的隐藏提示中输入有读写权限的 Docker Hub 令牌。组织仓库用 `--username 个人用户名`。脚本通过 Docker Hub API 核对仓库名和私有状态，检查两份镜像的平台、构建号、程序内容和实际 ZIP，再依次推送资源、程序提交标签及程序更新标签。也可单独执行 `push-runtime` 或 `push-app`。如果镜像已加载为 `local/cochelper`，可直接运行 `python3 -B tools/deploy/images.py push-release "$COCHELPER_REPOSITORY" --source local/cochelper`。

如果 Docker 虚拟机无法连接 Docker Hub，而宿主机可以联网，可在宿主机安装 [crane](https://github.com/google/go-containerregistry/tree/main/cmd/crane) 并给发布命令加上 `--via-crane`。此模式会把验证过的镜像按 ID 暂存为 tar，再通过宿主机上传。请预留约 1 GiB 临时空间。仓库私有性检查和令牌使用方式保持一致。

## 让 master 自动发布程序

在自己的 GitHub 仓库的 **Settings → Secrets and variables → Actions** 中设置以下配置。只给可信维护者写入 `master` 和修改发布工作流的权限。

| 类型 | 名称 | 值 |
| --- | --- | --- |
| Variable | `DOCKERHUB_REPOSITORY` | 私有仓库名，例如 `yourname/cochelper` |
| Variable | `DOCKERHUB_USERNAME` | 组织仓库需要填写实际登录用户，个人仓库默认使用命名空间 |
| Secret | `DOCKERHUB_TOKEN` | 单独的 Docker Hub 读写令牌 |

每次推送到 `master`，[工作流](../.github/workflows/publish-app.yml)执行源码测试、构建并检查程序镜像，然后发布。没有配置仓库名时只测试和构建。GitHub Actions 无需原始 ZIP、运行库或 VPS 的 SSH 密钥。不要把资源提交到 Git。全量原生战斗须在持有私有资源的环境中验收。

## 把已安装的 VPS 接入更新

适用于原版 `COCHelper-VPS-19.32.18-amd64` 离线安装，也兼容独立的 `9c52535` 前端补丁。原始的 `compose.yaml`、网关、配兵卷和资源卷必须保留。脚本遇到自定义配置会停下，先核对差异。使用 Python 3.9+ 和支持 [`!override`](https://docs.docker.com/reference/compose-file/merge/#replace-value) 的 Docker Compose 2.24.4 或更高版本。

第一次接入时请先结束战斗并导出未保存的回放，旧服务没有实时状态标记。用受信 SSH 连接将 [hub_vps.py](../tools/deploy/hub_vps.py) 和 [cochelper-update.service](../tools/deploy/cochelper-update.service) 传到 VPS 的安装目录。下面的示例使用默认 SSH 端口，非默认端口可在 `scp` 中加 `-P 端口`。

```sh
scp tools/deploy/hub_vps.py tools/deploy/cochelper-update.service root@vps:COCHelper-VPS-19.32.18-amd64/
```

在 VPS 上进入安装目录，用只读令牌登录。首次接入会拉两个镜像，核对架构、游戏构建号和已有资源，再仅重建 `viewer`。服务切换时会短暂中断。Lucky 继续指向原来的 `127.0.0.1:8795`，保持原有 Host 和 Origin 配置。请保留反代的访问控制，查看器自身没有登录功能。

```sh
cd ~/COCHelper-VPS-19.32.18-amd64
docker login -u yourname
python3 hub_vps.py migrate --repository yourname/cochelper
python3 hub_vps.py status
```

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
