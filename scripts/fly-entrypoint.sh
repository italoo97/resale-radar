#!/bin/sh
# Root entrypoint: fix Fly volume ownership, then drop to uid 1000 (app).
# Volume files created as root (first boot / ssh) otherwise make SQLite readonly.
set -eu
mkdir -p /app/data
if [ "$(id -u)" -eq 0 ]; then
  chown -R app:app /app/data
  exec setpriv --reuid=1000 --regid=1000 --init-groups -- "$@"
fi
exec "$@"
