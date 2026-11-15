from app.consumers import build_notifications, handle_event
from tests.conftest import auth, event

CUSTOMER = auth(1, "CUSTOMER")
OWNER = auth(10, "RESTAURANT_ADMIN")
PARTNER = auth(20, "DELIVERY_PARTNER")

ORDER = {"customer_id": 1, "customer_name": "Asha", "restaurant_owner_id": 10, "restaurant_name": "Spice Route", "total_amount": 576}


def test_order_confirmed_notifies_customer_and_restaurant(client):
    handle_event(event("OrderConfirmed", 7, ORDER))
    c = client.get("/api/notifications", headers=CUSTOMER).json()
    o = client.get("/api/notifications", headers=OWNER).json()
    assert c[0]["title"] == "Order confirmed" and "#7" in c[0]["message"]
    assert o[0]["title"] == "New incoming order" and "₹576.00" in o[0]["message"]


def test_delivery_assignment_notifies_partner(client):
    handle_event(event("DeliveryAssigned", 7, {"customer_id": 1, "partner_user_id": 20, "partner_name": "Ravi",
                                               "restaurant_name": "Spice Route", "delivery_address": "42 Lake Rd"}))
    assert client.get("/api/notifications", headers=PARTNER).json()[0]["title"] == "New delivery assigned"
    assert "Ravi" in client.get("/api/notifications", headers=CUSTOMER).json()[0]["message"]


def test_duplicate_event_creates_single_notification(client):
    ev = event("OrderDelivered", 7, ORDER)
    handle_event(ev)
    handle_event(ev)
    assert len(client.get("/api/notifications", headers=CUSTOMER).json()) == 1


def test_unknown_events_ignored_and_missing_fields_safe():
    assert build_notifications(event("SomethingElse", 1, {"customer_id": 1})) == []
    n = build_notifications(event("PaymentFailed", 3, {"customer_id": 1}))
    assert n[0].message.startswith("Payment for order #3 failed: -")


def test_owner_not_notified_for_cancel_before_confirmation():
    ns = build_notifications(event("OrderCancelled", 3, {**ORDER, "reason": "x", "previous_status": "PAYMENT_PENDING"}))
    assert [n.audience for n in ns] == ["CUSTOMER"]


def test_read_flow_and_unread_count(client):
    handle_event(event("OrderCreated", 1, ORDER))
    handle_event(event("PaymentSuccessful", 1, {"customer_id": 1, "amount": 10, "method": "UPI", "transaction_id": "T"}))
    assert client.get("/api/notifications/unread-count", headers=CUSTOMER).json()["unread"] == 2
    nid = client.get("/api/notifications", headers=CUSTOMER).json()[0]["id"]
    assert client.patch(f"/api/notifications/{nid}/read", headers=OWNER).status_code == 404
    client.patch(f"/api/notifications/{nid}/read", headers=CUSTOMER)
    assert client.get("/api/notifications/unread-count", headers=CUSTOMER).json()["unread"] == 1
    client.post("/api/notifications/read-all", headers=CUSTOMER)
    assert client.get("/api/notifications?unread_only=true", headers=CUSTOMER).json() == []


def test_preferences_disable_in_app(client):
    client.put("/api/notifications/preferences", json={"in_app_enabled": False}, headers=CUSTOMER)
    handle_event(event("OrderCreated", 1, ORDER))
    assert client.get("/api/notifications", headers=CUSTOMER).json() == []
    assert len(client.get("/api/notifications", headers=OWNER).json()) == 0


def test_requires_auth(client):
    assert client.get("/api/notifications").status_code == 401
