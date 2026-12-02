#!/usr/bin/env bash
# Backup of the PostgreSQL database and the uploaded media files.
#
# Run on the server from anywhere (it switches to the project directory):
#   scripts/backup.sh
# Settings (environment variables, all optional):
#   BACKUP_DIR        where copies are stored            (default: ./backups)
#   BACKUP_KEEP_DAYS  delete copies older than N days    (default: 14)
#   COMPOSE           docker compose command             (default: "docker compose")
#
# A database dump is kept only if it is a complete, readable archive: a failed or
# truncated dump never replaces a good one and never counts as a backup.
set -Eeuo pipefail

cd "$(dirname "$0")/.."
BACKUP_DIR="${BACKUP_DIR:-./backups}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
COMPOSE="${COMPOSE:-docker compose}"
STAMP="$(date +%Y%m%d-%H%M%S)"

mkdir -p "$BACKUP_DIR"
umask 077

DB_FILE="$BACKUP_DIR/db-$STAMP.sql.gz"
PART="$DB_FILE.part"
trap 'rm -f "$PART"' EXIT

echo "Dumping the database..."
# The credentials are read inside the db container, so .env is never parsed here.
$COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --clean --if-exists' \
    | gzip > "$PART"

# pg_dump ends a complete dump with this line; its absence means a truncated dump.
gzip -t "$PART"
if ! gzip -dc "$PART" | tail -n 5 | grep -q "PostgreSQL database dump complete"; then
    echo "ERROR: the dump is incomplete, backup not saved" >&2
    exit 1
fi
mv "$PART" "$DB_FILE"
echo "Database: $DB_FILE ($(du -h "$DB_FILE" | cut -f1))"

if [ -d media ] && [ -n "$(ls -A media 2>/dev/null)" ]; then
    MEDIA_FILE="$BACKUP_DIR/media-$STAMP.tar.gz"
    tar -czf "$MEDIA_FILE" media
    echo "Media:    $MEDIA_FILE ($(du -h "$MEDIA_FILE" | cut -f1))"
else
    echo "Media:    nothing to copy"
fi

# Retention
find "$BACKUP_DIR" -maxdepth 1 -type f \( -name 'db-*.sql.gz' -o -name 'media-*.tar.gz' \) \
    -mtime +"$KEEP_DAYS" -print -delete | sed 's/^/Deleted old copy: /'

echo "Backup finished."
