#!/bin/sh
# Private Linux VPS installation. The ZIP stays outside the program images.
set -eu
cd "$(dirname "$0")"
umask 077
docker compose version
docker version --format 'Docker Engine {{.Server.Version}} ({{.Server.Os}}/{{.Server.Arch}})'
sha256sum -c SHA256SUMS
docker compose -f compose.yaml config --quiet
docker image load -i images.tar.gz
if ! docker compose -f compose.yaml up -d --no-build --pull never --wait --wait-timeout 300; then
    docker compose -f compose.yaml ps -a
    docker compose -f compose.yaml logs --tail 30
    exit 1
fi
docker compose -f compose.yaml port gateway 8795 | grep -Fx '127.0.0.1:8795'
printf '%s\n' 'COCHelper 19.32.21 is ready. Connect from your own computer:' \
  'ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18795:127.0.0.1:8795 user@vps' \
  'http://127.0.0.1:18795/?lang=zh-CN'
