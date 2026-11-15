"""Order saga tests. Downstream services are replaced with in-memory fakes."""
import pytest

from app import clients
from app.clients import CircuitBreaker, ServiceUnavailable
from app.consumers import handle_event
from tests.conftest import auth, event, published_types

CUSTOMER = auth(1, "CUSTOMER", "Asha")
OTHER_CUSTOMER = auth(2, "CUSTOMER")
OWNER = auth(10, "RESTAURANT_ADMIN")
OTHER_OWNER = auth(11, "RESTAURANT_ADMIN")
PARTNER = auth(20, "DELIVERY_PARTNER")
ADMIN = auth(99, "SYSTEM_ADMIN")

RESTAURANT = {"id": 5, "owner_id": 10, "name": "Spice Route", "address": "1 Food St", "city": "Pune",
              "delivery_fee": "30.00", "is_open": True, "is_active": True}
MENU = [
    {"id": 1, "name": "Paneer Tikka", "price": "200.00", "is_available": True},
    {"id": 2, "name": "Naan", "price": "40.00", "is_available": True},
    {"id": 3, "name": "Seasonal Special", "price": "300.00", "is_available": False},
]


class FakeResponse:
    def __init__(self, status_code, data):
        self.status_code = status_code
        self._data = data
        self.text = str(data)

    def json(self):
        return self._data


class Downstream:
    def __init__(self):
        self.stock_ok = True
        self.inventory_down = False
        self.payment_down = False
        self.reservations = []
        self.payments = []

    def restaurant_get(self, path, **kw):
        if path.endswith("/menu"):
            return FakeResponse(200, MENU)
        return FakeResponse(200, RESTAURANT) if path.endswith("/5") else FakeResponse(404, {"detail": "nf"})

    def inventory_post(self, path, json=None, **kw):
        if self.inventory_down:
            raise ServiceUnavailable("down")
        self.reservations.append(json)
        if self.stock_ok:
            return FakeResponse(201, {"status": "RESERVED"})
        return FakeResponse(409, {"detail": "Insufficient stock", "shortages": [{"menu_item_id": 1, "requested": 2, "available": 0}]})

    def payment_post(self, path, json=None, **kw):
        if self.payment_down:
            raise ServiceUnavailable("down")
        self.payments.append(json)
        if json["method"] == "COD":
            return FakeResponse(201, {"status": "COD_PENDING", "transaction_id": "TXN-COD"})
        if json["simulate_failure"]:
            return FakeResponse(201, {"status": "FAILED", "transaction_id": "TXN-F", "failure_reason": "Declined"})
        return FakeResponse(201, {"status": "SUCCESS", "transaction_id": "TXN-OK"})


@pytest.fixture
def downstream(monkeypatch):
    d = Downstream()
    monkeypatch.setattr(clients.restaurant_client, "get", d.restaurant_get)
    monkeypatch.setattr(clients.inventory_client, "post", d.inventory_post)
    monkeypatch.setattr(clients.payment_client, "post", d.payment_post)
    return d


def place(client, items=None):
    items = items or [{"menu_item_id": 1, "quantity": 2}, {"menu_item_id": 2, "quantity": 3}]
    return client.post("/api/orders", json={"restaurant_id": 5, "items": items, "delivery_address": "42 Lake Road, Pune"}, headers=CUSTOMER)


def paid_order(client):
    oid = place(client).json()["id"]
    r = client.post(f"/api/orders/{oid}/pay", json={"payment_method": "UPI"}, headers=CUSTOMER)
    assert r.json()["status"] == "CONFIRMED"
    return oid


def set_status(client, oid, new_status, headers=OWNER):
    return client.patch(f"/api/orders/{oid}/status", json={"status": new_status}, headers=headers)


def test_place_order_calculates_totals_and_reserves(client, downstream):
    r = place(client)
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["status"] == "PAYMENT_PENDING"
    assert o["subtotal"] == "520.00" and o["delivery_fee"] == "30.00" and o["tax"] == "26.00" and o["total_amount"] == "576.00"
    assert [h["to_status"] for h in o["history"]] == ["CREATED", "PAYMENT_PENDING"]
    assert downstream.reservations[0]["items"] == [{"menu_item_id": 1, "quantity": 2}, {"menu_item_id": 2, "quantity": 3}]
    assert "OrderCreated" in published_types()


def test_unavailable_or_foreign_item_rejected(client, downstream):
    assert place(client, [{"menu_item_id": 3, "quantity": 1}]).status_code == 422
    assert place(client, [{"menu_item_id": 999, "quantity": 1}]).status_code == 422


def test_out_of_stock_cancels_order(client, downstream):
    downstream.stock_ok = False
    r = place(client)
    assert r.status_code == 409
    orders = client.get("/api/orders/my", headers=CUSTOMER).json()
    assert orders[0]["status"] == "CANCELLED" and orders[0]["cancel_reason"] == "Items out of stock"


def test_inventory_down_returns_503_and_compensates(client, downstream):
    downstream.inventory_down = True
    assert place(client).status_code == 503
    assert "OrderCancelled" in published_types()


def test_successful_payment_confirms(client, downstream):
    oid = place(client).json()["id"]
    r = client.post(f"/api/orders/{oid}/pay", json={"payment_method": "CARD", "card_last4": "4242"}, headers=CUSTOMER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "CONFIRMED" and body["payment_status"] == "PAID" and body["payment_transaction_id"] == "TXN-OK"
    assert "OrderConfirmed" in published_types()


def test_failed_payment_then_retry(client, downstream):
    oid = place(client).json()["id"]
    r = client.post(f"/api/orders/{oid}/pay", json={"payment_method": "UPI", "simulate_failure": True}, headers=CUSTOMER)
    assert r.json()["status"] == "PAYMENT_FAILED" and r.json()["payment_status"] == "FAILED"

    r = client.post(f"/api/orders/{oid}/pay", json={"payment_method": "UPI"}, headers=CUSTOMER)
    assert r.json()["status"] == "CONFIRMED"
    assert len(downstream.reservations) == 2  # stock was re-reserved for the retry
    assert downstream.reservations[0]["reservation_ref"] != downstream.reservations[1]["reservation_ref"]


def test_payment_service_down_keeps_order_pending(client, downstream):
    oid = place(client).json()["id"]
    downstream.payment_down = True
    r = client.post(f"/api/orders/{oid}/pay", json={"payment_method": "UPI"}, headers=CUSTOMER)
    assert r.status_code == 503
    assert client.get(f"/api/orders/{oid}", headers=CUSTOMER).json()["status"] == "PAYMENT_PENDING"
    # Late success event from payment-service settles the order
    ref = downstream.reservations[0]["reservation_ref"]
    handle_event(event("PaymentSuccessful", oid, {"method": "UPI", "transaction_id": "TXN-LATE", "reservation_ref": ref}))
    assert client.get(f"/api/orders/{oid}", headers=CUSTOMER).json()["status"] == "CONFIRMED"


def test_cod_order_confirmed_and_paid_on_delivery(client, downstream):
    oid = place(client).json()["id"]
    r = client.post(f"/api/orders/{oid}/pay", json={"payment_method": "COD"}, headers=CUSTOMER)
    assert r.json()["status"] == "CONFIRMED" and r.json()["payment_status"] == "COD_PENDING"
    for s in ("ACCEPTED", "PREPARING", "READY_FOR_PICKUP"):
        assert set_status(client, oid, s).status_code == 200
    handle_event(event("DeliveryAssigned", oid, {"partner_user_id": 20, "partner_name": "Ravi"}))
    for ev in ("OrderPickedUp", "OrderOutForDelivery", "OrderDelivered"):
        handle_event(event(ev, oid, {}))
    o = client.get(f"/api/orders/{oid}", headers=CUSTOMER).json()
    assert o["status"] == "DELIVERED" and o["payment_status"] == "PAID" and o["delivery_partner_name"] == "Ravi"
    assert client.get(f"/api/orders/{oid}", headers=PARTNER).status_code == 200


def test_full_restaurant_flow_and_events(client, downstream):
    oid = paid_order(client)
    assert client.get("/api/orders/restaurant/incoming", headers=OWNER).json()[0]["id"] == oid
    assert client.get("/api/orders/restaurant/incoming", headers=OTHER_OWNER).json() == []
    for s in ("ACCEPTED", "PREPARING", "READY_FOR_PICKUP"):
        assert set_status(client, oid, s).status_code == 200
    assert {"RestaurantAccepted", "FoodPreparationStarted", "FoodReady"} <= set(published_types())


def test_invalid_transition_rejected(client, downstream):
    oid = paid_order(client)
    assert set_status(client, oid, "READY_FOR_PICKUP").status_code == 409
    assert set_status(client, oid, "ACCEPTED", OTHER_OWNER).status_code == 404


def test_restaurant_rejects_paid_order(client, downstream):
    oid = paid_order(client)
    r = client.patch(f"/api/orders/{oid}/status", json={"status": "REJECTED", "note": "Kitchen closed"}, headers=OWNER)
    assert r.json()["status"] == "REJECTED" and r.json()["cancel_reason"] == "Kitchen closed"
    assert "RestaurantRejected" in published_types()
    handle_event(event("RefundInitiated", oid, {"amount": 576}))
    assert client.get(f"/api/orders/{oid}", headers=CUSTOMER).json()["payment_status"] == "REFUNDED"


def test_customer_cancel_rules(client, downstream):
    oid = paid_order(client)
    assert client.post(f"/api/orders/{oid}/cancel", json={}, headers=OTHER_CUSTOMER).status_code == 404
    set_status(client, oid, "ACCEPTED")
    assert client.post(f"/api/orders/{oid}/cancel", json={}, headers=CUSTOMER).status_code == 409
    assert client.post(f"/api/orders/{oid}/cancel", json={"reason": "ops"}, headers=ADMIN).json()["status"] == "CANCELLED"


def test_out_of_order_delivery_event_raises_for_retry(client, downstream):
    oid = paid_order(client)
    with pytest.raises(Exception):
        handle_event(event("OrderPickedUp", oid, {}))  # food not ready yet -> consumer will retry


def test_review_only_after_delivery(client, downstream):
    oid = paid_order(client)
    assert client.post(f"/api/orders/{oid}/review", json={"rating": 5}, headers=CUSTOMER).status_code == 409


def test_unauthorized_access(client, downstream):
    oid = place(client).json()["id"]
    assert client.get(f"/api/orders/{oid}").status_code == 401
    assert client.get(f"/api/orders/{oid}", headers=OTHER_CUSTOMER).status_code == 404
    assert client.post("/api/orders", json={}, headers=OWNER).status_code in (403, 422)
    assert client.get("/api/orders/admin/all", headers=CUSTOMER).status_code == 403


def test_circuit_breaker_opens_and_half_opens():
    cb = CircuitBreaker("x", failure_threshold=2, reset_seconds=0)
    cb.record_failure()
    assert cb.state == "CLOSED"
    cb.record_failure()
    assert cb.state == "OPEN"
    assert cb.allow() is True and cb.state == "HALF_OPEN"  # reset window elapsed
    cb.record_success()
    assert cb.state == "CLOSED"
