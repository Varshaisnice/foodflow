# FoodFlow all-in-one image (one container, e.g. for a single VM or a Cloudflare Tunnel demo).
# Runs the same 7 microservices as docker-compose, plus PostgreSQL (one database
# per service), RabbitMQ and the Nginx gateway, in one container managed by
# supervisord. Build context = repository root.
# Local test:  docker build -f deploy/single-container/Dockerfile -t foodflow-single . && docker run -p 7860:7860 foodflow-single

# ---- frontend build ---------------------------------------------------------
FROM node:20-alpine AS frontend
WORKDIR /app
COPY frontend/package*.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ .
RUN npm run build

# ---- runtime ----------------------------------------------------------------
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends postgresql rabbitmq-server nginx supervisor curl \
 && rm -rf /var/lib/apt/lists/*

# All services pin identical requirements, so one environment serves them all.
COPY services/auth-service/requirements.txt /tmp/requirements.txt
COPY scripts/requirements.txt /tmp/seed-requirements.txt
RUN pip install -r /tmp/requirements.txt -r /tmp/seed-requirements.txt

# Run unprivileged (uid 1000).
RUN useradd -m -u 1000 user
WORKDIR /app
COPY --chown=user services/ /app/services/
COPY --chown=user scripts/ /app/scripts/
COPY --from=frontend --chown=user /app/dist /app/frontend
COPY --chown=user deploy/single-container/nginx.conf deploy/single-container/supervisord.conf deploy/single-container/start.sh deploy/single-container/run-service.sh /app/deploy/
RUN chmod +x /app/deploy/*.sh

USER user
ENV HOME=/home/user DATA_DIR=/home/user/data PATH=/usr/lib/postgresql/15/bin:$PATH
EXPOSE 7860
CMD ["/app/deploy/start.sh"]
