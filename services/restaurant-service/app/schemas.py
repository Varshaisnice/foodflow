from datetime import datetime, time
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class HoursIn(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    open_time: time
    close_time: time
    is_closed: bool = False


class HoursOut(HoursIn):
    model_config = ConfigDict(from_attributes=True)


class RestaurantIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str = Field(default="", max_length=2000)
    cuisine: str = Field(min_length=2, max_length=100)
    address: str = Field(min_length=3, max_length=255)
    city: str = Field(default="", max_length=100)
    phone: Optional[str] = Field(default=None, max_length=20)
    image_url: Optional[str] = Field(default=None, max_length=500)
    delivery_fee: Decimal = Field(default=Decimal("30"), ge=0, le=1000)
    avg_prep_minutes: int = Field(default=25, ge=1, le=240)


class RestaurantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    owner_id: int
    name: str
    description: str
    cuisine: str
    address: str
    city: str
    phone: Optional[str]
    image_url: Optional[str]
    delivery_fee: Decimal
    avg_prep_minutes: int
    is_open: bool
    is_active: bool
    rating_avg: Decimal
    rating_count: int
    created_at: datetime


class RestaurantDetail(RestaurantOut):
    operating_hours: list[HoursOut] = []


class OpenStatus(BaseModel):
    is_open: bool


class ActiveStatus(BaseModel):
    is_active: bool


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    sort_order: int = 0


class CategoryOut(CategoryIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    restaurant_id: int


class MenuItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    description: str = Field(default="", max_length=2000)
    price: Decimal = Field(gt=0, le=100000)
    category_id: Optional[int] = None
    is_veg: bool = True
    is_available: bool = True
    image_url: Optional[str] = Field(default=None, max_length=500)


class MenuItemCreate(MenuItemIn):
    initial_stock: int = Field(default=50, ge=0, le=100000, description="Seeds the Inventory Service via MenuItemCreated event")


class MenuItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    restaurant_id: int
    category_id: Optional[int]
    category_name: Optional[str] = None
    name: str
    description: str
    price: Decimal
    is_veg: bool
    is_available: bool
    image_url: Optional[str]


class AvailabilityUpdate(BaseModel):
    is_available: bool
