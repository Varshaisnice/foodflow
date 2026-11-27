# 🍲 FoodFlow — Microservices Food Ordering & Delivery Platform

FoodFlow is a working food ordering and delivery platform built as **7 independent FastAPI microservices**. Each service has its own PostgreSQL database. They sit behind an **Nginx API Gateway** and talk over **REST** and **RabbitMQ**. Orders run through a **Saga** with compensating actions. A **React** frontend gives each role its own dashboard: customer, restaurant, delivery partner and admin.

```
Browser ──► Nginx gateway :8080 ──► auth · restaurant · order · payment · inventory · delivery · notification
                                     │each with its own PostgreSQL│        ▲
                                     └────────── RabbitMQ (foodflow.events) ┘
```

| Docs | |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Architecture diagram, responsibilities, communication flow, saga, folder structure |
| [docs/DATABASE.md](docs/DATABASE.md) | Full schema of all 7 databases (ER diagrams) |
| [docs/API.md](docs/API.md) | All 79 endpoints, with access rules |
| [docs/EVENTS.md](docs/EVENTS.md) | RabbitMQ exchanges, queues, routing keys, event catalogue |
| [postman/](postman/FoodFlow.postman_collection.json) | Postman collection (happy path, failure scenarios, admin) |

---

## Quick start

Requirements: **Docker Desktop** (or Docker Engine + Compose v2) and about 4 GB of free RAM.

```bash
cp .env.example .env          # one time: change the secrets if you like
docker compose up --build
```

The first build takes a few minutes. When the `seeder` container prints **"Open http://localhost:8080"**, everything is ready.

| URL | What |
|---|---|
| http://localhost:8080 | FoodFlow web app (through the gateway) |
| http://localhost:8080/api/... | REST API (through the gateway) |
| http://localhost:15672 | RabbitMQ management UI (user/pass from `.env`) |
| http://localhost:8001/docs … 8007/docs | Swagger UI of each service (auth, restaurant, order, payment, inventory, delivery, notification) |

### Demo accounts (created by the seeder)

The password for all demo accounts is `DEMO_PASSWORD` from `.env` (default `Demo@12345`).

| Role | Email | Login page |
|---|---|---|
| Customer | `customer@foodflow.local` | /login |
| Restaurant admin (Spice Route) | `owner.spiceroute@foodflow.local` | /restaurant/login |
| Restaurant admin (others) | `owner.dragonwok@…`, `owner.bellanapoli@…`, `owner.dosaplaza@foodflow.local` | /restaurant/login |
| Delivery partner | `rider.ravi@foodflow.local`, `rider.meena@foodflow.local` | /delivery/login |
| System admin | `ADMIN_EMAIL` / `ADMIN_PASSWORD` from `.env` (`admin@foodflow.local` / `Admin@12345`) | /admin/login |

The seeder also creates 4 restaurants with menus and stock in Kolkata, 2 online riders and saved addresses. *Veg Manchurian* at Dragon Wok has only 3 units, so you can demo out-of-stock.

---

## Demo walkthrough (about 5 minutes)

Use three browser windows (or one normal and two private windows) so you can stay logged in as several roles at once.

1. **Customer**: log in, open *Spice Route* and add dishes. *Only N left* badges come live from the Inventory Service. Then go to **Checkout → Place order**. The order is created and the stock is **reserved**.
2. **Payment**: choose UPI and pay → `CONFIRMED`. To show a failure, tick *simulate a declined payment* or use card `…0000`. The order becomes `PAYMENT_FAILED`, the stock is released, and you can retry.
3. **Restaurant** (`owner.spiceroute@…`): **Incoming orders** shows the order on a live board. **Accept → Start preparing → Mark ready**. On accept, the Delivery Service automatically assigns the first available rider.
4. **Delivery partner** (`rider.ravi@…`): **Accept → Picked up** (allowed only once food is ready) **→ Start delivery → Delivered**.
5. **Customer**: the tracking page updates through every step. The 🔔 bell shows notifications created asynchronously from RabbitMQ events. Rate the order and the restaurant's rating updates through an event.
6. **Rejection saga**: place and pay another order, then **Reject** it as the restaurant. The customer sees a *Refunded* payment and the stock goes back up.
7. **Admin**: the overview pulls stats from 5 services at once and shows the Order Service's circuit breakers. Admins can deactivate users, restaurants and partners, and monitor or cancel orders.

### Fault isolation demo

```bash
docker compose stop payment-service
```
* Browsing, menus, restaurant dashboards, delivery and notifications **keep working**.
* Paying returns *"Payment service is unavailable. Your order is saved as PAYMENT_PENDING"*. After 3 failures the circuit breaker shows **OPEN** on the admin overview.
* `docker compose start payment-service`, wait about 30 s, and paying works again.

```bash
docker compose stop notification-service   # orders still flow; events wait in its queue
docker compose start notification-service  # backlog is processed, notifications appear
```

### Scaling demo
```bash
docker compose up -d --scale notification-service=3 --no-recreate
```
(Remove the `ports:` line of that service first, or Docker will complain about the port clash.) The instances share `notification-service.events`. RabbitMQ spreads messages across them, and idempotency prevents duplicates.

---

## Running a single service on its own

Each service is a standalone FastAPI app:

```bash
cd services/order-service
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=sqlite:///./order.db JWT_SECRET=dev-secret INTERNAL_API_KEY=dev-key EVENTS_ENABLED=false
alembic upgrade head
uvicorn app.main:app --reload --port 8003
```

To run the frontend with hot reload against the dockerized backend: `cd frontend && npm install && npm run dev` (http://localhost:5173, proxies `/api` to `localhost:8080`).

---

## Testing

**Unit and integration tests (pytest)**: every service has its own suite. It uses SQLite, replaces RabbitMQ with an in-memory publisher, and fakes downstream services.

```bash
# inside the running containers
for s in auth restaurant order payment inventory delivery notification; do
  docker compose exec $s-service pytest -q
done
# or locally:  cd services/order-service && pip install -r requirements.txt && pytest -q
```

They cover registration/login/JWT, password hashing, RBAC and unauthorized access, restaurant and menu management, stock reservation, commit, release and restock, idempotent reservations, successful, failed and retried payments, the payment service being down, COD, rejection with refund, cancellation rules, invalid state transitions, delivery assignment (first available, busy partners, decline/reassign, cancellation), notification fan-out and preferences, duplicate-event idempotency, and the circuit breaker.

**End-to-end test (whole stack, through the gateway)**:

```bash
pip install requests
GATEWAY_URL=http://localhost:8080 DEMO_PASSWORD=Demo@12345 python scripts/e2e_test.py
```
This runs about 30 checks: auth and RBAC, menu → inventory sync over RabbitMQ, order → pay → accept → prepare → ready → auto-assign → deliver, review → rating event, declined card → release → retry, rejection → refund and restock, shortage → 409, cancel → release, and notifications.

**Postman**: import `postman/FoodFlow.postman_collection.json` and run the folders in order. The login requests store tokens in collection variables automatically.

---

## Configuration

Everything is set through environment variables (`.env`). There are no credentials in the code.

| Variable | Purpose |
|---|---|
| `JWT_SECRET`, `JWT_EXPIRE_MINUTES` | JWT signing key and lifetime (shared by all services for local verification) |
| `INTERNAL_API_KEY` | Protects `/internal/*` service-to-service endpoints |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | System admin created by auth-service on first start |
| `DEMO_PASSWORD` | Password for seeded demo accounts |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | Broker credentials |
| `*_DB_USER`, `*_DB_PASSWORD` | Credentials of each service's own database |
| `HTTP_TIMEOUT_SECONDS` | Timeout of synchronous calls made by the Order Service |
| `TAX_RATE` | Tax applied to order subtotals (default 5%) |
| `PAYMENT_RANDOM_FAILURE_RATE` | e.g. `0.2` makes 20% of UPI/card payments fail at random |

## Troubleshooting

* **Port already in use**: change `GATEWAY_PORT` in `.env`, or the host ports in `docker-compose.yml`.
* **"Set JWT_SECRET in .env"**: you skipped `cp .env.example .env`.
* **Start from scratch** (wipes all data): `docker compose down -v && docker compose up --build`.
* **A service is unhealthy**: `docker compose logs -f order-service`. Health also checks the DB and the RabbitMQ consumer.
* **Dead-lettered events**: RabbitMQ UI → Queues → `*.dlq`.

## Design decisions and limits

* JWTs are verified locally in each service with a shared secret. That's simple for a student project. In production you'd use asymmetric keys (RS256) so only auth-service can sign.
* Events are published right after the DB commit, with confirms and retries. A crash in that small window could lose an event. A *transactional outbox* is the next step if you need full guarantees.
* Delivery assignment is "first available partner", as the brief asks. There's no GPS tracking.
* Payments, refunds and e-mail are simulated. No real gateway or SMTP server is contacted.
* Unpaid reservations stay held until the customer pays or cancels. A reservation-expiry job would be a natural extension.

---

## Single-container deployment (public demo link)

[deploy/single-container/](deploy/single-container/) packs the whole platform into one image: the 7 services, PostgreSQL (still one database per service), RabbitMQ and the Nginx gateway, run by supervisord. It is meant for a single VM or for a quick public demo from your own machine.

```bash
docker build -f deploy/single-container/Dockerfile -t foodflow-single .
docker run -d --name foodflow -p 7860:7860 foodflow-single      # http://localhost:7860
cloudflared tunnel --url http://localhost:7860                   # prints a public https://….trycloudflare.com link
```

JWT and internal API secrets are generated at each start unless you pass them with `-e`. Demo data is seeded automatically.
