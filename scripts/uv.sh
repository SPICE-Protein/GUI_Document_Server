#!/usr/bin/env bash
# Run uv with the lab's package routing: the Tsinghua mirror directly, and
# PyPI through the local proxy on 8889 for packages the mirror does not carry.
set -euo pipefail
export HTTP_PROXY="${HTTP_PROXY:-http://127.0.0.1:8889}"
export HTTPS_PROXY="${HTTPS_PROXY:-http://127.0.0.1:8889}"
export NO_PROXY="${NO_PROXY:-mirrors.tuna.tsinghua.edu.cn,localhost,127.0.0.1}"
exec uv "$@"
