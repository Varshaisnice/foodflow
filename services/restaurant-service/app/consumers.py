"""Events consumed by the Restaurant Service."""
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.messaging import idempotent_handler
from app.models import ProcessedEvent, Restaurant

QUEUE = "restaurant-service.events"
ROUTING_KEYS = ["OrderReviewed"]


def on_order_reviewed(db: Session, event: dict):
    data = event["data"]
    r = db.get(Restaurant, data["restaurant_id"])
    if r is None:
        return None
    rating = Decimal(str(data["rating"]))
    total = r.rating_avg * r.rating_count + rating
    r.rating_count += 1
    r.rating_avg = (total / r.rating_count).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return None


handle_event = idempotent_handler(SessionLocal, ProcessedEvent, {"OrderReviewed": on_order_reviewed})
