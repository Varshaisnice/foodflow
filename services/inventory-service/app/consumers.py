"""Events consumed by the Inventory Service (saga participant)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.messaging import idempotent_handler
from app.models import InventoryItem, ProcessedEvent
from app.services import commit, release

QUEUE = "inventory-service.events"
ROUTING_KEYS = [
    "MenuItemCreated", "MenuItemUpdated", "MenuItemDeleted",
    "PaymentSuccessful", "PaymentFailed", "OrderCancelled", "RestaurantRejected",
]


def on_menu_item_created(db: Session, event: dict):
    d = event["data"]
    item = db.scalar(select(InventoryItem).where(InventoryItem.menu_item_id == d["menu_item_id"]))
    if item is None:
        db.add(InventoryItem(
            menu_item_id=d["menu_item_id"], restaurant_id=d["restaurant_id"], owner_id=d["owner_id"],
            item_name=d.get("name", ""), quantity_available=int(d.get("initial_stock", 0)),
        ))


def on_menu_item_updated(db: Session, event: dict):
    d = event["data"]
    item = db.scalar(select(InventoryItem).where(InventoryItem.menu_item_id == d["menu_item_id"]))
    if item is not None:
        item.item_name = d.get("name", item.item_name)


def on_menu_item_deleted(db: Session, event: dict):
    d = event["data"]
    item = db.scalar(select(InventoryItem).where(InventoryItem.menu_item_id == d["menu_item_id"]))
    if item is not None and item.quantity_reserved == 0:
        db.delete(item)


def on_payment_successful(db: Session, event: dict):
    ref = event["data"].get("reservation_ref")
    changed = commit(db, reservation_ref=ref) if ref else commit(db, order_id=event["order_id"])
    if changed:
        return [("InventoryCommitted", event["order_id"], {"reservation_ref": ref})]


def on_payment_failed(db: Session, event: dict):
    ref = event["data"].get("reservation_ref")
    changed = release(db, reservation_ref=ref) if ref else release(db, order_id=event["order_id"])
    if changed:
        return [("InventoryReleased", event["order_id"], {"reservation_ref": ref, "reason": "PAYMENT_FAILED"})]


def on_order_compensation(db: Session, event: dict):
    """Order cancelled or rejected: release holds and put back stock that was never cooked."""
    changed = release(db, order_id=event["order_id"], restock_committed=True)
    if changed:
        return [("InventoryReleased", event["order_id"], {"reason": event["event_type"]})]


handle_event = idempotent_handler(SessionLocal, ProcessedEvent, {
    "MenuItemCreated": on_menu_item_created,
    "MenuItemUpdated": on_menu_item_updated,
    "MenuItemDeleted": on_menu_item_deleted,
    "PaymentSuccessful": on_payment_successful,
    "PaymentFailed": on_payment_failed,
    "OrderCancelled": on_order_compensation,
    "RestaurantRejected": on_order_compensation,
})
