# FoodFlow — RabbitMQ events

Deliverable 5: exchanges, queues, routing keys and event definitions.

## Topology

| Object | Name | Type / settings |
|---|---|---|
| Exchange | `foodflow.events` | `topic`, durable. Routing key = event type (e.g. `PaymentSuccessful`) |
| Exchange | `foodflow.dlx` | `direct`, durable — dead-letter exchange |
| Queue (per consumer) | `<service>.events` | durable, `x-dead-letter-exchange=foodflow.dlx`, `x-dead-letter-routing-key=<service>.events` |
| Retry queue | `<service>.events.retry` | durable, `x-message-ttl=EVENT_RETRY_DELAY_MS` (5 s). Dead-letters back to `<service>.events` through the default exchange |
| Dead-letter queue | `<service>.events.dlq` | durable, bound to `foodflow.dlx` with key `<service>.events` |

Every service declares this topology for itself on startup, so start order doesn't matter. A service's `/health` returns 503 until its consumer is bound, and the gateway and seeder wait for healthy services. That way no events published at startup are lost.

### Bindings

| Queue | Routing keys |
|---|---|
| `restaurant-service.events` | `OrderReviewed` |
| `inventory-service.events` | `MenuItemCreated`, `MenuItemUpdated`, `MenuItemDeleted`, `PaymentSuccessful`, `PaymentFailed`, `OrderCancelled`, `RestaurantRejected` |
| `order-service.events` | `PaymentSuccessful`, `PaymentFailed`, `RefundInitiated`, `DeliveryAssigned`, `OrderPickedUp`, `OrderOutForDelivery`, `OrderDelivered` |
| `payment-service.events` | `OrderCancelled`, `RestaurantRejected`, `OrderDelivered` |
| `delivery-service.events` | `UserRegistered`, `UserStatusChanged`, `RestaurantAccepted`, `FoodReady`, `OrderCancelled` |
| `notification-service.events` | `#` (every event; unknown types are ignored) |

## Reliability rules (implemented in `app/core/messaging.py`)

* **Persistent messages** (`delivery_mode=2`) and **publisher confirms**. The publisher reconnects and retries up to 3 times.
* **Manual acknowledgement**: a message is acked only after its handler's DB transaction commits.
* **Retry**: if a handler raises, the message is republished to the retry queue with `x-retry-count+1`. It comes back after 5 s, up to `EVENT_MAX_RETRIES` (3) times.
* **Dead-lettering**: after the retries run out, or for malformed JSON, the message is `nack(requeue=False)` and goes to `<service>.events.dlq`. You can inspect it in the RabbitMQ UI (http://localhost:15672).
* **Idempotency**: every consuming service has a `processed_events(event_id PK)` table. The marker row is inserted **in the same transaction** as the handler's side effects, so a redelivered event is skipped. Follow-up events are published only after that commit.
* **Non-blocking notifications**: nobody calls the Notification Service. If it is down, events wait in its queue.

## Event envelope

```json
{
  "event_id": "5b0e4a0e-4c9f-4bb0-a1d5-0a3f3c1d9e11",
  "event_type": "PaymentSuccessful",
  "order_id": 42,
  "timestamp": "2026-11-14T10:15:30.123456+00:00",
  "source": "payment-service",
  "data": { "...": "event specific" }
}
```

## Event catalogue

Order events carry the same `data` snapshot: `customer_id, customer_name, restaurant_id, restaurant_name, restaurant_address, restaurant_owner_id, delivery_partner_id, status, total_amount, payment_method, payment_status, delivery_address, items[{menu_item_id,name,quantity}]`. That way consumers never need to call the Order Service back.

| Event | Publisher | Consumers | Extra `data` |
|---|---|---|---|
| `UserRegistered` | auth | delivery (creates partner profile) | user_id, email, full_name, phone, role |
| `UserStatusChanged` | auth | delivery | user_id, role, is_active |
| `RestaurantCreated` | restaurant | — (audit) | restaurant_id, owner_id, name |
| `RestaurantStatusChanged` | restaurant | — | restaurant_id, is_open |
| `MenuItemCreated` | restaurant | inventory (creates stock row) | menu_item_id, restaurant_id, owner_id, name, price, initial_stock |
| `MenuItemUpdated` / `MenuItemDeleted` | restaurant | inventory | menu_item_id, … |
| `InventoryReserved` | inventory | — (audit) | reservation_ref, items |
| `InventoryReservationFailed` | inventory | — | reservation_ref, shortages |
| `InventoryCommitted` / `InventoryReleased` | inventory | — | reservation_ref, reason |
| `StockUpdated` | inventory | — | menu_item_id, quantity_available |
| `OrderCreated` | order | notification | order snapshot + reservation_ref |
| `PaymentRequested` | order | — (audit) | order snapshot + reservation_ref |
| `PaymentSuccessful` | payment | order, inventory (commit), notification | payment_id, customer_id, amount, method, status, transaction_id, reservation_ref |
| `PaymentFailed` | payment | order, inventory (release), notification | same + failure_reason |
| `OrderConfirmed` | order | notification (customer + restaurant) | order snapshot |
| `RestaurantAccepted` | order | delivery (assign partner), notification | order snapshot |
| `RestaurantRejected` | order | payment (refund), inventory (restock), notification | order snapshot + note |
| `FoodPreparationStarted` | order | notification | order snapshot |
| `FoodReady` | order | delivery (pickup allowed), notification | order snapshot |
| `DeliveryAssigned` | delivery | order, notification (partner + customer) | delivery_id, partner_user_id, partner_name, partner_phone, … |
| `DeliveryAccepted` / `DeliveryDeclined` | delivery | — | delivery snapshot |
| `OrderPickedUp` / `OrderOutForDelivery` | delivery | order, notification | delivery snapshot |
| `OrderDelivered` | delivery | order, payment (COD settle), notification | delivery snapshot |
| `OrderCancelled` | order | inventory, payment, delivery, notification | order snapshot + reason, previous_status |
| `RefundInitiated` | payment | order, notification | payment_id, customer_id, amount, refund_ref, reason, status |
| `PaymentCollected` | payment | — | payment_id, amount, method=COD |
| `OrderReviewed` | order | restaurant (rating) | order snapshot + rating, review |
