FROM nginx:stable-alpine AS gateway
COPY tools/deploy/nginx.conf /etc/nginx/nginx.conf
USER 101:101
ENTRYPOINT ["nginx", "-g", "daemon off;"]

FROM python:3.12-slim-bookworm AS viewer-base

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN python -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: jsonschema==4.25.1

# The Android linker configuration recognizes /data/local/tmp and /bridge.
# These paths point into the same read-only, verified runtime volume.
RUN set -eu; \
    root=/data/local/tmp/190032022; \
    for name in apex system linkerconfig; do ln -s "$root/$name" "/$name"; done; \
    ln -s "$root/.tools" .tools; \
    ln -s "$root/macos" macos; \
    ln -s "$root/macos/builds/nathannt/portable-190032022" /bridge; \
    ln -s "$root/.tools/intl-inputs/190032022/lib/x86_64" /intl; \
    ln -s "$root/.tools/intl-inputs/190032022/assets" /assets; \
    mkdir -p extracts/derived/village-viewer; \
    ln -s "$root/extracts/derived/village-viewer/apk-190032022" extracts/derived/village-viewer/; \
    install -d -o 10001 -g 10001 -m 0700 extracts/derived/village-viewer/compositions-190032022
COPY LICENSE ./
COPY analysis/ analysis/
COPY examples/ examples/
COPY tools/ tools/
ARG REVISION=local
ARG APP_VERSION=local
LABEL org.opencontainers.image.revision=$REVISION \
      org.opencontainers.image.version=$APP_VERSION \
      io.cochelper.component=app \
      io.cochelper.build=190032022
ENV COCHELPER_REVISION=$REVISION COCHELPER_APP_VERSION=$APP_VERSION
USER 10001:10001
EXPOSE 8795
CMD ["python", "tools/village-viewer/serve_intl.py", "--container"]

# Release builds supply just the verified adapter compiled from this checkout.
# The offline target still works with Docker alone and the original runtime ZIP.
FROM viewer-base AS viewer-release
COPY --from=compiled-bridge /libclash_sim.so /app/native-bridge/libclash_sim.so

FROM viewer-base AS viewer
