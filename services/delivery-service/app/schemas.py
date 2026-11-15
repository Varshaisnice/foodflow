from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

PartnerSettableStatus = Literal["ACCEPTED", "PICKED_UP", "OUT_FOR_DELIVERY", "DELIVERED"]


class PartnerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    name: str
    phone: Optional[str]
    vehicle_type: str
    vehicle_number: Optional[str]
    is_available: bool
    is_active: bool
    current_delivery_id: Optional[int]
    total_deliveries: int
    created_at: datetime


class PartnerUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=20)
    vehicle_type: Optional[Literal["BIKE", "SCOOTER", "BICYCLE", "CAR"]] = None
    vehicle_number: Optional[str] = Field(default=None, max_length=30)


class AvailabilityUpdate(BaseModel):
    is_available: bool


class ActiveUpdate(BaseModel):
    is_active: bool


class DeliveryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_id: int
    partner_id: Optional[int]
    partner_name: Optional[str] = None
    partner_phone: Optional[str] = None
    customer_id: int
    restaurant_id: int
    restaurant_name: str
    pickup_address: str
    delivery_address: str
    order_total: float
    payment_method: Optional[str]
    food_ready: bool
    status: str
    assigned_at: Optional[datetime]
    accepted_at: Optional[datetime]
    picked_up_at: Optional[datetime]
    delivered_at: Optional[datetime]
    created_at: datetime


class DeliveryStatusUpdate(BaseModel):
    status: PartnerSettableStatus
