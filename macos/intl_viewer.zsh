# Shared by the international launchers. A matching game build alone does not
# mean a long-running Python process can render the current language menu or resolve layout links.
viewer_ready() {
    /usr/bin/curl -fs --max-time 2 "$url/health" | grep -Fq "$health_marker" || return 1
    /usr/bin/curl -fs --max-time 3 "$url/?lang=zh-CN" | grep -E '^<html [^>]*data-layout-links [^>]*lang="zh-CN"' >/dev/null
}

reuse_viewer() {
    if viewer_ready; then
        if [[ ${1:-} != --no-open ]]; then open "$url/"; fi
        exit 0
    fi
    if /usr/sbin/lsof -nP -iTCP:"${url##*:}" -sTCP:LISTEN -t >/dev/null; then
        echo "端口 ${url##*:} 已占用，服务尚未就绪、版本不符或不支持简体中文和阵型链接。" >&2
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
