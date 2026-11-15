# FoodFlow — Architecture

Deliverables 1 and 2: the system architecture diagram, what each service is responsible for, how the services talk to each other, and the folder layout.

## 1. System architecture

```mermaid
flowchart LR
    subgraph Client
        B[Browser<br/>React SPA]
    end

    subgraph Edge
        GW[Nginx API Gateway<br/>:8080]
        FE[frontend<br/>static React build]
    end

    subgraph Services["Microservices (FastAPI, one container each)"]
        AUTH[auth-service]
        REST[restaurant-service]
        ORD[order-service<br/>saga + circuit breaker]
        PAY[payment-service<br/>mock gateway]
        INV[inventory-service]
        DEL[delivery-service]
        NOTI[notification-service]
    end

    subgraph Data["Database per service (PostgreSQL)"]
        UDB[(user_db)]
        RDB[(restaurant_db)]
        ODB[(order_db)]
        PDB[(payment_db)]
        IDB[(inventory_db)]
        DDB[(delivery_db)]
        NDB[(notification_db)]
    end

    MQ{{RabbitMQ<br/>topic exchange foodflow.events}}

    B -->|HTTP| GW
    GW -->|/| FE
    GW -->|/api/auth, /api/users| AUTH
    GW -->|/api/restaurants| REST
    GW -->|/api/orders| ORD
    GW -->|/api/payments| PAY
    GW -->|/api/inventory| INV
    GW -->|/api/deliveries| DEL
    GW -->|/api/notifications| NOTI

    ORD -. REST: validate menu .-> REST
    ORD -. REST: reserve stock .-> INV
    ORD -. REST: charge .-> PAY

    AUTH --- UDB
    REST --- RDB
    ORD --- ODB
    PAY --- PDB
    INV --- IDB
    DEL --- DDB
    NOTI --- NDB

    AUTH <==>|events| MQ
    REST <==> MQ
    ORD <==> MQ
    PAY <==> MQ
    INV <==> MQ
    DEL <==> MQ
    NOTI <==> MQ
```

Key properties:

| Concept | How FoodFlow does it |
|---|---|
| Service independence | 7 separate FastAPI apps, each with its own `requirements.txt`, `Dockerfile`, Alembic migrations and tests. There is no shared Python package; small helpers (`app/core/*`) are **copied** into each service so services stay decoupled. |
| API Gateway | Nginx (`gateway/nginx.conf`) is the only public entry point. It routes `/api/<area>` to a service, strips `X-Internal-Key`, blocks `/internal/*`, rate-limits `/api/auth`, adds `X-Request-ID`, and returns a JSON 503 when a service is down. |
| Synchronous REST | Order → Restaurant (validate items and prices), Order → Inventory (reserve stock), Order → Payment (charge). These calls are `/internal/*` endpoints protected by `X-Internal-Key`, with timeouts and a circuit breaker. |
| Asynchronous messaging | RabbitMQ topic exchange `foodflow.events`. Each service has its own durable queue with retry and dead-letter queues. |
| Database per service | 7 PostgreSQL containers. Services refer to other services' entities by ID only, with no cross-database foreign keys. |
| Security | JWTs are issued by auth-service and verified locally by every service (shared `JWT_SECRET`). RBAC uses `require_roles(...)`. Passwords are hashed with bcrypt. |
| Fault isolation | The gateway resolves upstreams at request time, so one stopped service affects only its own routes. The Order Service degrades gracefully (see §4). Notifications never block business flows. |
| Scalability | Services are stateless (JWT, no sessions). You can run more copies with `docker compose up --scale notification-service=3`: consumers share the queue, and idempotency keeps processing safe. |

## 2. Responsibilities

| Service | Owns | Main responsibilities | Publishes | Consumes |
|---|---|---|---|---|
| **auth-service** | user_db | register/login, bcrypt, JWT, RBAC, profiles, addresses, user admin | UserRegistered, UserStatusChanged | — |
| **restaurant-service** | restaurant_db | restaurants, categories, menu items, prices, availability, opening hours, ratings | RestaurantCreated, RestaurantStatusChanged, MenuItemCreated/Updated/Deleted | OrderReviewed |
| **inventory-service** | inventory_db | stock per menu item, all-or-nothing reservations, commit/release/restock | InventoryReserved, InventoryReservationFailed, InventoryCommitted, InventoryReleased, StockUpdated | MenuItem*, PaymentSuccessful, PaymentFailed, OrderCancelled, RestaurantRejected |
| **order-service** | order_db | order creation, totals, lifecycle state machine, saga orchestration, history, reviews | OrderCreated, PaymentRequested, OrderConfirmed, RestaurantAccepted, RestaurantRejected, FoodPreparationStarted, FoodReady, OrderCancelled, OrderReviewed | PaymentSuccessful/Failed, RefundInitiated, DeliveryAssigned, OrderPickedUp, OrderOutForDelivery, OrderDelivered |
| **payment-service** | payment_db | simulated UPI/card/COD, transaction IDs, ledger, refunds, COD collection | PaymentSuccessful, PaymentFailed, RefundInitiated, PaymentCollected | OrderCancelled, RestaurantRejected, OrderDelivered |
| **delivery-service** | delivery_db | partner profiles, availability, first-available auto-assignment, decline/reassign, delivery status | DeliveryAssigned, DeliveryAccepted, DeliveryDeclined, OrderPickedUp, OrderOutForDelivery, OrderDelivered | UserRegistered, UserStatusChanged, RestaurantAccepted, FoodReady, OrderCancelled |
| **notification-service** | notification_db | per-user in-app notifications, preferences, optional (simulated) e-mail | — | `#` (all events) |

## 3. Communication flow (happy path)

```mermaid
sequenceDiagram
    autonumber
    actor C as Customer
    participant GW as Gateway
    participant O as Order
    participant R as Restaurant
    participant I as Inventory
    participant P as Payment
    participant MQ as RabbitMQ
    participant D as Delivery
    participant N as Notification

    C->>GW: POST /api/orders
    GW->>O: forward (JWT)
    O->>R: GET restaurant + menu (REST)
    O->>O: validate, price, insert CREATED
    O->>I: POST /internal/inventory/reservations (REST)
    I-->>O: 201 reserved
    O->>O: status PAYMENT_PENDING
    O--)MQ: OrderCreated
    MQ--)N: notify customer

    C->>GW: POST /api/orders/{id}/pay
    GW->>O: forward
    O--)MQ: PaymentRequested
    O->>P: POST /internal/payments/process (REST)
    P->>P: simulate, store payment + transaction
    P--)MQ: PaymentSuccessful
    P-->>O: SUCCESS + transaction id
    O->>O: status CONFIRMED
    O--)MQ: OrderConfirmed
    MQ--)I: commit reservation
    MQ--)N: notify customer + restaurant

    Note over O: Restaurant admin: ACCEPTED → PREPARING → READY_FOR_PICKUP
    O--)MQ: RestaurantAccepted
    MQ--)D: create delivery, assign first available partner
    D--)MQ: DeliveryAssigned
    MQ--)O: store partner on order
    MQ--)N: notify partner + customer
    O--)MQ: FoodReady
    MQ--)D: mark food ready (pickup allowed)

    Note over D: Partner: ACCEPTED → PICKED_UP → OUT_FOR_DELIVERY → DELIVERED
    D--)MQ: OrderPickedUp / OrderOutForDelivery / OrderDelivered
    MQ--)O: advance order status
    MQ--)P: settle COD payment
    MQ--)N: notify customer
```

## 4. Saga & compensation (distributed transactions)

There is no distributed database transaction. Each step commits locally and has a compensating action:

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> PAYMENT_PENDING: stock reserved
    CREATED --> CANCELLED: out of stock / inventory down
    PAYMENT_PENDING --> CONFIRMED: PaymentSuccessful
    PAYMENT_PENDING --> PAYMENT_FAILED: PaymentFailed → Inventory releases
    PAYMENT_FAILED --> PAYMENT_PENDING: retry (re-reserve)
    PAYMENT_PENDING --> CANCELLED: customer cancels → release
    PAYMENT_FAILED --> CANCELLED
    CONFIRMED --> ACCEPTED
    CONFIRMED --> REJECTED: refund + restock
    CONFIRMED --> CANCELLED: refund + restock
    ACCEPTED --> PREPARING
    PREPARING --> READY_FOR_PICKUP
    READY_FOR_PICKUP --> PICKED_UP
    PICKED_UP --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED
    DELIVERED --> [*]
```

| Failure | Detected by | Compensation |
|---|---|---|
| Not enough stock | Inventory returns 409 | Order → `CANCELLED` ("Items out of stock"), API returns 409 with shortages |
| Inventory unreachable | timeout / circuit breaker | Order → `CANCELLED`; `OrderCancelled` lets Inventory release anything it reserved before the timeout |
| Payment declined | Payment result | Order → `PAYMENT_FAILED`; Inventory releases **that attempt's** reservation (`reservation_ref`) on `PaymentFailed`. A retry reserves again with a new ref, so a late or duplicate failure event can't release the new hold |
| Payment service down | timeout / circuit breaker | Order stays `PAYMENT_PENDING` with stock still held, and the API returns 503. A late `PaymentSuccessful`/`PaymentFailed` event still settles it. Payment never double-charges: idempotency key, plus at most one settled payment per order |
| Restaurant rejects a paid order | `RestaurantRejected` | Payment refunds (`RefundInitiated` → order `payment_status=REFUNDED`); Inventory restocks committed units; Notification informs the customer |
| Customer/admin cancels | `OrderCancelled` | Same as rejection. A COD payment is voided. Delivery (if any) is cancelled and the partner is freed |
| Out-of-order delivery event | Order consumer raises | The message is retried with a delay (RabbitMQ retry queue) until the order is ready for it |

### Circuit breaker
`order-service/app/clients.py`. After `CIRCUIT_FAILURE_THRESHOLD` (default 3) consecutive failures, the breaker for that dependency **opens**, and calls fail immediately for `CIRCUIT_RESET_SECONDS` (default 30). Then one trial call is allowed (**half-open**). Breaker states appear on the admin dashboard (`GET /api/orders/admin/stats`).

## 5. Folder structure

```
foodflow/
├── docker-compose.yml          # whole platform: 7 services, 7 DBs, RabbitMQ, gateway, frontend, seeder
├── .env.example                # all secrets/config (copy to .env)
├── gateway/                    # Nginx API Gateway (Dockerfile + nginx.conf)
├── frontend/                   # React + Vite + Tailwind SPA (4 dashboards)
│   └── src/{api,context,components,pages/{customer,restaurant,delivery,admin}}
├── services/
│   ├── auth-service/
│   │   ├── app/
│   │   │   ├── core/           # config, database, security (JWT/RBAC), messaging (RabbitMQ)
│   │   │   ├── models.py       # SQLAlchemy models (this service's DB only)
│   │   │   ├── schemas.py      # Pydantic request/response models
│   │   │   ├── routes.py       # REST endpoints
│   │   │   ├── services.py     # business logic
│   │   │   └── main.py         # FastAPI app, lifespan, /health
│   │   ├── alembic/ + alembic.ini
│   │   ├── tests/              # pytest (SQLite + in-memory events)
│   │   ├── Dockerfile
│   │   └── requirements.txt
│   ├── restaurant-service/     # same layout (+ consumers.py)
│   ├── order-service/          # + clients.py (REST + circuit breaker), saga.py (state machine)
│   ├── payment-service/
│   ├── inventory-service/
│   ├── delivery-service/
│   └── notification-service/
├── scripts/                    # seed.py (demo data), e2e_test.py (full lifecycle test)
├── postman/                    # FoodFlow.postman_collection.json
└── docs/                       # this file, DATABASE.md, API.md, EVENTS.md
```

## 6. Build phases

The code is organized in the order of the 9 development phases, so you can walk through it phase by phase in a demo:

| Phase | What to look at |
|---|---|
| 1. Structure & infrastructure | `docker-compose.yml`, `.env.example`, `services/*/app/core/` |
| 2. Auth & Restaurant | `auth-service`, `restaurant-service` |
| 3. Inventory & Order | `inventory-service/app/services.py`, `order-service/app/saga.py` (`create_order`) |
| 4. Payment & order processing | `payment-service/app/services.py`, `saga.py` (`pay_order`, `apply_payment_result`) |
| 5. RabbitMQ & notifications | `app/core/messaging.py`, `*/app/consumers.py`, `notification-service` |
| 6. Delivery | `delivery-service/app/services.py` |
| 7. React frontend | `frontend/src` |
| 8. Docker Compose | `docker-compose.yml`, `gateway/`, every `Dockerfile` |
| 9. Testing & docs | `services/*/tests`, `scripts/e2e_test.py`, `postman/`, `docs/` |
