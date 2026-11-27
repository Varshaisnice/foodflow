#!/bin/sh
# Prepare PostgreSQL + RabbitMQ state, then hand over to supervisord.
set -e
DATA_DIR=${DATA_DIR:-/home/user/data}
mkdir -p "$DATA_DIR" /tmp/nginx /tmp/run

# Secrets: use environment values when set, otherwise generate fresh ones per boot.
rand() { python -c "import secrets; print(secrets.token_urlsafe(32))"; }
export JWT_SECRET=${JWT_SECRET:-$(rand)}
export INTERNAL_API_KEY=${INTERNAL_API_KEY:-$(rand)}
export DB_PASSWORD=${DB_PASSWORD:-$(rand)}
export ADMIN_EMAIL=${ADMIN_EMAIL:-admin@foodflow.local}
export ADMIN_PASSWORD=${ADMIN_PASSWORD:-Admin@12345}
export DEMO_PASSWORD=${DEMO_PASSWORD:-Demo@12345}

# PostgreSQL: one role + database per service (Database-per-Service).
PGDATA="$DATA_DIR/pg"
if [ ! -s "$PGDATA/PG_VERSION" ]; then
  initdb -D "$PGDATA" -U postgres --auth=trust >/dev/null
  echo "listen_addresses='127.0.0.1'" >> "$PGDATA/postgresql.conf"
  echo "unix_socket_directories='/tmp/run'" >> "$PGDATA/postgresql.conf"
  echo "max_connections=200" >> "$PGDATA/postgresql.conf"
fi
pg_ctl -D "$PGDATA" -w -l "$DATA_DIR/pg-init.log" start >/dev/null
for svc in user restaurant order payment inventory delivery notification; do
  psql -h /tmp/run -U postgres -qtA -c "SELECT 1 FROM pg_roles WHERE rolname='${svc}_svc'" | grep -q 1 \
    || psql -h /tmp/run -U postgres -q -c "CREATE ROLE ${svc}_svc LOGIN"
  psql -h /tmp/run -U postgres -q -c "ALTER ROLE ${svc}_svc PASSWORD '$DB_PASSWORD'"
  psql -h /tmp/run -U postgres -qtA -c "SELECT 1 FROM pg_database WHERE datname='${svc}_db'" | grep -q 1 \
    || psql -h /tmp/run -U postgres -q -c "CREATE DATABASE ${svc}_db OWNER ${svc}_svc"
done
pg_ctl -D "$PGDATA" -w stop >/dev/null
# Require passwords over TCP from now on.
sed -i 's/^\(host .*\)trust$/\1scram-sha-256/' "$PGDATA/pg_hba.conf"

# RabbitMQ: run as this user with its state under DATA_DIR (guest works on localhost).
export RABBITMQ_NODENAME=rabbit@localhost
export RABBITMQ_MNESIA_BASE="$DATA_DIR/rabbitmq/mnesia"
export RABBITMQ_LOG_BASE="$DATA_DIR/rabbitmq/log"
export RABBITMQ_ENABLED_PLUGINS_FILE="$DATA_DIR/rabbitmq/enabled_plugins"
export RABBITMQ_PID_FILE="$DATA_DIR/rabbitmq/rabbit.pid"
export RABBITMQ_LOGS=-
mkdir -p "$RABBITMQ_MNESIA_BASE" "$RABBITMQ_LOG_BASE"
echo "[]." > "$RABBITMQ_ENABLED_PLUGINS_FILE"

exec supervisord -n -c /app/deploy/supervisord.conf
