"""Mock payment gateway + refund logic.

Simulation rules (no real gateway is contacted):
  * COD             -> COD_PENDING (confirmed now, collected on delivery)
  * simulate_failure-> FAILED
  * UPI id containing "fail" (e.g. fail@upi)  -> FAILED
  * card ending 0000                           -> FAILED
  * otherwise SUCCESS, unless PAYMENT_RANDOM_FAILURE_RATE triggers a random decline
"""
import json
import random
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Payment, Refund, Transaction
from app.schemas import ProcessPaymentRequest

SETTLED = ("SUCCESS", "COD_PENDING", "COMPLETED")


def _ref(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc):%Y%m%d}-{uuid.uuid4().hex[:10].upper()}"


def simulate_gateway(req: ProcessPaymentRequest) -> tuple[str, str | None]:
    if req.method == "COD":
        return "COD_PENDING", None
    if req.simulate_failure:
        return "FAILED", "Payment declined by bank (simulated)"
    if req.method == "UPI" and req.upi_id and "fail" in req.upi_id.lower():
        return "FAILED", "UPI request rejected by payer (simulated)"
    if req.method == "CARD" and req.card_last4 == "0000":
        return "FAILED", "Card declined: insufficient funds (simulated)"
    if settings.PAYMENT_RANDOM_FAILURE_RATE > 0 and random.random() < settings.PAYMENT_RANDOM_FAILURE_RATE:
        return "FAILED", "Gateway timeout (simulated random failure)"
    return "SUCCESS", None


def payment_event(payment: Payment) -> tuple:
    event_type = "PaymentFailed" if payment.status == "FAILED" else "PaymentSuccessful"
    return (event_type, payment.order_id, {
        "payment_id": payment.id,
        "customer_id": payment.customer_id,
        "amount": float(payment.amount),
        "method": payment.method,
        "status": payment.status,
        "transaction_id": payment.transaction_id,
        "reservation_ref": payment.reservation_ref,
        "failure_reason": payment.failure_reason,
    })


def process_payment(db: Session, req: ProcessPaymentRequest) -> tuple[Payment, list[tuple]]:
    """Returns (payment, events_to_publish). Idempotent per idempotency_key and never double-charges an order."""
    existing = db.scalar(select(Payment).where(Payment.idempotency_key == req.idempotency_key))
    if existing:
        return existing, []
    settled = db.scalar(select(Payment).where(Payment.order_id == req.order_id, Payment.status.in_(SETTLED)))
    if settled:
        return settled, []

    status, reason = simulate_gateway(req)
    txn_ref = _ref("TXN")
    payment = Payment(
        order_id=req.order_id, customer_id=req.customer_id, amount=req.amount, method=req.method, status=status,
        idempotency_key=req.idempotency_key, reservation_ref=req.reservation_ref, transaction_id=txn_ref, failure_reason=reason,
    )
    payment.transactions.append(Transaction(
        transaction_ref=txn_ref,
        type="COD_COLLECTION" if req.method == "COD" else "CHARGE",
        amount=req.amount,
        status={"SUCCESS": "SUCCESS", "FAILED": "FAILED", "COD_PENDING": "PENDING"}[status],
        gateway_response=json.dumps({"simulated": True, "status": status, "reason": reason,
                                     "upi_id": req.upi_id, "card_last4": req.card_last4}),
    ))
    db.add(payment)
    db.flush()
    return payment, [payment_event(payment)]


def refund_order(db: Session, order_id: int, reason: str) -> list[tuple]:
    """Compensating action for cancelled/rejected orders."""
    payment = db.scalar(select(Payment).where(Payment.order_id == order_id, Payment.status.in_(SETTLED)).order_by(Payment.id.desc()))
    if payment is None:
        return []
    if payment.status == "COD_PENDING":
        payment.status = "VOID"  # nothing was collected; no refund needed
        for t in payment.transactions:
            if t.type == "COD_COLLECTION" and t.status == "PENDING":
                t.status = "CANCELLED"
        return []
    if payment.method == "COD":
        return []  # cash already collected at the door is handled offline

    refund_ref = _ref("RFD")
    refund = Refund(order_id=order_id, amount=payment.amount, reason=reason, status="INITIATED", refund_ref=refund_ref)
    payment.refunds.append(refund)
    payment.transactions.append(Transaction(transaction_ref=refund_ref, type="REFUND", amount=payment.amount, status="SUCCESS",
                                            gateway_response=json.dumps({"simulated": True, "refund": True})))
    refund.status = "COMPLETED"  # the mock gateway settles refunds instantly
    payment.status = "REFUNDED"
    return [("RefundInitiated", order_id, {
        "payment_id": payment.id, "customer_id": payment.customer_id, "amount": float(payment.amount),
        "refund_ref": refund_ref, "reason": reason, "status": refund.status,
    })]


def collect_cod(db: Session, order_id: int) -> list[tuple]:
    payment = db.scalar(select(Payment).where(Payment.order_id == order_id, Payment.status == "COD_PENDING"))
    if payment is None:
        return []
    payment.status = "COMPLETED"
    for t in payment.transactions:
        if t.type == "COD_COLLECTION":
            t.status = "SUCCESS"
    return [("PaymentCollected", order_id, {"payment_id": payment.id, "customer_id": payment.customer_id,
                                            "amount": float(payment.amount), "method": "COD"})]
