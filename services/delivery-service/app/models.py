"""delivery_db schema — owned exclusively by the Delivery Management Service."""
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DeliveryPartner(Base):
    __tablename__ = "delivery_partners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, unique=True, index=True, nullable=False)  # user_db.users.id
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20))
    vehicle_type: Mapped[str] = mapped_column(String(30), default="BIKE")
    vehicle_number: Mapped[str | None] = mapped_column(String(30))
    is_available: Mapped[bool] = mapped_column(Boolean, default=False)   # partner's on/off duty toggle
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)       # admin can suspend
    current_delivery_id: Mapped[int | None] = mapped_column(Integer)     # busy while set
    total_deliveries: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    deliveries: Mapped[list["Delivery"]] = relationship(back_populates="partner")


class Delivery(Base):
    __tablename__ = "deliveries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(Integer, unique=True, index=True, nullable=False)  # order_db.orders.id
    partner_id: Mapped[int | None] = mapped_column(ForeignKey("delivery_partners.id"), index=True)
    customer_id: Mapped[int] = mapped_column(Integer, nullable=False)
    restaurant_id: Mapped[int] = mapped_column(Integer, nullable=False)
    restaurant_owner_id: Mapped[int | None] = mapped_column(Integer)
    restaurant_name: Mapped[str] = mapped_column(String(150), default="")
    pickup_address: Mapped[str] = mapped_column(String(255), default="")
    delivery_address: Mapped[str] = mapped_column(Text, default="")
    order_total: Mapped[float] = mapped_column(default=0)
    payment_method: Mapped[str | None] = mapped_column(String(10))
    food_ready: Mapped[bool] = mapped_column(Boolean, default=False)
    # PENDING_ASSIGNMENT | ASSIGNED | ACCEPTED | PICKED_UP | OUT_FOR_DELIVERY | DELIVERED | CANCELLED
    status: Mapped[str] = mapped_column(String(32), default="PENDING_ASSIGNMENT", index=True)
    declined_by: Mapped[str] = mapped_column(String(255), default="")  # comma-separated partner ids
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    picked_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    partner: Mapped[DeliveryPartner | None] = relationship(back_populates="deliveries", lazy="joined")


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64))
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
