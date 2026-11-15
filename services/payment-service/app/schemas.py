from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class ProcessPaymentRequest(BaseModel):
    order_id: int
    customer_id: int
    amount: Decimal = Field(gt=0)
    method: Literal["UPI", "CARD", "COD"]
    idempotency_key: str = Field(min_length=4, max_length=100)
    reservation_ref: Optional[str] = None
    simulate_failure: bool = False
    upi_id: Optional[str] = None
    card_last4: Optional[str] = None


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    transaction_ref: str
    type: str
    amount: Decimal
    status: str
    created_at: datetime


class RefundOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    refund_ref: str
    amount: Decimal
    reason: str
    status: str
    created_at: datetime


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_id: int
    customer_id: int
    amount: Decimal
    method: str
    status: str
    transaction_id: Optional[str]
    failure_reason: Optional[str]
    created_at: datetime
    transactions: list[TransactionOut] = []
    refunds: list[RefundOut] = []
