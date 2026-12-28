#!/bin/zsh
# Run on the Mac. SSH handles host verification and authentication.
set -eu
set -o pipefail
cd "${0:A:h}"
release=COCHelper-VPS-19.32.18-amd64
archive="$release.tar"
open_tunnel=1
if [[ ${1:-} == --no-tunnel ]]; then
    open_tunnel=0
    shift
fi
if [[ ${1:-} == --help || $# -gt 2 ]]; then
    print '运行 ./部署到VPS.command [--no-tunnel] 用户名@主机 [SSH端口]  （也可用 SSH 别名）'
    print '已有 SSH 隧道时可用 --no-tunnel 只部署和检查服务。'
    exit 0
fi
if [[ ! -f $archive || -L $archive ]]; then
    print -u2 "缺少 $archive。请先按 docs/README.zh-CN.md 中的 VPS 说明生成私有离线包。"
    exit 1
fi
target=${1:-}
port=${2:-}
if [[ -z $target ]]; then
    read -r 'target?自己的 VPS（用户名@主机或 SSH 别名）：'
    read -r 'port?SSH 端口（留空使用 SSH 配置）：'
fi
if [[ -z $target || $target == -* || $target == *[[:space:]]* || ( -n $port && $port != <1-65535> ) ]]; then
    print -u2 '请检查 SSH 目标和端口。不要在地址中填写密码。'
    exit 1
fi
ssh_options=(-o ServerAliveInterval=30 -o ExitOnForwardFailure=yes)
if [[ -n $port ]]; then ssh_options+=(-p "$port"); fi
if [[ -n ${COCHELPER_SSH_CONFIG:-} ]]; then ssh_options+=(-F "$COCHELPER_SSH_CONFIG"); fi
print "正在检查 $target 的 Docker 环境和离线包…"
checksum=$(shasum -a 256 < "$archive" | awk '{print $1}')
remote="set -eu; cd; release=$release; checksum=$checksum;"
state=$(ssh "${ssh_options[@]}" "$target" "$remote"'
    docker compose version >&2
    docker version --format "{{.Server.Os}}/{{.Server.Arch}} Docker {{.Server.Version}}" >&2
    if [ "$(docker version --format "{{.Server.Os}}/{{.Server.Arch}}")" != linux/amd64 ] &&
       ! grep -qs enabled /proc/sys/fs/binfmt_misc/qemu-x86_64; then
        echo "原生战斗包需要 Linux x86_64 Docker 环境，未上传文件。" >&2
        exit 1
    fi
    command -v sha256sum >/dev/null
    command -v tar >/dev/null
    project=$(docker ps -aq --filter label=com.docker.compose.project=cochelper)
    for container in $project; do
        dir=$(docker inspect --format "{{index .Config.Labels \"com.docker.compose.project.working_dir\"}}" "$container")
        if [ "$dir" != "$HOME/$release" ]; then
            echo "已有其他目录的 cochelper 部署，已保留原服务。" >&2
            exit 1
        fi
    done
    if [ -e "$release" ] || [ -L "$release" ]; then
        if [ -L "$release" ] || [ ! -f "$release/.installed" ] || [ "$(cat "$release/.installed")" != "$checksum" ]; then
            echo "目标目录已有其他文件，已保留原目录。" >&2
            exit 1
        fi
        cd "$release"
        healthy() {
            id=$(docker compose -f compose.yaml ps -q "$1")
            [ -n "$id" ] && [ "$(docker inspect --format "{{.State.Health.Status}}" "$id")" = healthy ]
        }
        if healthy viewer && healthy gateway &&
           [ "$(docker compose -f compose.yaml port gateway 8795)" = 127.0.0.1:8795 ]; then
            echo ready
        else
            echo installed
        fi
    else
        if [ -n "$project" ]; then
            echo "已有名为 cochelper 的部署，请先核对所在目录。" >&2
            exit 1
        fi
        if command -v ss >/dev/null && ss -lntH "sport = :8795" | grep -q .; then
            echo "VPS 端口 8795 已占用，未停止已有服务。" >&2
            exit 1
        fi
        echo upload
    fi
' | tail -n 1)
if [[ $state == upload ]]; then
    print '通过 SSH 传输私有离线包，首次上传约 861 MiB…'
    ssh "${ssh_options[@]}" "$target" "$remote"'
        umask 077
        stage=$(mktemp -d "$HOME/.cochelper-vps.XXXXXXXX")
        cleanup() {
            if [ -f "$stage/private.tar" ]; then unlink "$stage/private.tar"; fi
            rmdir "$stage" 2>/dev/null || true
        }
        trap cleanup 0
        trap "exit 1" HUP INT TERM
        cat > "$stage/private.tar"
        echo "$checksum  $stage/private.tar" | sha256sum -c -
        tar -xf "$stage/private.tar" -C "$stage"
        echo "$checksum" > "$stage/$release/.installed"
        mv -Tn "$stage/$release" "$release"
        test ! -d "$stage/$release"
    ' < "$archive"
elif [[ $state != installed && $state != ready ]]; then
    print -u2 '无法确认 VPS 部署状态。'
    exit 1
fi
if [[ $state == ready ]]; then
    print '已连接到相同版本的健康服务，无需重新安装。'
else
    ssh "${ssh_options[@]}" "$target" "cd ~/$release && ./start.sh"
fi
if (( ! open_tunnel )); then
    print 'VPS 服务已就绪。未新建 SSH 隧道。'
    exit 0
fi
print '正在连接本机 http://127.0.0.1:18795/?lang=zh-CN ，保留此终端。Ctrl+C 仅断开隧道。'
exec ssh "${ssh_options[@]}" -S none -o ControlMaster=no -N -L 127.0.0.1:18795:127.0.0.1:8795 "$target"
