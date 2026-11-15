"""Events consumed by the Order Service."""
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.messaging import idempotent_handler
from app.models import Order, ProcessedEvent
from app.saga import advance_from_delivery, apply_payment_result, order_event_data

QUEUE = "order-service.events"
ROUTING_KEYS = [
    "PaymentSuccessful", "PaymentFailed", "RefundInitiated",
    "DeliveryAssigned", "OrderPickedUp", "OrderOutForDelivery", "OrderDelivered",
]


def _order(db: Session, event: dict) -> Order | None:
    return db.get(Order, event["order_id"]) if event.get("order_id") else None


def on_payment_result(db: Session, event: dict):
    order = _order(db, event)
    if order is None:
        return None
    d = event["data"]
    return apply_payment_result(
        order, success=event["event_type"] == "PaymentSuccessful", method=d.get("method"),
        transaction_id=d.get("transaction_id"), reservation_ref=d.get("reservation_ref"), reason=d.get("failure_reason"),
    )


def on_refund(db: Session, event: dict):
    order = _order(db, event)
    if order is not None:
        order.payment_status = "REFUNDED"


def on_delivery_assigned(db: Session, event: dict):
    order = _order(db, event)
    if order is not None:
        order.delivery_partner_id = event["data"]["partner_user_id"]
        order.delivery_partner_name = event["data"].get("partner_name")


def _delivery_step(new_status: str):
    def handler(db: Session, event: dict):
        order = _order(db, event)
        if order is None:
            return None
        if advance_from_delivery(order, new_status) and new_status == "DELIVERED" and order.payment_method == "COD":
            order.payment_status = "PAID"
        return None
    return handler


handle_event = idempotent_handler(SessionLocal, ProcessedEvent, {
    "PaymentSuccessful": on_payment_result,
    "PaymentFailed": on_payment_result,
    "RefundInitiated": on_refund,
    "DeliveryAssigned": on_delivery_assigned,
    "OrderPickedUp": _delivery_step("PICKED_UP"),
    "OrderOutForDelivery": _delivery_step("OUT_FOR_DELIVERY"),
    "OrderDelivered": _delivery_step("DELIVERED"),
})

__all__ = ["handle_event", "QUEUE", "ROUTING_KEYS", "order_event_data"]
