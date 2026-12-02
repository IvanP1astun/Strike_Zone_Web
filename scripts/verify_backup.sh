#!/usr/bin/env bash
# Check that a backup can really be restored: load it into a temporary database
# next to the real one, look at the tables, drop the temporary database.
#   scripts/verify_backup.sh [backups/db-....sql.gz]   (default: the newest copy)
# The real database is not touched. Exit code 0 means the backup is restorable.
set -Eeuo pipefail

cd "$(dirname "$0")/.."
BACKUP_DIR="${BACKUP_DIR:-./backups}"
COMPOSE="${COMPOSE:-docker compose}"
MIN_TABLES="${VERIFY_MIN_TABLES:-10}"

FILE="${1:-}"
if [ -z "$FILE" ]; then
    FILE="$(ls -1t "$BACKUP_DIR"/db-*.sql.gz 2>/dev/null | head -n 1 || true)"
fi
if [ -z "$FILE" ] || [ ! -f "$FILE" ]; then
    echo "ERROR: no backup found" >&2
    exit 2
fi
gzip -t "$FILE"

TMP_DB="restore_check_$$"
cleanup() {
    $COMPOSE exec -T db sh -c "dropdb -U \"\$POSTGRES_USER\" --if-exists $TMP_DB" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "Checking $FILE in the temporary database $TMP_DB..."
$COMPOSE exec -T db sh -c "createdb -U \"\$POSTGRES_USER\" $TMP_DB"
gzip -dc "$FILE" | $COMPOSE exec -T db sh -c "psql -U \"\$POSTGRES_USER\" -d $TMP_DB -v ON_ERROR_STOP=1 -q" >/dev/null

TABLES="$($COMPOSE exec -T db sh -c "psql -U \"\$POSTGRES_USER\" -d $TMP_DB -tA -c \"select count(*) from information_schema.tables where table_schema='public'\"" | tr -d '[:space:]')"
MIGRATIONS="$($COMPOSE exec -T db sh -c "psql -U \"\$POSTGRES_USER\" -d $TMP_DB -tA -c 'select count(*) from django_migrations'" | tr -d '[:space:]')"

echo "Tables: $TABLES, applied migrations: $MIGRATIONS"
if [ "${TABLES:-0}" -lt "$MIN_TABLES" ] || [ "${MIGRATIONS:-0}" -lt 1 ]; then
    echo "ERROR: the backup restored, but it looks empty" >&2
    exit 1
fi
echo "OK: the backup is restorable."
