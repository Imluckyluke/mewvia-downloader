#!/usr/bin/env bash

build_local_api() (
    set -Eeuo pipefail
    apt-get install -y --no-install-recommends git build-essential cmake gperf libssl-dev zlib1g-dev
    local revision=5df614c91dab8662cfbb24a501ec89949fdcfebb build
    build=$(mktemp -d /var/tmp/mewvia-bot-api.XXXXXXXX)
    chmod 0755 "$build"
    git init -q "$build"
    git -C "$build" fetch --depth 1 https://github.com/tdlib/telegram-bot-api.git "$revision"
    git -C "$build" checkout --detach FETCH_HEAD
    git -C "$build" submodule update --init --recursive --depth 1
    git -C "$build" apply "$PWD/deploy/local-bot-api-long-upload.patch"
    cmake -S "$build" -B "$build/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/opt/mewvia-telegram-bot-api
    (umask 022; cmake --build "$build/build" --target install -j 1)
    getent group mewvia-tgapi >/dev/null || groupadd --system mewvia-tgapi
    id mewvia-tgapi >/dev/null 2>&1 || useradd --system -g mewvia-tgapi --no-create-home --shell /usr/sbin/nologin mewvia-tgapi
    echo "Bot API build files remain in $build; remove them after verifying installation if space is needed."
)
