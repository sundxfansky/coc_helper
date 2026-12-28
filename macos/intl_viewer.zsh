# Shared by the international launchers. A matching game build alone does not
# mean a long-running Python process supports the current viewer routes.
viewer_ready() {
    local health page
    health=$(/usr/bin/curl -fs --max-time 2 "$url/health") || return 1
    [[ $health == *"$health_marker"* ]] || return 1
    .tools/mac-python/bin/python -B tools/village-viewer/app_version.py --check <<< "$health" || return 1
    page=$(/usr/bin/curl -fs --max-time 3 "$url/?lang=zh-CN") || return 1
    [[ $page == *'data-layout-links lang="zh-CN"'* && $page == *'id="level-summary"'* ]] || return 1
    if [[ $url == *:8795 ]]; then
        /usr/bin/curl -fs --max-time 3 "$url/hero-cards.js" | grep -F 'export function portraitAction(' >/dev/null || return 1
        /usr/bin/curl -fs --max-time 3 "$url/replay-stage?lang=zh-CN" | grep -F '<html data-replay-stage lang="zh-CN"' >/dev/null
    fi
}

reuse_viewer() {
    if viewer_ready; then
        if [[ ${1:-} != --no-open ]]; then open "$url/"; fi
        exit 0
    fi
    if /usr/sbin/lsof -nP -iTCP:"${url##*:}" -sTCP:LISTEN -t >/dev/null; then
        echo "端口 ${url##*:} 已占用，服务尚未就绪、版本不符或缺少当前查看器所需的功能。" >&2
        echo '若正在启动，请稍后重试；若是旧版 COCHelper，请先保存进度，在原终端按 Ctrl+C 后重新启动。' >&2
        exit 1
    fi
}

open_when_ready() {
    if [[ ${1:-} == --no-open ]]; then return 0; fi
    (
        for i in {1..120}; do
            if viewer_ready; then open "$url/"; exit 0; fi
            sleep .25
        done
        echo "未能确认 $url/ 就绪，请检查启动日志。" >&2
    ) &
}
