#!/bin/zsh
set -eu
cd "${0:A:h}"
url=http://127.0.0.1:8795
ready() { /usr/bin/curl -fsS --max-time 1 "$url/health" 2>/dev/null | grep -q '"build": 190032019'; }
if ready; then
    if [[ ${1:-} != --no-open ]]; then open "$url/"; fi
    exit 0
fi
source macos/intl_docker.zsh
if [[ ${1:-} != --no-open ]]; then
    (for i in {1..120}; do if ready; then
    if [[ ${1:-} != --no-open ]]; then open "$url/"; fi
    exit 0
fi; sleep .25; done) &
fi
echo '正在启动国际服 19.32.18 主村庄原生战斗，按 Ctrl+C 可停止。'
exec .tools/mac-python/bin/python -B tools/village-viewer/serve_intl.py --port 8795
