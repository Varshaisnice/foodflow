from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import distinct, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.messaging import publisher
from app.core.security import RESTAURANT_ADMIN, SYSTEM_ADMIN, CurrentUser, require_roles
from app.models import Category, MenuItem, Restaurant, RestaurantOperatingHours
from app.schemas import (
    ActiveStatus, AvailabilityUpdate, CategoryIn, CategoryOut, HoursIn, MenuItemCreate, MenuItemIn,
    MenuItemOut, OpenStatus, RestaurantDetail, RestaurantIn, RestaurantOut,
)

router = APIRouter(prefix="/api/restaurants", tags=["Restaurants & Menu"])

owner_or_admin = require_roles(RESTAURANT_ADMIN, SYSTEM_ADMIN)


def _get_restaurant(db: Session, restaurant_id: int) -> Restaurant:
    r = db.get(Restaurant, restaurant_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")
    return r


def _owned_restaurant(db: Session, restaurant_id: int, user: CurrentUser) -> Restaurant:
    r = _get_restaurant(db, restaurant_id)
    if not user.is_admin and r.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not manage this restaurant")
    return r


def _item_out(item: MenuItem) -> MenuItemOut:
    out = MenuItemOut.model_validate(item)
    out.category_name = item.category.name if item.category else None
    return out


def _item_event_data(item: MenuItem, restaurant: Restaurant, **extra) -> dict:
    return {
        "menu_item_id": item.id, "restaurant_id": restaurant.id, "owner_id": restaurant.owner_id,
        "name": item.name, "price": float(item.price), "is_available": item.is_available, **extra,
    }


# ---------------------------------------------------------------- listing (public)
@router.get("", response_model=list[RestaurantOut])
def list_restaurants(
    search: Optional[str] = Query(default=None, description="Matches name, cuisine or description"),
    cuisine: Optional[str] = None,
    city: Optional[str] = None,
    open_only: bool = False,
    db: Session = Depends(get_db),
):
    q = select(Restaurant).where(Restaurant.is_active.is_(True))
    if search:
        like = f"%{search.lower()}%"
        q = q.where(or_(func.lower(Restaurant.name).like(like), func.lower(Restaurant.cuisine).like(like),
                        func.lower(Restaurant.description).like(like)))
    if cuisine:
        q = q.where(func.lower(Restaurant.cuisine) == cuisine.lower())
    if city:
        q = q.where(func.lower(Restaurant.city) == city.lower())
    if open_only:
        q = q.where(Restaurant.is_open.is_(True))
    return db.scalars(q.order_by(Restaurant.is_open.desc(), Restaurant.rating_avg.desc(), Restaurant.id)).all()


@router.get("/cuisines", response_model=list[str])
def list_cuisines(db: Session = Depends(get_db)):
    return sorted(db.scalars(select(distinct(Restaurant.cuisine)).where(Restaurant.is_active.is_(True))).all())


@router.get("/mine", response_model=list[RestaurantDetail])
def my_restaurants(user: CurrentUser = Depends(require_roles(RESTAURANT_ADMIN)), db: Session = Depends(get_db)):
    return db.scalars(select(Restaurant).where(Restaurant.owner_id == user.id).order_by(Restaurant.id)).all()


@router.get("/admin/all", response_model=list[RestaurantOut])
def admin_all(_: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    return db.scalars(select(Restaurant).order_by(Restaurant.id)).all()


@router.get("/admin/stats")
def admin_stats(_: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(Restaurant)) or 0
    active = db.scalar(select(func.count()).select_from(Restaurant).where(Restaurant.is_active.is_(True))) or 0
    open_now = db.scalar(select(func.count()).select_from(Restaurant).where(Restaurant.is_open.is_(True), Restaurant.is_active.is_(True))) or 0
    items = db.scalar(select(func.count()).select_from(MenuItem)) or 0
    return {"total": total, "active": active, "open": open_now, "menu_items": items}


# ---------------------------------------------------------------- restaurant CRUD
@router.post("", response_model=RestaurantDetail, status_code=201)
def create_restaurant(body: RestaurantIn, user: CurrentUser = Depends(require_roles(RESTAURANT_ADMIN)), db: Session = Depends(get_db)):
    r = Restaurant(owner_id=user.id, **body.model_dump())
    db.add(r)
    db.commit()
    db.refresh(r)
    publisher.publish("RestaurantCreated", None, {"restaurant_id": r.id, "owner_id": r.owner_id, "name": r.name})
    return r


@router.get("/{restaurant_id}", response_model=RestaurantDetail)
def get_restaurant(restaurant_id: int, db: Session = Depends(get_db)):
    return _get_restaurant(db, restaurant_id)


@router.put("/{restaurant_id}", response_model=RestaurantDetail)
def update_restaurant(restaurant_id: int, body: RestaurantIn, user: CurrentUser = Depends(owner_or_admin), db: Session = Depends(get_db)):
    r = _owned_restaurant(db, restaurant_id, user)
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    db.commit()
    db.refresh(r)
    return r


@router.patch("/{restaurant_id}/operating-status", response_model=RestaurantOut)
def set_operating_status(restaurant_id: int, body: OpenStatus, user: CurrentUser = Depends(owner_or_admin), db: Session = Depends(get_db)):
    r = _owned_restaurant(db, restaurant_id, user)
    r.is_open = body.is_open
    db.commit()
    db.refresh(r)
    publisher.publish("RestaurantStatusChanged", None, {"restaurant_id": r.id, "is_open": r.is_open})
    return r


@router.patch("/{restaurant_id}/active", response_model=RestaurantOut)
def set_active(restaurant_id: int, body: ActiveStatus, _: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    r = _get_restaurant(db, restaurant_id)
    r.is_active = body.is_active
    db.commit()
    db.refresh(r)
    return r


@router.put("/{restaurant_id}/hours", response_model=RestaurantDetail)
def set_hours(restaurant_id: int, body: list[HoursIn], user: CurrentUser = Depends(owner_or_admin), db: Session = Depends(get_db)):
    r = _owned_restaurant(db, restaurant_id, user)
    days = [h.day_of_week for h in body]
    if len(days) != len(set(days)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Each day may appear only once")
    r.operating_hours.clear()
    db.flush()
    for h in body:
        r.operating_hours.append(RestaurantOperatingHours(**h.model_dump()))
    db.commit()
    db.refresh(r)
    return r


# ---------------------------------------------------------------- categories
@router.get("/{restaurant_id}/categories", response_model=list[CategoryOut])
def list_categories(restaurant_id: int, db: Session = Depends(get_db)):
    _get_restaurant(db, restaurant_id)
    return db.scalars(select(Category).where(Category.restaurant_id == restaurant_id).order_by(Category.sort_order, Category.name)).all()


@router.post("/{restaurant_id}/categories", response_model=CategoryOut, status_code=201)
def create_category(restaurant_id: int, body: CategoryIn, user: CurrentUser = Depends(owner_or_admin), db: Session = Depends(get_db)):
    _owned_restaurant(db, restaurant_id, user)
    c = Category(restaurant_id=restaurant_id, **body.model_dump())
    db.add(c)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Category already exists")
    db.refresh(c)
    return c


@router.delete("/{restaurant_id}/categories/{category_id}", status_code=204)
def delete_category(restaurant_id: int, category_id: int, user: CurrentUser = Depends(owner_or_admin), db: Session = Depends(get_db)):
    _owned_restaurant(db, restaurant_id, user)
    c = db.get(Category, category_id)
    if c is None or c.restaurant_id != restaurant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    for item in db.scalars(select(MenuItem).where(MenuItem.category_id == category_id)):
        item.category_id = None
    db.delete(c)
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- menu
@router.get("/{restaurant_id}/menu", response_model=list[MenuItemOut])
def get_menu(restaurant_id: int, include_unavailable: bool = False, db: Session = Depends(get_db)):
    _get_restaurant(db, restaurant_id)
    q = select(MenuItem).where(MenuItem.restaurant_id == restaurant_id)
    if not include_unavailable:
        q = q.where(MenuItem.is_available.is_(True))
    return [_item_out(i) for i in db.scalars(q.order_by(MenuItem.category_id, MenuItem.name)).unique().all()]


def _validate_category(db: Session, restaurant_id: int, category_id: Optional[int]) -> None:
    if category_id is not None:
        c = db.get(Category, category_id)
        if c is None or c.restaurant_id != restaurant_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Category does not belong to this restaurant")


def _get_item(db: Session, restaurant_id: int, item_id: int) -> MenuItem:
    item = db.get(MenuItem, item_id)
    if item is None or item.restaurant_id != restaurant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Menu item not found")
    return item


@router.post("/{restaurant_id}/menu", response_model=MenuItemOut, status_code=201)
def create_menu_item(restaurant_id: int, body: MenuItemCreate, user: CurrentUser = Depends(owner_or_admin), db: Session = Depends(get_db)):
    r = _owned_restaurant(db, restaurant_id, user)
    _validate_category(db, restaurant_id, body.category_id)
    data = body.model_dump(exclude={"initial_stock"})
    item = MenuItem(restaurant_id=restaurant_id, **data)
    db.add(item)
    db.commit()
    db.refresh(item)
    # Inventory Service consumes this to create the stock record.
    publisher.publish("MenuItemCreated", None, _item_event_data(item, r, initial_stock=body.initial_stock))
    return _item_out(item)


@router.put("/{restaurant_id}/menu/{item_id}", response_model=MenuItemOut)
def update_menu_item(restaurant_id: int, item_id: int, body: MenuItemIn, user: CurrentUser = Depends(owner_or_admin), db: Session = Depends(get_db)):
    r = _owned_restaurant(db, restaurant_id, user)
    item = _get_item(db, restaurant_id, item_id)
    _validate_category(db, restaurant_id, body.category_id)
    old_price = item.price
    for k, v in body.model_dump().items():
        setattr(item, k, v)
    db.commit()
    db.refresh(item)
    publisher.publish("MenuItemUpdated", None, _item_event_data(item, r, old_price=float(old_price)))
    return _item_out(item)


@router.patch("/{restaurant_id}/menu/{item_id}/availability", response_model=MenuItemOut)
def set_item_availability(restaurant_id: int, item_id: int, body: AvailabilityUpdate, user: CurrentUser = Depends(owner_or_admin), db: Session = Depends(get_db)):
    r = _owned_restaurant(db, restaurant_id, user)
    item = _get_item(db, restaurant_id, item_id)
    item.is_available = body.is_available
    db.commit()
    db.refresh(item)
    publisher.publish("MenuItemUpdated", None, _item_event_data(item, r))
    return _item_out(item)


@router.delete("/{restaurant_id}/menu/{item_id}", status_code=204)
def delete_menu_item(restaurant_id: int, item_id: int, user: CurrentUser = Depends(owner_or_admin), db: Session = Depends(get_db)):
    r = _owned_restaurant(db, restaurant_id, user)
    item = _get_item(db, restaurant_id, item_id)
    data = _item_event_data(item, r)
    db.delete(item)
    db.commit()
    publisher.publish("MenuItemDeleted", None, data)
    return Response(status_code=204)
