"""Events consumed by the Payment Service (refund compensation, COD settlement)."""
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.messaging import idempotent_handler
from app.models import ProcessedEvent
from app.services import collect_cod, refund_order

QUEUE = "payment-service.events"
ROUTING_KEYS = ["OrderCancelled", "RestaurantRejected", "OrderDelivered"]


def on_cancelled(db: Session, event: dict):
    reason = event["data"].get("reason") or "Order cancelled"
    return refund_order(db, event["order_id"], reason)


def on_rejected(db: Session, event: dict):
    reason = event["data"].get("note") or "Order rejected by restaurant"
    return refund_order(db, event["order_id"], reason)


def on_delivered(db: Session, event: dict):
    return collect_cod(db, event["order_id"])


handle_event = idempotent_handler(SessionLocal, ProcessedEvent, {
    "OrderCancelled": on_cancelled,
    "RestaurantRejected": on_rejected,
    "OrderDelivered": on_delivered,
})
