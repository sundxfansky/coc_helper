#!/bin/zsh
set -eu
cd "${0:A:h}"
url=http://127.0.0.1:8796
ready() { /usr/bin/curl -fsS --max-time 1 "$url/health" 2>/dev/null | grep -q '69b2c31a008045f46fd456de1313cd4ba273383c71d273460929e0339920e768'; }
if ready; then open "$url/"; exit 0; fi
(for i in {1..60}; do if ready; then open "$url/"; exit 0; fi; sleep .15; done) &
echo '国际服 19.32.18 · 离线编辑与近似对照，非原生战斗。按 Ctrl+C 停止。'
exec .tools/mac-python/bin/python -B tools/village-viewer/serve.py --port 8796 --intl-database .tools/intl-inputs/190032019/game_database
