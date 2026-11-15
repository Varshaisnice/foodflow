from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.messaging import publisher
from app.core.security import CUSTOMER, SYSTEM_ADMIN, CurrentUser, get_current_user, require_internal, require_roles
from app.models import Payment, Refund
from app.schemas import PaymentOut, ProcessPaymentRequest
from app.services import process_payment

router = APIRouter(prefix="/api/payments", tags=["Payments"])
internal_router = APIRouter(prefix="/internal/payments", tags=["Internal"], dependencies=[Depends(require_internal)])


@router.get("/my", response_model=list[PaymentOut])
def my_payments(user: CurrentUser = Depends(require_roles(CUSTOMER)), db: Session = Depends(get_db)):
    return db.scalars(select(Payment).where(Payment.customer_id == user.id).order_by(Payment.id.desc())).all()


@router.get("/order/{order_id}", response_model=list[PaymentOut])
def payments_for_order(order_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Payment).where(Payment.order_id == order_id)
    if not user.is_admin:
        if user.role != CUSTOMER:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed")
        q = q.where(Payment.customer_id == user.id)
    return db.scalars(q.order_by(Payment.id)).all()


@router.get("/admin/all", response_model=list[PaymentOut])
def all_payments(limit: int = Query(default=200, le=1000), _: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    return db.scalars(select(Payment).order_by(Payment.id.desc()).limit(limit)).all()


@router.get("/admin/stats")
def payment_stats(_: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    by_status = dict(db.execute(select(Payment.status, func.count()).group_by(Payment.status)).all())
    by_method = dict(db.execute(select(Payment.method, func.count()).group_by(Payment.method)).all())
    collected = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status.in_(["SUCCESS", "COMPLETED"]))) or 0
    refunded = db.scalar(select(func.coalesce(func.sum(Refund.amount), 0))) or 0
    return {"by_status": by_status, "by_method": by_method, "amount_collected": float(collected), "amount_refunded": float(refunded)}


@internal_router.post("/process", response_model=PaymentOut, status_code=201)
def process(body: ProcessPaymentRequest, db: Session = Depends(get_db)):
    payment, events = process_payment(db, body)
    db.commit()
    db.refresh(payment)
    publisher.publish_many(events)
    return payment
