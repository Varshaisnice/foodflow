"""Turns domain events into per-user in-app notifications.

Subscribes to every event ("#") so other services never call it directly:
publishers do not wait for, or depend on, notification processing.
"""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.messaging import idempotent_handler
from app.models import Notification, NotificationPreference, ProcessedEvent

log = logging.getLogger("notification.consumer")

QUEUE = "notification-service.events"
ROUTING_KEYS = ["#"]


def _rupees(v) -> str:
    try:
        return f"₹{float(v):,.2f}"
    except (TypeError, ValueError):
        return ""


# event_type -> list of (recipient key in data, audience, title, message template)
TEMPLATES: dict[str, list[tuple[str, str, str, str]]] = {
    "OrderCreated": [("customer_id", "CUSTOMER", "Order placed",
                      "Order #{order_id} from {restaurant_name} was created. Complete payment of {total} to confirm it.")],
    "PaymentSuccessful": [("customer_id", "CUSTOMER", "Payment successful",
                           "Payment of {amount} for order #{order_id} succeeded ({method}). Transaction {transaction_id}.")],
    "PaymentFailed": [("customer_id", "CUSTOMER", "Payment failed",
                       "Payment for order #{order_id} failed: {failure_reason}. You can retry from the order page.")],
    "OrderConfirmed": [
        ("customer_id", "CUSTOMER", "Order confirmed", "{restaurant_name} has received order #{order_id}."),
        ("restaurant_owner_id", "RESTAURANT_ADMIN", "New incoming order",
         "Order #{order_id} ({total}) from {customer_name} is waiting for acceptance."),
    ],
    "RestaurantAccepted": [("customer_id", "CUSTOMER", "Order accepted", "{restaurant_name} accepted order #{order_id}.")],
    "RestaurantRejected": [("customer_id", "CUSTOMER", "Order rejected",
                            "{restaurant_name} could not take order #{order_id}. Any payment will be refunded.")],
    "FoodPreparationStarted": [("customer_id", "CUSTOMER", "Preparing your food", "{restaurant_name} is preparing order #{order_id}.")],
    "FoodReady": [
        ("customer_id", "CUSTOMER", "Order ready", "Order #{order_id} is ready and waiting for pickup."),
        ("delivery_partner_id", "DELIVERY_PARTNER", "Order ready for pickup",
         "Order #{order_id} is ready at {restaurant_name}, {restaurant_address}."),
    ],
    "DeliveryAssigned": [
        ("partner_user_id", "DELIVERY_PARTNER", "New delivery assigned",
         "Pick up order #{order_id} from {restaurant_name} and deliver to {delivery_address}."),
        ("customer_id", "CUSTOMER", "Delivery partner assigned", "{partner_name} will deliver order #{order_id}."),
    ],
    "OrderPickedUp": [("customer_id", "CUSTOMER", "Order picked up", "{partner_name} picked up order #{order_id}.")],
    "OrderOutForDelivery": [("customer_id", "CUSTOMER", "Out for delivery", "Order #{order_id} is on its way!")],
    "OrderDelivered": [
        ("customer_id", "CUSTOMER", "Order delivered", "Order #{order_id} was delivered. Enjoy your meal — and leave a rating!"),
        ("restaurant_owner_id", "RESTAURANT_ADMIN", "Order delivered", "Order #{order_id} was delivered to the customer."),
    ],
    "OrderCancelled": [
        ("customer_id", "CUSTOMER", "Order cancelled", "Order #{order_id} was cancelled: {reason}."),
        ("restaurant_owner_id", "RESTAURANT_ADMIN", "Order cancelled", "Order #{order_id} was cancelled."),
    ],
    "RefundInitiated": [("customer_id", "CUSTOMER", "Refund processed", "A refund of {amount} for order #{order_id} has been processed ({refund_ref}).")],
}

# Restaurant owners only care about cancellations of orders they had actually received.
OWNER_RELEVANT_CANCEL_STATUSES = {"CONFIRMED", "ACCEPTED", "PREPARING"}


class _SafeDict(dict):
    def __missing__(self, key):
        return "-"


def build_notifications(event: dict) -> list[Notification]:
    data = event.get("data") or {}
    order_id = event.get("order_id")
    ctx = _SafeDict({k: ("-" if v is None else v) for k, v in data.items()})
    ctx["order_id"] = order_id
    ctx["total"] = _rupees(data.get("total_amount"))
    ctx["amount"] = _rupees(data.get("amount"))
    out = []
    for key, audience, title, template in TEMPLATES.get(event["event_type"], []):
        user_id = data.get(key)
        if not user_id:
            continue
        if event["event_type"] == "OrderCancelled" and audience == "RESTAURANT_ADMIN":
            history_status = data.get("previous_status") or ""
            if history_status and history_status not in OWNER_RELEVANT_CANCEL_STATUSES:
                continue
        out.append(Notification(
            user_id=int(user_id), audience=audience, event_id=event["event_id"], event_type=event["event_type"],
            order_id=order_id, title=title, message=template.format_map(ctx),
        ))
    return out


def _preferences(db: Session, user_id: int) -> NotificationPreference | None:
    return db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user_id))


def on_event(db: Session, event: dict):
    for n in build_notifications(event):
        pref = _preferences(db, n.user_id)
        if pref is not None and (not pref.in_app_enabled or not pref.order_updates):
            continue
        db.add(n)
        if pref is not None and pref.email_enabled:
            # Optional e-mail channel: plug an SMTP/SES sender in here.
            log.info("EMAIL (simulated) to user %s: %s — %s", n.user_id, n.title, n.message)
    return None


handle_event = idempotent_handler(SessionLocal, ProcessedEvent, {t: on_event for t in TEMPLATES})
