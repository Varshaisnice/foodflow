from app.consumers import handle_event
from tests.conftest import INTERNAL, auth, event, published_types

OWNER = auth(10, "RESTAURANT_ADMIN")


def seed(item_id=1, stock=10, restaurant_id=5):
    handle_event(event("MenuItemCreated", None, {"menu_item_id": item_id, "restaurant_id": restaurant_id, "owner_id": 10,
                                                 "name": f"Item {item_id}", "initial_stock": stock}))


def stock(client, restaurant_id=5):
    return {a["menu_item_id"]: a["quantity_available"] for a in client.get(f"/api/inventory/restaurant/{restaurant_id}").json()}


def reserve(client, order_id=1, ref="ref-1", items=None):
    items = items or [{"menu_item_id": 1, "quantity": 3}]
    return client.post("/internal/inventory/reservations", json={"order_id": order_id, "reservation_ref": ref, "items": items}, headers=INTERNAL)


def test_menu_event_creates_inventory(client):
    seed(stock=7)
    assert stock(client) == {1: 7}


def test_reserve_and_commit_on_payment_success(client):
    seed()
    r = reserve(client)
    assert r.status_code == 201, r.text
    assert stock(client) == {1: 7}
    assert "InventoryReserved" in published_types()

    handle_event(event("PaymentSuccessful", 1, {"reservation_ref": "ref-1"}))
    items = client.get("/api/inventory/manage/restaurant/5", headers=OWNER).json()
    assert items[0]["quantity_available"] == 7 and items[0]["quantity_reserved"] == 0


def test_release_on_payment_failure(client):
    seed()
    reserve(client)
    handle_event(event("PaymentFailed", 1, {"reservation_ref": "ref-1"}))
    assert stock(client) == {1: 10}
    assert "InventoryReleased" in published_types()


def test_insufficient_stock_is_all_or_nothing(client):
    seed(1, 10)
    seed(2, 1)
    r = reserve(client, items=[{"menu_item_id": 1, "quantity": 2}, {"menu_item_id": 2, "quantity": 5}])
    assert r.status_code == 409
    assert r.json()["shortages"][0]["menu_item_id"] == 2
    assert stock(client) == {1: 10, 2: 1}
    assert "InventoryReservationFailed" in published_types()


def test_reservation_is_idempotent_per_ref(client):
    seed()
    reserve(client)
    reserve(client)
    assert stock(client) == {1: 7}


def test_old_payment_failure_does_not_release_new_attempt(client):
    seed()
    reserve(client, ref="attempt-1")
    handle_event(event("PaymentFailed", 1, {"reservation_ref": "attempt-1"}))
    reserve(client, ref="attempt-2")
    handle_event(event("PaymentFailed", 1, {"reservation_ref": "attempt-1"}))  # stale/duplicate
    assert stock(client) == {1: 7}


def test_rejected_paid_order_restocks(client):
    seed()
    reserve(client)
    handle_event(event("PaymentSuccessful", 1, {"reservation_ref": "ref-1"}))
    handle_event(event("RestaurantRejected", 1, {}))
    assert stock(client) == {1: 10}


def test_duplicate_events_processed_once(client):
    seed()
    reserve(client)
    ev = event("OrderCancelled", 1, {})
    handle_event(ev)
    handle_event(ev)
    assert stock(client) == {1: 10}


def test_owner_can_set_stock_but_others_cannot(client):
    seed()
    assert client.put("/api/inventory/items/1", json={"quantity_available": 42}, headers=OWNER).json()["quantity_available"] == 42
    assert client.put("/api/inventory/items/1", json={"quantity_available": 1}, headers=auth(11, "RESTAURANT_ADMIN")).status_code == 403
    assert client.put("/api/inventory/items/1", json={"quantity_available": 1}, headers=auth(1, "CUSTOMER")).status_code == 403


def test_internal_endpoints_require_key(client):
    seed()
    r = client.post("/internal/inventory/reservations", json={"order_id": 1, "reservation_ref": "abcd", "items": [{"menu_item_id": 1, "quantity": 1}]})
    assert r.status_code == 403
