from app.consumers import handle_event
from app.core.messaging import publisher
from tests.conftest import auth, event, published_types

P1 = auth(20, "DELIVERY_PARTNER", "Ravi")
P2 = auth(21, "DELIVERY_PARTNER", "Meena")
CUSTOMER = auth(1, "CUSTOMER")

ORDER_DATA = {"customer_id": 1, "restaurant_id": 5, "restaurant_owner_id": 10, "restaurant_name": "Spice Route",
              "restaurant_address": "1 Food St", "delivery_address": "42 Lake Rd", "total_amount": 576, "payment_method": "UPI"}


def go_online(client, h):
    r = client.patch("/api/deliveries/partners/me/availability", json={"is_available": True}, headers=h)
    assert r.status_code == 200, r.text


def accept_order(order_id=100):
    handle_event(event("RestaurantAccepted", order_id, ORDER_DATA))


def test_partner_created_from_registration_event(client):
    handle_event(event("UserRegistered", None, {"user_id": 20, "full_name": "Ravi", "role": "DELIVERY_PARTNER"}))
    handle_event(event("UserRegistered", None, {"user_id": 1, "full_name": "Cust", "role": "CUSTOMER"}))
    me = client.get("/api/deliveries/partners/me", headers=P1).json()
    assert me["name"] == "Ravi" and me["is_available"] is False


def test_auto_assign_first_available_partner(client):
    go_online(client, P1)
    go_online(client, P2)
    accept_order()
    assigned = client.get("/api/deliveries/assigned", headers=P1).json()
    assert len(assigned) == 1 and assigned[0]["status"] == "ASSIGNED"
    ev = [e for e in publisher.published if e["event_type"] == "DeliveryAssigned"][0]
    assert ev["data"]["partner_user_id"] == 20 and ev["order_id"] == 100


def test_pending_until_partner_comes_online(client):
    accept_order()
    assert "DeliveryAssigned" not in published_types()
    go_online(client, P1)
    assert "DeliveryAssigned" in published_types()


def test_full_delivery_flow(client):
    go_online(client, P1)
    accept_order()
    did = client.get("/api/deliveries/assigned", headers=P1).json()[0]["id"]
    st = lambda s: client.patch(f"/api/deliveries/{did}/status", json={"status": s}, headers=P1)  # noqa: E731
    assert st("ACCEPTED").status_code == 200
    assert st("PICKED_UP").status_code == 409  # food not ready yet
    handle_event(event("FoodReady", 100, ORDER_DATA))
    assert st("PICKED_UP").status_code == 200
    assert st("OUT_FOR_DELIVERY").status_code == 200
    assert st("DELIVERED").json()["status"] == "DELIVERED"
    assert {"OrderPickedUp", "OrderOutForDelivery", "OrderDelivered"} <= set(published_types())
    me = client.get("/api/deliveries/partners/me", headers=P1).json()
    assert me["total_deliveries"] == 1 and me["current_delivery_id"] is None
    assert len(client.get("/api/deliveries/history", headers=P1).json()) == 1
    assert client.get("/api/deliveries/order/100", headers=CUSTOMER).json()["partner_name"] == "Ravi"


def test_busy_partner_skipped_and_next_assigned_after_delivery(client):
    go_online(client, P1)
    accept_order(100)
    accept_order(101)  # P1 busy, nobody else -> pending
    assert published_types().count("DeliveryAssigned") == 1
    did = client.get("/api/deliveries/assigned", headers=P1).json()[0]["id"]
    handle_event(event("FoodReady", 100, ORDER_DATA))
    for s in ("ACCEPTED", "PICKED_UP", "OUT_FOR_DELIVERY", "DELIVERED"):
        client.patch(f"/api/deliveries/{did}/status", json={"status": s}, headers=P1)
    assigned = client.get("/api/deliveries/assigned", headers=P1).json()
    assert [d["order_id"] for d in assigned] == [101]


def test_decline_reassigns(client):
    go_online(client, P1)
    go_online(client, P2)
    accept_order()
    did = client.get("/api/deliveries/assigned", headers=P1).json()[0]["id"]
    assert client.post(f"/api/deliveries/{did}/decline", headers=P1).status_code == 200
    assert client.get("/api/deliveries/assigned", headers=P1).json() == []
    assert client.get("/api/deliveries/assigned", headers=P2).json()[0]["id"] == did


def test_other_partner_cannot_update(client):
    go_online(client, P1)
    accept_order()
    did = client.get("/api/deliveries/assigned", headers=P1).json()[0]["id"]
    assert client.patch(f"/api/deliveries/{did}/status", json={"status": "ACCEPTED"}, headers=P2).status_code == 404
    assert client.get("/api/deliveries/assigned", headers=CUSTOMER).status_code == 403


def test_cancel_frees_partner(client):
    go_online(client, P1)
    accept_order()
    handle_event(event("OrderCancelled", 100, ORDER_DATA))
    assert client.get("/api/deliveries/assigned", headers=P1).json() == []
    assert client.get("/api/deliveries/partners/me", headers=P1).json()["current_delivery_id"] is None
