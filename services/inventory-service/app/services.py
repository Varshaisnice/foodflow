"""Stock reservation logic (used by both the REST API and event consumers)."""
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import supports_row_locks
from app.models import InventoryItem, StockReservation


class InsufficientStock(Exception):
    def __init__(self, shortages: list[dict]):
        super().__init__("Insufficient stock")
        self.shortages = shortages


def _lock_items(db: Session, menu_item_ids) -> dict[int, InventoryItem]:
    q = select(InventoryItem).where(InventoryItem.menu_item_id.in_(list(menu_item_ids))).order_by(InventoryItem.menu_item_id)
    if supports_row_locks():
        q = q.with_for_update()  # serialises concurrent checkouts for the same items
    return {i.menu_item_id: i for i in db.scalars(q).all()}


def reserve(db: Session, order_id: int, reservation_ref: str, lines: list[tuple[int, int]]) -> list[StockReservation]:
    """All-or-nothing reservation. Idempotent per reservation_ref. Caller commits."""
    existing = db.scalars(select(StockReservation).where(StockReservation.reservation_ref == reservation_ref)).all()
    if existing:
        return list(existing)

    wanted: dict[int, int] = defaultdict(int)
    for menu_item_id, qty in lines:
        wanted[menu_item_id] += qty

    items = _lock_items(db, wanted.keys())
    shortages = []
    for menu_item_id, qty in wanted.items():
        item = items.get(menu_item_id)
        available = item.quantity_available if item else 0
        if available < qty:
            shortages.append({"menu_item_id": menu_item_id, "requested": qty, "available": available})
    if shortages:
        raise InsufficientStock(shortages)

    created = []
    for menu_item_id, qty in wanted.items():
        item = items[menu_item_id]
        item.quantity_available -= qty
        item.quantity_reserved += qty
        res = StockReservation(reservation_ref=reservation_ref, order_id=order_id, menu_item_id=menu_item_id, quantity=qty)
        db.add(res)
        created.append(res)
    db.flush()
    return created


def _reservations(db: Session, *, order_id: int | None = None, reservation_ref: str | None = None) -> list[StockReservation]:
    q = select(StockReservation)
    if reservation_ref:
        q = q.where(StockReservation.reservation_ref == reservation_ref)
    elif order_id is not None:
        q = q.where(StockReservation.order_id == order_id)
    else:
        return []
    return list(db.scalars(q.order_by(StockReservation.menu_item_id)).all())


def commit(db: Session, *, order_id: int | None = None, reservation_ref: str | None = None) -> int:
    """Payment succeeded: reserved stock is consumed."""
    changed = 0
    rows = [r for r in _reservations(db, order_id=order_id, reservation_ref=reservation_ref) if r.status == "RESERVED"]
    items = _lock_items(db, {r.menu_item_id for r in rows})
    for r in rows:
        item = items.get(r.menu_item_id)
        if item:
            item.quantity_reserved = max(0, item.quantity_reserved - r.quantity)
        r.status = "COMMITTED"
        changed += 1
    return changed


def release(db: Session, *, order_id: int | None = None, reservation_ref: str | None = None, restock_committed: bool = False) -> int:
    """Compensating action. RESERVED -> RELEASED; optionally COMMITTED -> RESTOCKED."""
    changed = 0
    rows = _reservations(db, order_id=order_id, reservation_ref=reservation_ref)
    items = _lock_items(db, {r.menu_item_id for r in rows})
    for r in rows:
        item = items.get(r.menu_item_id)
        if r.status == "RESERVED":
            if item:
                item.quantity_reserved = max(0, item.quantity_reserved - r.quantity)
                item.quantity_available += r.quantity
            r.status = "RELEASED"
            changed += 1
        elif r.status == "COMMITTED" and restock_committed:
            if item:
                item.quantity_available += r.quantity
            r.status = "RESTOCKED"
            changed += 1
    return changed
