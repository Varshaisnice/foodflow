"""Order lifecycle state machine and saga steps.

Happy path
  CREATED -> PAYMENT_PENDING -> CONFIRMED -> ACCEPTED -> PREPARING
          -> READY_FOR_PICKUP -> PICKED_UP -> OUT_FOR_DELIVERY -> DELIVERED

Compensations (no distributed transaction — each step has an undo):
  stock shortage        -> CANCELLED       (nothing reserved)
  payment declined      -> PAYMENT_FAILED  (Inventory releases reservation on PaymentFailed)
  customer cancels      -> CANCELLED       (Inventory releases/restocks, Payment refunds)
  restaurant rejects    -> REJECTED        (Inventory restocks, Payment refunds)
"""
import logging
import uuid
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.clients import ServiceUnavailable, inventory_client, payment_client, restaurant_client
from app.core.config import settings
from app.core.messaging import publisher
from app.core.security import CurrentUser
from app.models import Order, OrderItem, OrderStatusHistory
from app.schemas import OrderCreate, PaymentRequest

log = logging.getLogger("order.saga")

TRANSITIONS: dict[str, set[str]] = {
    "CREATED": {"PAYMENT_PENDING", "CANCELLED"},
    "PAYMENT_PENDING": {"CONFIRMED", "PAYMENT_FAILED", "CANCELLED"},
    "PAYMENT_FAILED": {"PAYMENT_PENDING", "CANCELLED"},
    "CONFIRMED": {"ACCEPTED", "REJECTED", "CANCELLED"},
    "ACCEPTED": {"PREPARING", "CANCELLED"},
    "PREPARING": {"READY_FOR_PICKUP", "CANCELLED"},
    "READY_FOR_PICKUP": {"PICKED_UP"},
    "PICKED_UP": {"OUT_FOR_DELIVERY"},
    "OUT_FOR_DELIVERY": {"DELIVERED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
    "REJECTED": set(),
}
TERMINAL = {"DELIVERED", "CANCELLED", "REJECTED"}
FLOW = ["CREATED", "PAYMENT_PENDING", "CONFIRMED", "ACCEPTED", "PREPARING",
        "READY_FOR_PICKUP", "PICKED_UP", "OUT_FOR_DELIVERY", "DELIVERED"]
CUSTOMER_CANCELLABLE = {"CREATED", "PAYMENT_PENDING", "PAYMENT_FAILED", "CONFIRMED"}
ADMIN_CANCELLABLE = CUSTOMER_CANCELLABLE | {"ACCEPTED", "PREPARING"}

RESTAURANT_EVENTS = {
    "ACCEPTED": "RestaurantAccepted",
    "REJECTED": "RestaurantRejected",
    "PREPARING": "FoodPreparationStarted",
    "READY_FOR_PICKUP": "FoodReady",
}

TWO_PLACES = Decimal("0.01")


class InvalidTransition(Exception):
    pass


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def change_status(order: Order, new_status: str, *, actor: CurrentUser | None = None, note: str | None = None) -> None:
    if new_status not in TRANSITIONS.get(order.status, set()):
        raise InvalidTransition(f"Cannot move order from {order.status} to {new_status}")
    order.history.append(OrderStatusHistory(
        from_status=order.status, to_status=new_status,
        changed_by=actor.id if actor else None, actor_role=actor.role if actor else "SYSTEM", note=note,
    ))
    order.status = new_status


def transition_or_409(order: Order, new_status: str, **kw) -> None:
    try:
        change_status(order, new_status, **kw)
    except InvalidTransition as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))


def order_event_data(order: Order, **extra) -> dict:
    return {
        "customer_id": order.customer_id,
        "customer_name": order.customer_name,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "restaurant_address": order.restaurant_address,
        "restaurant_owner_id": order.restaurant_owner_id,
        "delivery_partner_id": order.delivery_partner_id,
        "status": order.status,
        "total_amount": float(order.total_amount),
        "payment_method": order.payment_method,
        "payment_status": order.payment_status,
        "delivery_address": order.delivery_address,
        "items": [{"menu_item_id": i.menu_item_id, "name": i.name, "quantity": i.quantity} for i in order.items],
        **extra,
    }


def _new_reservation_ref(order: Order) -> str:
    return f"ord{order.id}-a{order.payment_attempts + 1}-{uuid.uuid4().hex[:8]}"


def _reserve_stock(order: Order) -> None:
    """Saga step: ask Inventory to hold stock. Raises HTTPException on failure."""
    order.reservation_ref = _new_reservation_ref(order)
    resp = inventory_client.post("/internal/inventory/reservations", json={
        "order_id": order.id,
        "reservation_ref": order.reservation_ref,
        "items": [{"menu_item_id": i.menu_item_id, "quantity": i.quantity} for i in order.items],
    })
    if resp.status_code == 409:
        raise HTTPException(status.HTTP_409_CONFLICT, {"message": "Some items are out of stock", **resp.json()})
    if resp.status_code != 201:
        raise ServiceUnavailable(f"inventory-service returned {resp.status_code}")


# ---------------------------------------------------------------- step 1: create order + reserve stock
def create_order(db: Session, user: CurrentUser, body: OrderCreate) -> Order:
    try:
        r = restaurant_client.get(f"/api/restaurants/{body.restaurant_id}")
        if r.status_code == 404:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Restaurant not found")
        restaurant = r.json()
        menu = {m["id"]: m for m in restaurant_client.get(
            f"/api/restaurants/{body.restaurant_id}/menu", params={"include_unavailable": "true"}).json()}
    except ServiceUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Restaurant service is unavailable, please try again shortly")

    if not restaurant.get("is_active") or not restaurant.get("is_open"):
        raise HTTPException(status.HTTP_409_CONFLICT, "This restaurant is not accepting orders right now")

    quantities: dict[int, int] = {}
    for line in body.items:
        quantities[line.menu_item_id] = quantities.get(line.menu_item_id, 0) + line.quantity

    order_items, subtotal = [], Decimal("0")
    for menu_item_id, qty in quantities.items():
        m = menu.get(menu_item_id)
        if m is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Menu item {menu_item_id} does not belong to this restaurant")
        if not m["is_available"]:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"'{m['name']}' is currently unavailable")
        price = money(m["price"])
        line_total = money(price * qty)
        subtotal += line_total
        order_items.append(OrderItem(menu_item_id=menu_item_id, name=m["name"], unit_price=price, quantity=qty, line_total=line_total))

    delivery_fee = money(restaurant.get("delivery_fee", 0))
    tax = money(subtotal * Decimal(str(settings.TAX_RATE)))
    order = Order(
        customer_id=user.id, customer_name=user.name,
        restaurant_id=restaurant["id"], restaurant_name=restaurant["name"],
        restaurant_address=f"{restaurant.get('address', '')}, {restaurant.get('city', '')}".strip(", "),
        restaurant_owner_id=restaurant["owner_id"],
        status="CREATED", subtotal=money(subtotal), delivery_fee=delivery_fee, tax=tax,
        total_amount=money(subtotal + delivery_fee + tax),
        delivery_address=body.delivery_address.strip(), special_instructions=body.special_instructions,
        items=order_items,
    )
    order.history.append(OrderStatusHistory(from_status=None, to_status="CREATED", changed_by=user.id, actor_role=user.role))
    db.add(order)
    db.commit()

    try:
        _reserve_stock(order)
    except HTTPException as exc:
        change_status(order, "CANCELLED", note="Items out of stock")
        order.cancel_reason = "Items out of stock"
        db.commit()
        publisher.publish("OrderCancelled", order.id, order_event_data(order, reason=order.cancel_reason, previous_status="CREATED"))
        raise exc
    except ServiceUnavailable:
        change_status(order, "CANCELLED", note="Inventory service unavailable")
        order.cancel_reason = "Inventory service unavailable"
        db.commit()
        # Inventory may have reserved before the timeout; the event lets it compensate.
        publisher.publish("OrderCancelled", order.id, order_event_data(order, reason=order.cancel_reason, previous_status="CREATED"))
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Inventory service is unavailable, please try again shortly")

    change_status(order, "PAYMENT_PENDING", note="Stock reserved")
    db.commit()
    publisher.publish("OrderCreated", order.id, order_event_data(order, reservation_ref=order.reservation_ref))
    return order


# ---------------------------------------------------------------- step 2: payment
def apply_payment_result(order: Order, *, success: bool, method: str | None, transaction_id: str | None,
                         reservation_ref: str | None, reason: str | None = None) -> list[tuple]:
    """Idempotent: used by both the synchronous pay call and the Payment* event consumer."""
    if order.status != "PAYMENT_PENDING":
        return []
    if reservation_ref and order.reservation_ref and reservation_ref != order.reservation_ref:
        return []  # stale result from an earlier attempt
    order.payment_transaction_id = transaction_id or order.payment_transaction_id
    if method:
        order.payment_method = method
    if success:
        order.payment_status = "COD_PENDING" if order.payment_method == "COD" else "PAID"
        change_status(order, "CONFIRMED", note=f"Payment {order.payment_status.lower().replace('_', ' ')}")
        return [("OrderConfirmed", order.id, order_event_data(order))]
    order.payment_status = "FAILED"
    change_status(order, "PAYMENT_FAILED", note=reason or "Payment declined")
    return []


def pay_order(db: Session, user: CurrentUser, order: Order, body: PaymentRequest) -> Order:
    if order.customer_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    if order.status not in {"PAYMENT_PENDING", "PAYMENT_FAILED"}:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Order cannot be paid in status {order.status}")

    if order.status == "PAYMENT_FAILED":
        # Retry: stock was released after the failure, so reserve again first.
        try:
            _reserve_stock(order)
        except ServiceUnavailable:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Inventory service is unavailable, please retry")
        change_status(order, "PAYMENT_PENDING", actor=user, note="Payment retry")
        db.commit()

    order.payment_attempts += 1
    order.payment_method = body.payment_method
    db.commit()
    publisher.publish("PaymentRequested", order.id, order_event_data(order, reservation_ref=order.reservation_ref))

    try:
        resp = payment_client.post("/internal/payments/process", json={
            "order_id": order.id,
            "customer_id": order.customer_id,
            "amount": float(order.total_amount),
            "method": body.payment_method,
            "reservation_ref": order.reservation_ref,
            "idempotency_key": f"order-{order.id}-attempt-{order.payment_attempts}",
            "simulate_failure": body.simulate_failure,
            "upi_id": body.upi_id,
            "card_last4": body.card_last4,
        })
    except ServiceUnavailable:
        # Order stays PAYMENT_PENDING with stock still held; a late PaymentSuccessful/Failed event will settle it.
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Payment service is unavailable. Your order is saved as PAYMENT_PENDING — please retry.")
    if resp.status_code not in (200, 201):
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Payment service error: {resp.text[:200]}")

    result = resp.json()
    events = apply_payment_result(
        order, success=result["status"] in ("SUCCESS", "COD_PENDING"), method=body.payment_method,
        transaction_id=result.get("transaction_id"), reservation_ref=order.reservation_ref,
        reason=result.get("failure_reason"),
    )
    db.commit()
    publisher.publish_many(events)
    return order


# ---------------------------------------------------------------- step 3: restaurant processing
def restaurant_update(db: Session, user: CurrentUser, order: Order, new_status: str, note: str | None) -> Order:
    if not user.is_admin and order.restaurant_owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    transition_or_409(order, new_status, actor=user, note=note)
    if new_status == "REJECTED":
        order.cancel_reason = note or "Rejected by restaurant"
    db.commit()
    publisher.publish(RESTAURANT_EVENTS[new_status], order.id, order_event_data(order, note=note))
    return order


def cancel_order(db: Session, user: CurrentUser, order: Order, reason: str | None) -> Order:
    allowed = ADMIN_CANCELLABLE if user.is_admin else CUSTOMER_CANCELLABLE
    if not user.is_admin and order.customer_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    if order.status not in allowed:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Order can no longer be cancelled (status {order.status})")
    previous_status = order.status
    change_status(order, "CANCELLED", actor=user, note=reason or "Cancelled")
    order.cancel_reason = reason or f"Cancelled by {user.role.lower().replace('_', ' ')}"
    db.commit()
    publisher.publish("OrderCancelled", order.id, order_event_data(order, reason=order.cancel_reason, previous_status=previous_status))
    return order


# ---------------------------------------------------------------- delivery progress (from Delivery events)
def advance_from_delivery(order: Order, new_status: str) -> bool:
    """Apply a delivery-driven status. Returns False if already applied/past it.

    Raises InvalidTransition if the order is not ready yet, so the consumer retries later.
    """
    if order.status == new_status or order.status in TERMINAL and order.status != "DELIVERED":
        return False
    if order.status in FLOW and FLOW.index(order.status) >= FLOW.index(new_status):
        return False
    change_status(order, new_status, note="Updated by delivery partner")
    return True
