"""Partner assignment and delivery state machine."""
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import supports_row_locks
from app.models import Delivery, DeliveryPartner

TRANSITIONS = {
    "ASSIGNED": {"ACCEPTED"},
    "ACCEPTED": {"PICKED_UP"},
    "PICKED_UP": {"OUT_FOR_DELIVERY"},
    "OUT_FOR_DELIVERY": {"DELIVERED"},
}
STATUS_EVENTS = {
    "ACCEPTED": "DeliveryAccepted",
    "PICKED_UP": "OrderPickedUp",
    "OUT_FOR_DELIVERY": "OrderOutForDelivery",
    "DELIVERED": "OrderDelivered",
}
ACTIVE = ["ASSIGNED", "ACCEPTED", "PICKED_UP", "OUT_FOR_DELIVERY"]


def now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_partner(db: Session, user_id: int, name: str, phone: str | None = None) -> DeliveryPartner:
    partner = db.scalar(select(DeliveryPartner).where(DeliveryPartner.user_id == user_id))
    if partner is None:
        partner = DeliveryPartner(user_id=user_id, name=name or f"Partner {user_id}", phone=phone)
        db.add(partner)
        db.flush()
    return partner


def delivery_event_data(d: Delivery) -> dict:
    p = d.partner
    return {
        "delivery_id": d.id,
        "customer_id": d.customer_id,
        "restaurant_id": d.restaurant_id,
        "restaurant_owner_id": d.restaurant_owner_id,
        "restaurant_name": d.restaurant_name,
        "delivery_address": d.delivery_address,
        "partner_user_id": p.user_id if p else None,
        "partner_name": p.name if p else None,
        "partner_phone": p.phone if p else None,
        "status": d.status,
    }


def _find_partner(db: Session, exclude_ids: set[int]) -> DeliveryPartner | None:
    """First-available strategy (as required): lowest id that is on duty, active and idle."""
    q = (select(DeliveryPartner)
         .where(DeliveryPartner.is_available.is_(True), DeliveryPartner.is_active.is_(True),
                DeliveryPartner.current_delivery_id.is_(None))
         .order_by(DeliveryPartner.id))
    if exclude_ids:
        q = q.where(DeliveryPartner.id.notin_(sorted(exclude_ids)))
    if supports_row_locks():
        q = q.with_for_update(skip_locked=True)
    return db.scalars(q.limit(1)).first()


def _declined(d: Delivery) -> set[int]:
    return {int(x) for x in d.declined_by.split(",") if x}


def try_assign(db: Session, d: Delivery) -> list[tuple]:
    if d.status != "PENDING_ASSIGNMENT":
        return []
    partner = _find_partner(db, _declined(d))
    if partner is None:
        return []
    d.partner = partner
    d.status = "ASSIGNED"
    d.assigned_at = now()
    partner.current_delivery_id = d.id
    db.flush()
    return [("DeliveryAssigned", d.order_id, delivery_event_data(d))]


def assign_pending(db: Session) -> list[tuple]:
    events = []
    pending = db.scalars(select(Delivery).where(Delivery.status == "PENDING_ASSIGNMENT").order_by(Delivery.id)).all()
    for d in pending:
        new = try_assign(db, d)
        if not new:
            break  # nobody free right now
        events += new
    return events


def _free_partner(d: Delivery) -> None:
    if d.partner and d.partner.current_delivery_id == d.id:
        d.partner.current_delivery_id = None


def update_status(db: Session, d: Delivery, new_status: str) -> list[tuple]:
    if new_status not in TRANSITIONS.get(d.status, set()):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Cannot move delivery from {d.status} to {new_status}")
    if new_status == "PICKED_UP" and not d.food_ready:
        raise HTTPException(status.HTTP_409_CONFLICT, "The restaurant has not marked this order ready for pickup yet")
    d.status = new_status
    if new_status == "ACCEPTED":
        d.accepted_at = now()
    elif new_status == "PICKED_UP":
        d.picked_up_at = now()
    elif new_status == "DELIVERED":
        d.delivered_at = now()
        d.partner.total_deliveries += 1
        _free_partner(d)
    events = [(STATUS_EVENTS[new_status], d.order_id, delivery_event_data(d))]
    if new_status == "DELIVERED":
        db.flush()
        events += assign_pending(db)
    return events


def decline(db: Session, d: Delivery) -> list[tuple]:
    if d.status != "ASSIGNED":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only newly assigned deliveries can be declined")
    declined = _declined(d) | {d.partner_id}
    d.declined_by = ",".join(str(x) for x in sorted(declined))
    _free_partner(d)
    d.partner = None
    d.status = "PENDING_ASSIGNMENT"
    d.assigned_at = None
    db.flush()
    return [("DeliveryDeclined", d.order_id, delivery_event_data(d))] + try_assign(db, d)


def cancel(db: Session, d: Delivery) -> list[tuple]:
    if d.status in ("DELIVERED", "CANCELLED"):
        return []
    _free_partner(d)
    d.status = "CANCELLED"
    db.flush()
    return assign_pending(db)
