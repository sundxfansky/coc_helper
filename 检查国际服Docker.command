#!/bin/zsh
set -eu
cd "${0:A:h}"
source macos/intl_docker.zsh
if [[ ${1:-} == baseline ]]; then
    exec .tools/mac-python/bin/python -B tools/clash-replay/tests/check_docker_intl.py
fi
exec .tools/mac-python/bin/python -B tools/clash-replay/verify_intl.py "$@"
