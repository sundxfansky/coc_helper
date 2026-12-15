#!/bin/zsh
set -eu
cd "${0:A:h}"
url=http://127.0.0.1:8796
health_marker='69b2c31a008045f46fd456de1313cd4ba273383c71d273460929e0339920e768'
source macos/intl_viewer.zsh
reuse_viewer "$@"
open_when_ready "$@"
echo '国际服 19.32.18 · 离线编辑与近似对照，非原生战斗。按 Ctrl+C 停止。'
exec .tools/mac-python/bin/python -B tools/village-viewer/serve.py --port 8796 --intl-database .tools/intl-inputs/190032019/game_database
