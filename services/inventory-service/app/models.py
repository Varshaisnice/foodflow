"""inventory_db schema — owned exclusively by the Inventory Service.

Stock model per menu item:
  quantity_available  free stock that can be reserved
  quantity_reserved   held for orders awaiting payment

  reserve : available -= q, reserved += q          (checkout)
  commit  : reserved  -= q                          (payment succeeded, stock consumed)
  release : reserved  -= q, available += q          (payment failed / cancelled before payment)
  restock : available += q                          (paid order rejected/cancelled before preparation)
"""
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    __table_args__ = (
        CheckConstraint("quantity_available >= 0", name="ck_available_non_negative"),
        CheckConstraint("quantity_reserved >= 0", name="ck_reserved_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    menu_item_id: Mapped[int] = mapped_column(Integer, unique=True, index=True, nullable=False)  # restaurant_db.menu_items.id
    restaurant_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)              # restaurant_db.restaurants.id
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False)                               # user_db.users.id
    item_name: Mapped[str] = mapped_column(String(150), default="")
    quantity_available: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quantity_reserved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    low_stock_threshold: Mapped[int] = mapped_column(Integer, default=5)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class StockReservation(Base):
    __tablename__ = "stock_reservations"
    __table_args__ = (UniqueConstraint("reservation_ref", "menu_item_id", name="uq_reservation_item"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reservation_ref: Mapped[str] = mapped_column(String(64), index=True, nullable=False)  # one checkout attempt
    order_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)            # order_db.orders.id
    menu_item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="RESERVED", nullable=False)  # RESERVED|COMMITTED|RELEASED|RESTOCKED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64))
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
