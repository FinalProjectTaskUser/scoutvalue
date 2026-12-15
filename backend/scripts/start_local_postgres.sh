#!/usr/bin/env bash
# Start a throw-away PostgreSQL 16 cluster WITHOUT Docker (Linux dev sandbox).
# Creates role scout/scout and database scoutvalue on localhost:5432.
#   sudo bash backend/scripts/start_local_postgres.sh
# Stop:  su pg -c "/usr/lib/postgresql/16/bin/pg_ctl -D /tmp/pgdata stop"
set -euo pipefail

PGBIN=${PGBIN:-/usr/lib/postgresql/16/bin}
PGDATA=${PGDATA:-/tmp/pgdata}
PGPORT=${PGPORT:-5432}

# Postgres refuses to run as root -> use an unprivileged "pg" user
id pg >/dev/null 2>&1 || useradd -m pg
mkdir -p "$PGDATA" /tmp/pgsock && chown pg "$PGDATA" /tmp/pgsock

if [ ! -f "$PGDATA/PG_VERSION" ]; then
  su pg -c "$PGBIN/initdb -D $PGDATA -U postgres --auth=trust -E UTF8 --locale=C.UTF-8" >/dev/null
fi
if ! su pg -c "$PGBIN/pg_ctl -D $PGDATA status" >/dev/null 2>&1; then
  su pg -c "$PGBIN/pg_ctl -D $PGDATA -l $PGDATA/log.txt -w \
    -o '-p $PGPORT -k /tmp/pgsock -c listen_addresses=localhost' start"
fi

psql -h localhost -p "$PGPORT" -U postgres -tc "SELECT 1 FROM pg_roles WHERE rolname='scout'" | grep -q 1 \
  || psql -h localhost -p "$PGPORT" -U postgres -c "CREATE ROLE scout LOGIN PASSWORD 'scout'"
psql -h localhost -p "$PGPORT" -U postgres -tc "SELECT 1 FROM pg_database WHERE datname='scoutvalue'" | grep -q 1 \
  || psql -h localhost -p "$PGPORT" -U postgres -c "CREATE DATABASE scoutvalue OWNER scout"
echo "PostgreSQL ready: postgresql+psycopg2://scout:scout@localhost:$PGPORT/scoutvalue"
