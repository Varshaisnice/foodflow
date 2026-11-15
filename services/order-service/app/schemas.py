from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

PaymentMethod = Literal["UPI", "CARD", "COD"]
RestaurantSettableStatus = Literal["ACCEPTED", "REJECTED", "PREPARING", "READY_FOR_PICKUP"]


class OrderItemIn(BaseModel):
    menu_item_id: int
    quantity: int = Field(gt=0, le=50)


class OrderCreate(BaseModel):
    restaurant_id: int
    items: list[OrderItemIn] = Field(min_length=1, max_length=50)
    delivery_address: str = Field(min_length=5, max_length=500)
    special_instructions: Optional[str] = Field(default=None, max_length=500)


class PaymentRequest(BaseModel):
    payment_method: PaymentMethod
    simulate_failure: bool = Field(default=False, description="Force the mock gateway to decline")
    upi_id: Optional[str] = Field(default=None, max_length=100)
    card_last4: Optional[str] = Field(default=None, pattern=r"^\d{4}$")


class StatusUpdate(BaseModel):
    status: RestaurantSettableStatus
    note: Optional[str] = Field(default=None, max_length=255)


class CancelRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=255)


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    review: Optional[str] = Field(default=None, max_length=1000)


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    menu_item_id: int
    name: str
    unit_price: Decimal
    quantity: int
    line_total: Decimal


class StatusHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    from_status: Optional[str]
    to_status: str
    actor_role: str
    note: Optional[str]
    created_at: datetime


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    customer_id: int
    customer_name: str
    restaurant_id: int
    restaurant_name: str
    restaurant_address: str
    status: str
    subtotal: Decimal
    delivery_fee: Decimal
    tax: Decimal
    total_amount: Decimal
    payment_method: Optional[str]
    payment_status: str
    payment_transaction_id: Optional[str]
    payment_attempts: int
    delivery_address: str
    special_instructions: Optional[str]
    delivery_partner_id: Optional[int]
    delivery_partner_name: Optional[str]
    cancel_reason: Optional[str]
    rating: Optional[int]
    review: Optional[str]
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemOut]


class OrderDetail(OrderOut):
    history: list[StatusHistoryOut]
