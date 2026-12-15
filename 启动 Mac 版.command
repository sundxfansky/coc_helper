#!/bin/zsh
set -eu
cd "${0:A:h}"
url=http://127.0.0.1:8790
ready() { /usr/bin/curl -fsS --max-time 1 "$url/health" 2>/dev/null | grep -q 'PlaygroundMac/1'; }
if ready; then open "$url/"; exit 0; fi
(for i in {1..60}; do if ready; then open "$url/"; exit 0; fi; sleep .15; done) &
echo '本机阵型编辑与近似验证 · 关闭此窗口或按 Ctrl+C 停止'
exec /usr/bin/python3 -B macos/server.py
