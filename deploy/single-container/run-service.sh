#!/bin/sh
# run-service.sh <service-dir> <port> <db-prefix>: migrate, then serve one microservice.
set -e
cd "/app/services/$1"
export SERVICE_NAME="$1"
export DATABASE_URL="postgresql+psycopg2://${3}_svc:${DB_PASSWORD}@127.0.0.1:5432/${3}_db"
export RABBITMQ_URL="amqp://guest:guest@127.0.0.1:5672/"
export EVENTS_ENABLED=true
export RESTAURANT_SERVICE_URL=http://127.0.0.1:8002
export ORDER_SERVICE_URL=http://127.0.0.1:8003
export PAYMENT_SERVICE_URL=http://127.0.0.1:8004
export INVENTORY_SERVICE_URL=http://127.0.0.1:8005
export AUTH_SERVICE_URL=http://127.0.0.1:8001
export DELIVERY_SERVICE_URL=http://127.0.0.1:8006
export NOTIFICATION_SERVICE_URL=http://127.0.0.1:8007
until pg_isready -h 127.0.0.1 -q; do sleep 1; done
alembic upgrade head
exec uvicorn app.main:app --host 127.0.0.1 --port "$2"
