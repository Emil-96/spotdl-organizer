#!/bin/sh
set -e

PUID="${PUID:-1000}"
PGID="${PGID:-1000}"

mkdir -p /data /staging
# /library is mounted read-only for reconcile, so it is intentionally not chowned.
chown -R "$PUID:$PGID" /data /staging 2>/dev/null || true

exec gosu "$PUID:$PGID" "$@"
