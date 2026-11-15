from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.messaging import publisher
from app.core.security import (
    CUSTOMER, DELIVERY_PARTNER, RESTAURANT_ADMIN, SYSTEM_ADMIN, CurrentUser, get_current_user, require_roles,
)
from app.models import Delivery, DeliveryPartner
from app.schemas import ActiveUpdate, AvailabilityUpdate, DeliveryOut, DeliveryStatusUpdate, PartnerOut, PartnerUpdate
from app.services import ACTIVE, assign_pending, decline, ensure_partner, update_status

router = APIRouter(prefix="/api/deliveries", tags=["Deliveries"])
partner_only = require_roles(DELIVERY_PARTNER)
admin_only = require_roles(SYSTEM_ADMIN)


def _out(d: Delivery) -> DeliveryOut:
    out = DeliveryOut.model_validate(d)
    if d.partner:
        out.partner_name, out.partner_phone = d.partner.name, d.partner.phone
    return out


def _me(db: Session, user: CurrentUser) -> DeliveryPartner:
    partner = ensure_partner(db, user.id, user.name)
    db.commit()
    return partner


def _my_delivery(db: Session, delivery_id: int, partner: DeliveryPartner) -> Delivery:
    d = db.get(Delivery, delivery_id)
    if d is None or d.partner_id != partner.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Delivery not found")
    return d


# ---------------------------------------------------------------- partner profile
@router.get("/partners/me", response_model=PartnerOut)
def my_profile(user: CurrentUser = Depends(partner_only), db: Session = Depends(get_db)):
    return _me(db, user)


@router.put("/partners/me", response_model=PartnerOut)
def update_profile(body: PartnerUpdate, user: CurrentUser = Depends(partner_only), db: Session = Depends(get_db)):
    partner = _me(db, user)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(partner, k, v)
    db.commit()
    db.refresh(partner)
    return partner


@router.patch("/partners/me/availability", response_model=PartnerOut)
def set_availability(body: AvailabilityUpdate, user: CurrentUser = Depends(partner_only), db: Session = Depends(get_db)):
    partner = _me(db, user)
    if not partner.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your partner account is suspended")
    partner.is_available = body.is_available
    events = assign_pending(db) if body.is_available else []
    db.commit()
    db.refresh(partner)
    publisher.publish_many(events)
    return partner


# ---------------------------------------------------------------- partner deliveries
@router.get("/assigned", response_model=list[DeliveryOut])
def assigned(user: CurrentUser = Depends(partner_only), db: Session = Depends(get_db)):
    partner = _me(db, user)
    rows = db.scalars(select(Delivery).where(Delivery.partner_id == partner.id, Delivery.status.in_(ACTIVE)).order_by(Delivery.id)).all()
    return [_out(d) for d in rows]


@router.get("/history", response_model=list[DeliveryOut])
def history(user: CurrentUser = Depends(partner_only), db: Session = Depends(get_db)):
    partner = _me(db, user)
    rows = db.scalars(select(Delivery).where(Delivery.partner_id == partner.id, Delivery.status == "DELIVERED")
                      .order_by(Delivery.delivered_at.desc())).all()
    return [_out(d) for d in rows]


@router.patch("/{delivery_id}/status", response_model=DeliveryOut)
def change_status(delivery_id: int, body: DeliveryStatusUpdate, user: CurrentUser = Depends(partner_only), db: Session = Depends(get_db)):
    partner = _me(db, user)
    d = _my_delivery(db, delivery_id, partner)
    events = update_status(db, d, body.status)
    db.commit()
    db.refresh(d)
    publisher.publish_many(events)
    return _out(d)


@router.post("/{delivery_id}/decline", response_model=DeliveryOut)
def decline_delivery(delivery_id: int, user: CurrentUser = Depends(partner_only), db: Session = Depends(get_db)):
    partner = _me(db, user)
    d = _my_delivery(db, delivery_id, partner)
    events = decline(db, d)
    db.commit()
    db.refresh(d)
    publisher.publish_many(events)
    return _out(d)


# ---------------------------------------------------------------- order tracking
@router.get("/order/{order_id}", response_model=DeliveryOut)
def by_order(order_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    d = db.scalar(select(Delivery).where(Delivery.order_id == order_id))
    allowed = d is not None and (
        user.is_admin
        or (user.role == CUSTOMER and d.customer_id == user.id)
        or (user.role == RESTAURANT_ADMIN and d.restaurant_owner_id == user.id)
        or (user.role == DELIVERY_PARTNER and d.partner is not None and d.partner.user_id == user.id)
    )
    if not allowed:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No delivery for this order yet")
    return _out(d)


# ---------------------------------------------------------------- admin
@router.get("/admin/partners", response_model=list[PartnerOut])
def all_partners(_: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)):
    return db.scalars(select(DeliveryPartner).order_by(DeliveryPartner.id)).all()


@router.patch("/admin/partners/{partner_id}/active", response_model=PartnerOut)
def set_partner_active(partner_id: int, body: ActiveUpdate, _: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)):
    partner = db.get(DeliveryPartner, partner_id)
    if partner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Partner not found")
    partner.is_active = body.is_active
    if not body.is_active:
        partner.is_available = False
    db.commit()
    db.refresh(partner)
    return partner


@router.get("/admin/all", response_model=list[DeliveryOut])
def all_deliveries(_: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)):
    return [_out(d) for d in db.scalars(select(Delivery).order_by(Delivery.id.desc()).limit(300)).all()]


@router.get("/admin/stats")
def stats(_: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)):
    by_status = dict(db.execute(select(Delivery.status, func.count()).group_by(Delivery.status)).all())
    partners = db.scalar(select(func.count()).select_from(DeliveryPartner)) or 0
    online = db.scalar(select(func.count()).select_from(DeliveryPartner).where(DeliveryPartner.is_available.is_(True))) or 0
    busy = db.scalar(select(func.count()).select_from(DeliveryPartner).where(DeliveryPartner.current_delivery_id.isnot(None))) or 0
    return {"by_status": by_status, "partners": partners, "online": online, "busy": busy}
