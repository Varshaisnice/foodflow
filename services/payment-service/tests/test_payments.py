from app.consumers import handle_event
from app.core.messaging import publisher
from tests.conftest import INTERNAL, auth, event, published_types

CUSTOMER = auth(1, "CUSTOMER")


def pay(client, order_id=1, method="UPI", key=None, **extra):
    body = {"order_id": order_id, "customer_id": 1, "amount": 576, "method": method,
            "idempotency_key": key or f"order-{order_id}-attempt-1", "reservation_ref": "ref-1", **extra}
    return client.post("/internal/payments/process", json=body, headers=INTERNAL)


def test_successful_upi_payment_publishes_event(client):
    r = pay(client)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "SUCCESS" and body["transaction_id"].startswith("TXN-")
    assert body["transactions"][0]["type"] == "CHARGE"
    ev = publisher.published[-1]
    assert ev["event_type"] == "PaymentSuccessful" and ev["data"]["reservation_ref"] == "ref-1"


def test_simulated_failures(client):
    assert pay(client, 1, simulate_failure=True).json()["status"] == "FAILED"
    assert pay(client, 2, upi_id="fail@upi").json()["status"] == "FAILED"
    assert pay(client, 3, method="CARD", card_last4="0000").json()["status"] == "FAILED"
    assert published_types().count("PaymentFailed") == 3


def test_idempotency_and_no_double_charge(client):
    first = pay(client).json()
    again = pay(client).json()
    assert first["id"] == again["id"]
    other_key = pay(client, key="order-1-attempt-2").json()
    assert other_key["id"] == first["id"]  # order already paid -> existing payment returned
    assert published_types().count("PaymentSuccessful") == 1


def test_refund_on_rejection(client):
    pay(client)
    handle_event(event("RestaurantRejected", 1, {"note": "Out of gas"}))
    payments = client.get("/api/payments/order/1", headers=CUSTOMER).json()
    assert payments[0]["status"] == "REFUNDED"
    assert payments[0]["refunds"][0]["status"] == "COMPLETED"
    assert "RefundInitiated" in published_types()


def test_failed_payment_not_refunded(client):
    pay(client, simulate_failure=True)
    handle_event(event("OrderCancelled", 1, {}))
    assert "RefundInitiated" not in published_types()


def test_cod_collected_on_delivery_and_voided_on_cancel(client):
    assert pay(client, 1, method="COD").json()["status"] == "COD_PENDING"
    handle_event(event("OrderDelivered", 1, {}))
    assert client.get("/api/payments/order/1", headers=CUSTOMER).json()[0]["status"] == "COMPLETED"

    pay(client, 2, method="COD")
    handle_event(event("OrderCancelled", 2, {}))
    assert client.get("/api/payments/order/2", headers=CUSTOMER).json()[0]["status"] == "VOID"


def test_customer_only_sees_own_payments(client):
    pay(client)
    assert client.get("/api/payments/order/1", headers=auth(2, "CUSTOMER")).json() == []
    assert client.get("/api/payments/admin/all", headers=CUSTOMER).status_code == 403
    assert pay(client).status_code == 201
    assert client.post("/internal/payments/process", json={}).status_code == 403
