from datetime import datetime, time, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.clients import breaker_states
from app.core.database import get_db
from app.core.messaging import publisher
from app.core.security import (
    CUSTOMER, DELIVERY_PARTNER, RESTAURANT_ADMIN, SYSTEM_ADMIN, CurrentUser, get_current_user, require_roles,
)
from app.models import Order
from app.saga import TERMINAL, cancel_order, create_order, order_event_data, pay_order, restaurant_update
from app.schemas import CancelRequest, OrderCreate, OrderDetail, OrderOut, PaymentRequest, ReviewIn, StatusHistoryOut, StatusUpdate

router = APIRouter(prefix="/api/orders", tags=["Orders"])

ACTIVE_RESTAURANT_STATUSES = ["CONFIRMED", "ACCEPTED", "PREPARING", "READY_FOR_PICKUP"]


def _get_order(db: Session, order_id: int) -> Order:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return order


def _can_view(order: Order, user: CurrentUser) -> bool:
    return (
        user.is_admin
        or (user.role == CUSTOMER and order.customer_id == user.id)
        or (user.role == RESTAURANT_ADMIN and order.restaurant_owner_id == user.id)
        or (user.role == DELIVERY_PARTNER and order.delivery_partner_id == user.id)
    )


def _visible_order(db: Session, order_id: int, user: CurrentUser) -> Order:
    order = _get_order(db, order_id)
    if not _can_view(order, user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return order


def _today_start() -> datetime:
    return datetime.combine(datetime.now(timezone.utc).date(), time.min, tzinfo=timezone.utc)


# ---------------------------------------------------------------- customer
@router.post("", response_model=OrderDetail, status_code=201)
def place_order(body: OrderCreate, user: CurrentUser = Depends(require_roles(CUSTOMER)), db: Session = Depends(get_db)):
    return create_order(db, user, body)


@router.get("/my", response_model=list[OrderOut])
def my_orders(status_filter: Optional[str] = Query(default=None, alias="status"),
              user: CurrentUser = Depends(require_roles(CUSTOMER)), db: Session = Depends(get_db)):
    q = select(Order).where(Order.customer_id == user.id)
    if status_filter:
        q = q.where(Order.status == status_filter.upper())
    return db.scalars(q.order_by(Order.id.desc())).all()


# ---------------------------------------------------------------- restaurant
@router.get("/restaurant/incoming", response_model=list[OrderOut])
def restaurant_orders(
    scope: str = Query(default="active", pattern="^(active|all|completed)$"),
    restaurant_id: Optional[int] = None,
    user: CurrentUser = Depends(require_roles(RESTAURANT_ADMIN)),
    db: Session = Depends(get_db),
):
    q = select(Order).where(Order.restaurant_owner_id == user.id)
    if restaurant_id:
        q = q.where(Order.restaurant_id == restaurant_id)
    if scope == "active":
        q = q.where(Order.status.in_(ACTIVE_RESTAURANT_STATUSES))
    elif scope == "completed":
        q = q.where(Order.status.in_(["PICKED_UP", "OUT_FOR_DELIVERY", "DELIVERED", "REJECTED", "CANCELLED"]))
    else:
        q = q.where(Order.status.notin_(["CREATED", "PAYMENT_PENDING", "PAYMENT_FAILED"]))
    return db.scalars(q.order_by(Order.id.desc())).all()


@router.get("/restaurant/stats")
def restaurant_stats(user: CurrentUser = Depends(require_roles(RESTAURANT_ADMIN)), db: Session = Depends(get_db)):
    base = select(func.count()).select_from(Order).where(Order.restaurant_owner_id == user.id)
    revenue = db.scalar(select(func.coalesce(func.sum(Order.subtotal), 0)).where(
        Order.restaurant_owner_id == user.id, Order.status == "DELIVERED")) or 0
    return {
        "active_orders": db.scalar(base.where(Order.status.in_(ACTIVE_RESTAURANT_STATUSES))) or 0,
        "awaiting_acceptance": db.scalar(base.where(Order.status == "CONFIRMED")) or 0,
        "orders_today": db.scalar(base.where(Order.created_at >= _today_start(), Order.status.notin_(["CREATED", "PAYMENT_PENDING", "PAYMENT_FAILED"]))) or 0,
        "delivered_total": db.scalar(base.where(Order.status == "DELIVERED")) or 0,
        "revenue_delivered": float(revenue),
    }


# ---------------------------------------------------------------- admin
@router.get("/admin/all", response_model=list[OrderOut])
def admin_orders(status_filter: Optional[str] = Query(default=None, alias="status"), limit: int = Query(default=200, le=1000),
                 _: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    q = select(Order)
    if status_filter:
        q = q.where(Order.status == status_filter.upper())
    return db.scalars(q.order_by(Order.id.desc()).limit(limit)).all()


@router.get("/admin/stats")
def admin_stats(_: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    by_status = dict(db.execute(select(Order.status, func.count()).group_by(Order.status)).all())
    gmv = db.scalar(select(func.coalesce(func.sum(Order.total_amount), 0)).where(Order.status == "DELIVERED")) or 0
    today = db.scalar(select(func.count()).select_from(Order).where(Order.created_at >= _today_start())) or 0
    return {
        "total_orders": sum(by_status.values()),
        "orders_today": today,
        "by_status": by_status,
        "active_orders": sum(v for k, v in by_status.items() if k not in TERMINAL),
        "gross_merchandise_value": float(gmv),
        "circuit_breakers": breaker_states(),
    }


# ---------------------------------------------------------------- single order
@router.get("/{order_id}", response_model=OrderDetail)
def get_order(order_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return _visible_order(db, order_id, user)


@router.get("/{order_id}/history", response_model=list[StatusHistoryOut])
def get_history(order_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return _visible_order(db, order_id, user).history


@router.post("/{order_id}/pay", response_model=OrderDetail)
def pay(order_id: int, body: PaymentRequest, user: CurrentUser = Depends(require_roles(CUSTOMER)), db: Session = Depends(get_db)):
    return pay_order(db, user, _get_order(db, order_id), body)


@router.patch("/{order_id}/status", response_model=OrderDetail)
def update_status(order_id: int, body: StatusUpdate, user: CurrentUser = Depends(require_roles(RESTAURANT_ADMIN, SYSTEM_ADMIN)),
                  db: Session = Depends(get_db)):
    return restaurant_update(db, user, _get_order(db, order_id), body.status, body.note)


@router.post("/{order_id}/cancel", response_model=OrderDetail)
def cancel(order_id: int, body: CancelRequest, user: CurrentUser = Depends(require_roles(CUSTOMER, SYSTEM_ADMIN)),
           db: Session = Depends(get_db)):
    return cancel_order(db, user, _get_order(db, order_id), body.reason)


@router.post("/{order_id}/review", response_model=OrderDetail)
def review(order_id: int, body: ReviewIn, user: CurrentUser = Depends(require_roles(CUSTOMER)), db: Session = Depends(get_db)):
    order = _get_order(db, order_id)
    if order.customer_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    if order.status != "DELIVERED":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only delivered orders can be reviewed")
    if order.rating is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This order has already been reviewed")
    order.rating = body.rating
    order.review = body.review
    db.commit()
    publisher.publish("OrderReviewed", order.id, order_event_data(order, rating=body.rating, review=body.review))
    return order
