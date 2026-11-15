"""Events consumed by the Delivery Service."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.messaging import idempotent_handler
from app.models import Delivery, DeliveryPartner, ProcessedEvent
from app.services import cancel, ensure_partner, try_assign

QUEUE = "delivery-service.events"
ROUTING_KEYS = ["UserRegistered", "UserStatusChanged", "RestaurantAccepted", "FoodReady", "OrderCancelled"]


def on_user_registered(db: Session, event: dict):
    d = event["data"]
    if d.get("role") == "DELIVERY_PARTNER":
        ensure_partner(db, d["user_id"], d.get("full_name", ""), d.get("phone"))


def on_user_status(db: Session, event: dict):
    d = event["data"]
    if d.get("role") == "DELIVERY_PARTNER":
        partner = db.scalar(select(DeliveryPartner).where(DeliveryPartner.user_id == d["user_id"]))
        if partner:
            partner.is_active = bool(d["is_active"])


def _get_or_create_delivery(db: Session, event: dict) -> Delivery:
    order_id = event["order_id"]
    delivery = db.scalar(select(Delivery).where(Delivery.order_id == order_id))
    if delivery is None:
        d = event["data"]
        delivery = Delivery(
            order_id=order_id, customer_id=d["customer_id"], restaurant_id=d["restaurant_id"],
            restaurant_owner_id=d.get("restaurant_owner_id"), restaurant_name=d.get("restaurant_name", ""),
            pickup_address=d.get("restaurant_address", ""), delivery_address=d.get("delivery_address", ""),
            order_total=d.get("total_amount", 0), payment_method=d.get("payment_method"),
        )
        db.add(delivery)
        db.flush()
    return delivery


def on_restaurant_accepted(db: Session, event: dict):
    """Assign a rider as soon as the restaurant accepts, so they arrive while food is cooked."""
    return try_assign(db, _get_or_create_delivery(db, event))


def on_food_ready(db: Session, event: dict):
    delivery = _get_or_create_delivery(db, event)
    delivery.food_ready = True
    return try_assign(db, delivery)


def on_order_cancelled(db: Session, event: dict):
    delivery = db.scalar(select(Delivery).where(Delivery.order_id == event["order_id"]))
    if delivery:
        return cancel(db, delivery)


handle_event = idempotent_handler(SessionLocal, ProcessedEvent, {
    "UserRegistered": on_user_registered,
    "UserStatusChanged": on_user_status,
    "RestaurantAccepted": on_restaurant_accepted,
    "FoodReady": on_food_ready,
    "OrderCancelled": on_order_cancelled,
})
