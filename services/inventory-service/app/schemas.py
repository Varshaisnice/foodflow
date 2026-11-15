from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InventoryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    menu_item_id: int
    restaurant_id: int
    item_name: str
    quantity_available: int
    quantity_reserved: int
    low_stock_threshold: int
    updated_at: datetime

    @property
    def in_stock(self) -> bool:
        return self.quantity_available > 0


class AvailabilityOut(BaseModel):
    menu_item_id: int
    quantity_available: int
    in_stock: bool
    low_stock: bool


class StockUpdate(BaseModel):
    quantity_available: int = Field(ge=0, le=1_000_000)
    low_stock_threshold: int = Field(default=5, ge=0, le=10_000)


class StockAdjust(BaseModel):
    delta: int = Field(ge=-1_000_000, le=1_000_000, description="Positive to add stock, negative to remove")


class LineItem(BaseModel):
    menu_item_id: int
    quantity: int = Field(gt=0, le=100)


class AvailabilityCheck(BaseModel):
    items: list[LineItem] = Field(min_length=1)


class ReservationRequest(BaseModel):
    order_id: int
    reservation_ref: str = Field(min_length=4, max_length=64)
    items: list[LineItem] = Field(min_length=1)


class ReservationLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    reservation_ref: str
    order_id: int
    menu_item_id: int
    quantity: int
    status: str
    created_at: datetime


class ReservationResult(BaseModel):
    order_id: int
    reservation_ref: str
    status: str
    lines: list[ReservationLineOut]


class ShortageDetail(BaseModel):
    menu_item_id: int
    requested: int
    available: int
