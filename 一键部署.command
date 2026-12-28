#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="$PWD/.tools/docker-local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
for python in .tools/mac-python/bin/python python3.12 python3; do
    if "$python" -I -c 'import sys; sys.exit(sys.version_info < (3,9))' 2>/dev/null; then
        exec "$python" -B tools/deploy/panel.py "$@"
    fi
done
echo '需要 Python 3.9+ 才能打开面板。请先安装 Apple Command Line Tools（xcode-select --install），或安装 Python 3.12。' >&2
exit 1
