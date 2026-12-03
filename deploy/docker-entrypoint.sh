#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
#
# A fresh volume or a host bind mount arrives owned by root. The server runs as
# uid 10001, so fix the data root before dropping privileges. `init-db` is
# idempotent and runs on every boot, which also covers a volume attached to a
# newer image.
set -eu

data_dir="${SGDS_DATA_DIR:-/data}"
storage_dir="${SGDS_STORAGE_DIR:-$data_dir/storage}"

if [ "$(id -u)" = "0" ]; then
    mkdir -p "$data_dir" "$storage_dir"
    chown 10001:10001 "$data_dir" "$storage_dir" 2>/dev/null || true
    if ! gosu 10001:10001 test -w "$data_dir" 2>/dev/null \
        || ! gosu 10001:10001 test -w "$storage_dir" 2>/dev/null; then
        echo "sgds: fixing ownership of $data_dir" >&2
        chown -R 10001:10001 "$data_dir" 2>/dev/null || true
    fi
    if ! gosu 10001:10001 test -w "$data_dir" || ! gosu 10001:10001 test -w "$storage_dir"; then
        echo "sgds: $data_dir is not writable by uid 10001" >&2
        exit 1
    fi
    exec gosu 10001:10001 /usr/local/bin/docker-entrypoint.sh "$@"
fi

if [ ! -w "$data_dir" ]; then
    echo "sgds: $data_dir is not writable by uid $(id -u)" >&2
    exit 1
fi

sgds init-db
exec "$@"
