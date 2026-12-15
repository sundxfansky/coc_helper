#!/bin/zsh
set -eu
cd "${0:A:h}"
url=http://127.0.0.1:8795
health_marker='"build": 190032019'
source macos/intl_viewer.zsh
reuse_viewer "$@"
source macos/intl_docker.zsh
open_when_ready "$@"
echo '正在启动国际服 19.32.18 主村庄原生战斗，按 Ctrl+C 可停止。'
exec .tools/mac-python/bin/python -B tools/village-viewer/serve_intl.py --port 8795
