#!/bin/zsh
set -eu
cd "${0:A:h}"
url=http://127.0.0.1:8796
health_marker='e6c57f1b88a34ecb6e331440cbdc62101e30f8f3c7958e89d7d293b91e1612ce'
source macos/intl_viewer.zsh
reuse_viewer "$@"
open_when_ready "$@"
echo '国际服 19.32.21 · 离线编辑与近似对照，非原生战斗。按 Ctrl+C 停止。'
exec .tools/mac-python/bin/python -B tools/village-viewer/serve.py --port 8796 --intl-database .tools/intl-inputs/190032022/game_database
