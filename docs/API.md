# FoodFlow — API reference

Deliverable 4: every endpoint of every service.

All public endpoints are reached **through the gateway** at `http://localhost:8080`. Each service also exposes interactive Swagger docs on its own port (`http://localhost:8001/docs` … `8007/docs`), which shows the full request/response schemas.

* **Auth**: `Authorization: Bearer <JWT>` from `POST /api/auth/login`. The token carries `sub` (user id), `role`, `email` and `name`, and expires after `JWT_EXPIRE_MINUTES`.
* **Errors**: FastAPI style, `{"detail": "..."}`. Validation errors return 422 with field details. Stock shortages return 409 with `{"detail": {"message": ..., "shortages": [{menu_item_id, requested, available}]}}`. If a service is down the gateway returns `503 {"detail": "Service temporarily unavailable…"}`.
* **Internal endpoints** (`/internal/*`) are used only between services. They need the `X-Internal-Key` header, and the gateway blocks them (404).
* Money values are decimal strings, e.g. `"576.00"`.

## Typical request bodies

```http
POST /api/auth/register
{"email":"asha@example.com","password":"Secret123!","full_name":"Asha","role":"CUSTOMER","phone":"+91 98300 00000"}

POST /api/auth/login
{"email":"asha@example.com","password":"Secret123!"}
→ {"access_token":"eyJ...","token_type":"bearer","expires_in":7200,"user":{...}}

POST /api/restaurants/{id}/menu                (RESTAURANT_ADMIN, owner)
{"name":"Paneer Tikka","price":220,"category_id":1,"is_veg":true,"initial_stock":40}

POST /api/orders                                (CUSTOMER)
{"restaurant_id":1,"items":[{"menu_item_id":1,"quantity":2}],"delivery_address":"12 Park St, Kolkata","special_instructions":"less spicy"}
→ 201 {"id":7,"status":"PAYMENT_PENDING","subtotal":"440.00","delivery_fee":"30.00","tax":"22.00","total_amount":"492.00",...}

POST /api/orders/{id}/pay                       (CUSTOMER)
{"payment_method":"UPI","upi_id":"asha@okbank"}          → CONFIRMED
{"payment_method":"CARD","card_last4":"0000"}             → PAYMENT_FAILED (simulated decline)
{"payment_method":"COD"}                                  → CONFIRMED, payment_status COD_PENDING
{"payment_method":"UPI","simulate_failure":true}          → PAYMENT_FAILED

PATCH /api/orders/{id}/status                   (RESTAURANT_ADMIN, owner)
{"status":"ACCEPTED" | "REJECTED" | "PREPARING" | "READY_FOR_PICKUP", "note":"optional"}

PATCH /api/deliveries/{delivery_id}/status      (DELIVERY_PARTNER, assigned)
{"status":"ACCEPTED" | "PICKED_UP" | "OUT_FOR_DELIVERY" | "DELIVERED"}
```

## Authentication & User Service

_auth-service:8000 · host 8001_

| Method | Path | Access | Purpose |
|---|---|---|---|
| `POST` | `/api/auth/register` | public | register |
| `POST` | `/api/auth/login` | public | login |
| `GET` | `/api/auth/me` | any logged-in user | me |
| `POST` | `/api/auth/verify` | any logged-in user | Validates the bearer token and returns its claims (useful for demos/Postman). |
| `GET` | `/api/users/me/profile` | any logged-in user | get profile |
| `PUT` | `/api/users/me/profile` | any logged-in user | update profile |
| `GET` | `/api/users/me/addresses` | any logged-in user | list addresses |
| `POST` | `/api/users/me/addresses` | any logged-in user | add address |
| `PUT` | `/api/users/me/addresses/{address_id}` | any logged-in user | update address |
| `DELETE` | `/api/users/me/addresses/{address_id}` | any logged-in user | delete address |
| `GET` | `/api/users` | SYSTEM_ADMIN | list users |
| `GET` | `/api/users/stats` | SYSTEM_ADMIN | user stats |
| `GET` | `/api/users/{user_id}` | SYSTEM_ADMIN | get user |
| `PATCH` | `/api/users/{user_id}/status` | SYSTEM_ADMIN | set user status |
| `GET` | `/internal/users/{user_id}` | internal (X-Internal-Key) | internal get user |
| `GET` | `/health` | public | Liveness + DB + RabbitMQ consumer check |

## Restaurant & Menu Service

_restaurant-service:8000 · host 8002_

| Method | Path | Access | Purpose |
|---|---|---|---|
| `GET` | `/api/restaurants` | public | list restaurants |
| `GET` | `/api/restaurants/cuisines` | public | list cuisines |
| `GET` | `/api/restaurants/mine` | RESTAURANT_ADMIN | my restaurants |
| `GET` | `/api/restaurants/admin/all` | SYSTEM_ADMIN | admin all |
| `GET` | `/api/restaurants/admin/stats` | SYSTEM_ADMIN | admin stats |
| `POST` | `/api/restaurants` | RESTAURANT_ADMIN | create restaurant |
| `GET` | `/api/restaurants/{restaurant_id}` | public | get restaurant |
| `PUT` | `/api/restaurants/{restaurant_id}` | RESTAURANT_ADMIN, SYSTEM_ADMIN | update restaurant |
| `PATCH` | `/api/restaurants/{restaurant_id}/operating-status` | RESTAURANT_ADMIN, SYSTEM_ADMIN | set operating status |
| `PATCH` | `/api/restaurants/{restaurant_id}/active` | SYSTEM_ADMIN | set active |
| `PUT` | `/api/restaurants/{restaurant_id}/hours` | RESTAURANT_ADMIN, SYSTEM_ADMIN | set hours |
| `GET` | `/api/restaurants/{restaurant_id}/categories` | public | list categories |
| `POST` | `/api/restaurants/{restaurant_id}/categories` | RESTAURANT_ADMIN, SYSTEM_ADMIN | create category |
| `DELETE` | `/api/restaurants/{restaurant_id}/categories/{category_id}` | RESTAURANT_ADMIN, SYSTEM_ADMIN | delete category |
| `GET` | `/api/restaurants/{restaurant_id}/menu` | public | get menu |
| `POST` | `/api/restaurants/{restaurant_id}/menu` | RESTAURANT_ADMIN, SYSTEM_ADMIN | create menu item |
| `PUT` | `/api/restaurants/{restaurant_id}/menu/{item_id}` | RESTAURANT_ADMIN, SYSTEM_ADMIN | update menu item |
| `PATCH` | `/api/restaurants/{restaurant_id}/menu/{item_id}/availability` | RESTAURANT_ADMIN, SYSTEM_ADMIN | set item availability |
| `DELETE` | `/api/restaurants/{restaurant_id}/menu/{item_id}` | RESTAURANT_ADMIN, SYSTEM_ADMIN | delete menu item |
| `GET` | `/health` | public | Liveness + DB + RabbitMQ consumer check |

## Inventory Service

_inventory-service:8000 · host 8005_

| Method | Path | Access | Purpose |
|---|---|---|---|
| `GET` | `/api/inventory/restaurant/{restaurant_id}` | public | restaurant availability |
| `POST` | `/api/inventory/availability` | public | check availability |
| `GET` | `/api/inventory/manage/restaurant/{restaurant_id}` | RESTAURANT_ADMIN, SYSTEM_ADMIN | manage list |
| `PUT` | `/api/inventory/items/{menu_item_id}` | RESTAURANT_ADMIN, SYSTEM_ADMIN | set stock |
| `POST` | `/api/inventory/items/{menu_item_id}/adjust` | RESTAURANT_ADMIN, SYSTEM_ADMIN | adjust stock |
| `GET` | `/api/inventory/reservations/{order_id}` | SYSTEM_ADMIN | order reservations |
| `POST` | `/internal/inventory/reservations` | internal (X-Internal-Key) | create reservation |
| `POST` | `/internal/inventory/reservations/{reservation_ref}/commit` | internal (X-Internal-Key) | commit reservation |
| `POST` | `/internal/inventory/reservations/{reservation_ref}/release` | internal (X-Internal-Key) | release reservation |
| `GET` | `/health` | public | Liveness + DB + RabbitMQ consumer check |

## Order Management Service

_order-service:8000 · host 8003_

| Method | Path | Access | Purpose |
|---|---|---|---|
| `POST` | `/api/orders` | CUSTOMER | place order |
| `GET` | `/api/orders/my` | CUSTOMER | my orders |
| `GET` | `/api/orders/restaurant/incoming` | RESTAURANT_ADMIN | restaurant orders |
| `GET` | `/api/orders/restaurant/stats` | RESTAURANT_ADMIN | restaurant stats |
| `GET` | `/api/orders/admin/all` | SYSTEM_ADMIN | admin orders |
| `GET` | `/api/orders/admin/stats` | SYSTEM_ADMIN | admin stats |
| `GET` | `/api/orders/{order_id}` | any logged-in user | get order |
| `GET` | `/api/orders/{order_id}/history` | any logged-in user | get history |
| `POST` | `/api/orders/{order_id}/pay` | CUSTOMER | pay |
| `PATCH` | `/api/orders/{order_id}/status` | RESTAURANT_ADMIN, SYSTEM_ADMIN | update status |
| `POST` | `/api/orders/{order_id}/cancel` | CUSTOMER, SYSTEM_ADMIN | cancel |
| `POST` | `/api/orders/{order_id}/review` | CUSTOMER | review |
| `GET` | `/health` | public | Liveness + DB + RabbitMQ consumer check |

## Payment Service

_payment-service:8000 · host 8004_

| Method | Path | Access | Purpose |
|---|---|---|---|
| `GET` | `/api/payments/my` | CUSTOMER | my payments |
| `GET` | `/api/payments/order/{order_id}` | any logged-in user | payments for order |
| `GET` | `/api/payments/admin/all` | SYSTEM_ADMIN | all payments |
| `GET` | `/api/payments/admin/stats` | SYSTEM_ADMIN | payment stats |
| `POST` | `/internal/payments/process` | internal (X-Internal-Key) | process |
| `GET` | `/health` | public | Liveness + DB + RabbitMQ consumer check |

## Delivery Management Service

_delivery-service:8000 · host 8006_

| Method | Path | Access | Purpose |
|---|---|---|---|
| `GET` | `/api/deliveries/partners/me` | DELIVERY_PARTNER | my profile |
| `PUT` | `/api/deliveries/partners/me` | DELIVERY_PARTNER | update profile |
| `PATCH` | `/api/deliveries/partners/me/availability` | DELIVERY_PARTNER | set availability |
| `GET` | `/api/deliveries/assigned` | DELIVERY_PARTNER | assigned |
| `GET` | `/api/deliveries/history` | DELIVERY_PARTNER | history |
| `PATCH` | `/api/deliveries/{delivery_id}/status` | DELIVERY_PARTNER | change status |
| `POST` | `/api/deliveries/{delivery_id}/decline` | DELIVERY_PARTNER | decline delivery |
| `GET` | `/api/deliveries/order/{order_id}` | any logged-in user | by order |
| `GET` | `/api/deliveries/admin/partners` | SYSTEM_ADMIN | all partners |
| `PATCH` | `/api/deliveries/admin/partners/{partner_id}/active` | SYSTEM_ADMIN | set partner active |
| `GET` | `/api/deliveries/admin/all` | SYSTEM_ADMIN | all deliveries |
| `GET` | `/api/deliveries/admin/stats` | SYSTEM_ADMIN | stats |
| `GET` | `/health` | public | Liveness + DB + RabbitMQ consumer check |

## Notification Service

_notification-service:8000 · host 8007_

| Method | Path | Access | Purpose |
|---|---|---|---|
| `GET` | `/api/notifications` | any logged-in user | list notifications |
| `GET` | `/api/notifications/unread-count` | any logged-in user | unread count |
| `PATCH` | `/api/notifications/{notification_id}/read` | any logged-in user | mark read |
| `POST` | `/api/notifications/read-all` | any logged-in user | mark all read |
| `GET` | `/api/notifications/preferences` | any logged-in user | get preferences |
| `PUT` | `/api/notifications/preferences` | any logged-in user | set preferences |
| `GET` | `/api/notifications/admin/recent` | SYSTEM_ADMIN | recent |
| `GET` | `/health` | public | Liveness + DB + RabbitMQ consumer check |
