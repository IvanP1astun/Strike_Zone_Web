#!/bin/sh
# Starts as root only to fix the owner of the mounted directories (bind mounts from
# the host are usually owned by root), then drops privileges and runs the command
# as the unprivileged "app" user. If the container is already started as a non-root
# user (docker run --user ...), the command just runs.
set -e

if [ "$(id -u)" = "0" ]; then
    for dir in /app/media /app/staticfiles /app/logs; do
        mkdir -p "$dir"
        chown -R app:app "$dir"
    done
    exec setpriv --reuid=app --regid=app --init-groups -- "$@"
fi

exec "$@"
