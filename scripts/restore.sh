#!/usr/bin/env bash
# Restore the database from a copy made by scripts/backup.sh.
#   scripts/restore.sh backups/db-20261203-030000.sql.gz [--yes]
# WARNING: replaces the current contents of the database. The web container is
# stopped during the restore and started again afterwards.
set -Eeuo pipefail

cd "$(dirname "$0")/.."
COMPOSE="${COMPOSE:-docker compose}"

FILE="${1:-}"
if [ -z "$FILE" ] || [ ! -f "$FILE" ]; then
    echo "Usage: $0 <backups/db-....sql.gz> [--yes]" >&2
    exit 2
fi
gzip -t "$FILE"

if [ "${2:-}" != "--yes" ]; then
    printf "This REPLACES the current database with %s. Continue? [y/N] " "$FILE"
    read -r answer
    case "$answer" in y|Y|yes|YES) ;; *) echo "Cancelled."; exit 1 ;; esac
fi

$COMPOSE stop web
gzip -dc "$FILE" | $COMPOSE exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -q'
$COMPOSE start web
echo "Database restored from $FILE."
echo "Uploaded files are restored separately: tar -xzf backups/media-....tar.gz"
