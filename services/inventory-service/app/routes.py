from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.messaging import publisher
from app.core.security import RESTAURANT_ADMIN, SYSTEM_ADMIN, CurrentUser, require_internal, require_roles
from app.models import InventoryItem, StockReservation
from app.schemas import (
    AvailabilityCheck, AvailabilityOut, InventoryItemOut, ReservationLineOut, ReservationRequest,
    ReservationResult, StockAdjust, StockUpdate,
)
from app.services import InsufficientStock, commit, release, reserve

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])
internal_router = APIRouter(prefix="/internal/inventory", tags=["Internal"], dependencies=[Depends(require_internal)])

manager = require_roles(RESTAURANT_ADMIN, SYSTEM_ADMIN)


def _availability(item: InventoryItem) -> AvailabilityOut:
    return AvailabilityOut(
        menu_item_id=item.menu_item_id,
        quantity_available=item.quantity_available,
        in_stock=item.quantity_available > 0,
        low_stock=0 < item.quantity_available <= item.low_stock_threshold,
    )


def _managed_item(db: Session, menu_item_id: int, user: CurrentUser) -> InventoryItem:
    item = db.scalar(select(InventoryItem).where(InventoryItem.menu_item_id == menu_item_id))
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Inventory record not found for this menu item")
    if not user.is_admin and item.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not manage this item")
    return item


# ---------------------------------------------------------------- public
@router.get("/restaurant/{restaurant_id}", response_model=list[AvailabilityOut])
def restaurant_availability(restaurant_id: int, db: Session = Depends(get_db)):
    items = db.scalars(select(InventoryItem).where(InventoryItem.restaurant_id == restaurant_id)).all()
    return [_availability(i) for i in items]


@router.post("/availability", response_model=list[AvailabilityOut])
def check_availability(body: AvailabilityCheck, db: Session = Depends(get_db)):
    ids = [line.menu_item_id for line in body.items]
    found = {i.menu_item_id: i for i in db.scalars(select(InventoryItem).where(InventoryItem.menu_item_id.in_(ids)))}
    out = []
    for line in body.items:
        item = found.get(line.menu_item_id)
        qty = item.quantity_available if item else 0
        out.append(AvailabilityOut(menu_item_id=line.menu_item_id, quantity_available=qty,
                                   in_stock=qty >= line.quantity, low_stock=bool(item) and 0 < qty <= item.low_stock_threshold))
    return out


# ---------------------------------------------------------------- restaurant admin
@router.get("/manage/restaurant/{restaurant_id}", response_model=list[InventoryItemOut])
def manage_list(restaurant_id: int, user: CurrentUser = Depends(manager), db: Session = Depends(get_db)):
    q = select(InventoryItem).where(InventoryItem.restaurant_id == restaurant_id)
    if not user.is_admin:
        q = q.where(InventoryItem.owner_id == user.id)
    return db.scalars(q.order_by(InventoryItem.item_name)).all()


@router.put("/items/{menu_item_id}", response_model=InventoryItemOut)
def set_stock(menu_item_id: int, body: StockUpdate, user: CurrentUser = Depends(manager), db: Session = Depends(get_db)):
    item = _managed_item(db, menu_item_id, user)
    item.quantity_available = body.quantity_available
    item.low_stock_threshold = body.low_stock_threshold
    db.commit()
    db.refresh(item)
    publisher.publish("StockUpdated", None, {"menu_item_id": menu_item_id, "restaurant_id": item.restaurant_id,
                                             "quantity_available": item.quantity_available})
    return item


@router.post("/items/{menu_item_id}/adjust", response_model=InventoryItemOut)
def adjust_stock(menu_item_id: int, body: StockAdjust, user: CurrentUser = Depends(manager), db: Session = Depends(get_db)):
    item = _managed_item(db, menu_item_id, user)
    if item.quantity_available + body.delta < 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Stock cannot go below zero")
    item.quantity_available += body.delta
    db.commit()
    db.refresh(item)
    return item


@router.get("/reservations/{order_id}", response_model=list[ReservationLineOut])
def order_reservations(order_id: int, _: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    return db.scalars(select(StockReservation).where(StockReservation.order_id == order_id).order_by(StockReservation.id)).all()


# ---------------------------------------------------------------- internal (Order Service)
@internal_router.post("/reservations", response_model=ReservationResult, status_code=201)
def create_reservation(body: ReservationRequest, db: Session = Depends(get_db)):
    try:
        rows = reserve(db, body.order_id, body.reservation_ref, [(l.menu_item_id, l.quantity) for l in body.items])
        db.commit()
    except InsufficientStock as exc:
        db.rollback()
        publisher.publish("InventoryReservationFailed", body.order_id, {"reservation_ref": body.reservation_ref, "shortages": exc.shortages})
        return JSONResponse(status_code=409, content={"detail": "Insufficient stock", "shortages": exc.shortages})
    publisher.publish("InventoryReserved", body.order_id, {
        "reservation_ref": body.reservation_ref,
        "items": [{"menu_item_id": r.menu_item_id, "quantity": r.quantity} for r in rows],
    })
    return ReservationResult(order_id=body.order_id, reservation_ref=body.reservation_ref, status=rows[0].status,
                             lines=[ReservationLineOut.model_validate(r) for r in rows])


@internal_router.post("/reservations/{reservation_ref}/commit")
def commit_reservation(reservation_ref: str, db: Session = Depends(get_db)):
    changed = commit(db, reservation_ref=reservation_ref)
    db.commit()
    return {"reservation_ref": reservation_ref, "committed": changed}


@internal_router.post("/reservations/{reservation_ref}/release")
def release_reservation(reservation_ref: str, db: Session = Depends(get_db)):
    changed = release(db, reservation_ref=reservation_ref)
    db.commit()
    if changed:
        publisher.publish("InventoryReleased", None, {"reservation_ref": reservation_ref})
    return {"reservation_ref": reservation_ref, "released": changed}
