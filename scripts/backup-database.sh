#! /usr/bin/env bash

# Back up the application data of the database in DATABASE_URL (root .env) and
# prove that the file can be restored. It only reads from that database.
# See "Database migrations on Supabase" in deployment.md.

set -Eeuo pipefail
umask 077

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# The file contains user data: keep it outside this public repository.
BACKUP_DIR="${BACKUP_DIR:-$HOME/kiizama-backups}"
POSTGRES_IMAGE="postgres:18"
CONTAINER="kiizama-backup-$$"

cd "$REPO_DIR/backend"

read_target() {
  .venv/bin/python -c "
from sqlalchemy.engine import make_url
from app.core.config import settings
url = make_url(settings.SQLALCHEMY_DATABASE_URI)
print($1)"
}

BACKUP_SOURCE_URL="$(read_target "url.set(drivername='postgresql').render_as_string(hide_password=False)")"
export BACKUP_SOURCE_URL
TARGET="$(read_target "f'{url.username} {url.host} {url.port}'")"
NAME="$(read_target "(url.username or 'database').removeprefix('postgres.')")"
FILE="$BACKUP_DIR/kiizama-$NAME-$(date +%Y%m%d-%H%M%S).dump"

cleanup() {
  docker stop "$CONTAINER" >/dev/null 2>&1 || true
  rm -f "$FILE.partial"
}
trap cleanup EXIT

echo "Backing up: $TARGET"
mkdir -p "$BACKUP_DIR"

# Local server with the backup tools, also used to test the restore.
docker run -d --rm --name "$CONTAINER" -e POSTGRES_HOST_AUTH_METHOD=trust \
  "$POSTGRES_IMAGE" >/dev/null
until docker exec "$CONTAINER" pg_isready -q -h 127.0.0.1 -U postgres; do
  sleep 1
done

docker exec -e BACKUP_SOURCE_URL "$CONTAINER" sh -c \
  'pg_dump "$BACKUP_SOURCE_URL" --format=custom --schema=private --schema=public' \
  >"$FILE.partial"

echo "Testing the restore in a temporary local database"
local_sql() {
  docker exec "$CONTAINER" psql -h 127.0.0.1 -U postgres -v ON_ERROR_STOP=1 -qAtc "$1"
}
# The file creates "public" itself, because pg_dump was asked for it by name.
local_sql "DROP SCHEMA public"
local_sql "CREATE SCHEMA extensions; CREATE EXTENSION pg_trgm SCHEMA extensions;"
docker exec -i "$CONTAINER" pg_restore -h 127.0.0.1 -U postgres -d postgres \
  --no-owner --no-privileges --exit-on-error <"$FILE.partial"
mv "$FILE.partial" "$FILE"

echo "Restored: $(local_sql "SELECT count(*) FROM pg_tables WHERE schemaname = 'private'") tables," \
  "$(local_sql 'SELECT count(*) FROM private."user"') users," \
  "$(local_sql 'SELECT count(*) FROM private.ig_profiles') Instagram profiles," \
  "migration $(local_sql 'SELECT version_num FROM public.alembic_version')"
echo "Backup ready: $FILE ($(du -h "$FILE" | cut -f1 | tr -d ' '))"
