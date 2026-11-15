"""End-to-end test of the whole platform through the API Gateway.

Prerequisites: `docker compose up --build` is running and the seeder finished.

    pip install requests
    GATEWAY_URL=http://localhost:8080 DEMO_PASSWORD=Demo@12345 python scripts/e2e_test.py

Covers: registration/login/JWT, RBAC, restaurant + menu management, stock
reservation, successful & failed payments (+retry), restaurant acceptance and
rejection (refund + restock compensation), automatic delivery assignment,
delivery status updates, notifications (RabbitMQ), and reviews.
"""
import os
import sys
import time
import uuid

import requests

GATEWAY = os.getenv("GATEWAY_URL", "http://localhost:8080").rstrip("/")
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "")
RUN = uuid.uuid4().hex[:6]
PASSED: list[str] = []


def check(name: str, condition: bool, detail="") -> None:
    if not condition:
        print(f"  ✗ {name} {detail}")
        sys.exit(1)
    PASSED.append(name)
    print(f"  ✓ {name}")


def api(method, path, token=None, expect=None, **kw):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    r = requests.request(method, f"{GATEWAY}{path}", headers=headers, timeout=30, **kw)
    if expect is not None and r.status_code != expect:
        print(f"  ✗ {method} {path} expected {expect} got {r.status_code}: {r.text[:300]}")
        sys.exit(1)
    return r


def wait_for(description, fn, timeout=20):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(0.5)
    print(f"  ✗ timed out waiting for {description} (last={last})")
    sys.exit(1)


def user(role, name):
    email = f"e2e.{role.lower()}.{RUN}@test.local"
    api("POST", "/api/auth/register", expect=201, json={"email": email, "password": "E2e-Pass-123", "full_name": name, "role": role})
    return api("POST", "/api/auth/login", expect=200, json={"email": email, "password": "E2e-Pass-123"}).json()["access_token"]


def order_status(token, oid):
    return api("GET", f"/api/orders/{oid}", token, expect=200).json()


def stock_of(restaurant_id, item_id):
    rows = api("GET", f"/api/inventory/restaurant/{restaurant_id}", expect=200).json()
    return next((r["quantity_available"] for r in rows if r["menu_item_id"] == item_id), None)


def main():
    print(f"FoodFlow E2E against {GATEWAY} (run {RUN})\n")

    print("1. Authentication & RBAC")
    customer = user("CUSTOMER", "E2E Customer")
    owner = user("RESTAURANT_ADMIN", "E2E Owner")
    check("JWT verifies", api("POST", "/api/auth/verify", customer).json()["role"] == "CUSTOMER")
    check("no token -> 401", api("GET", "/api/orders/my").status_code == 401)
    check("customer cannot create restaurant -> 403", api("POST", "/api/restaurants", customer, json={}).status_code in (403, 422))
    check("customer cannot open admin API -> 403", api("GET", "/api/users", customer).status_code == 403)
    check("internal endpoints hidden by gateway", api("POST", "/internal/payments/process").status_code == 404)

    print("2. Restaurant & menu")
    r = api("POST", "/api/restaurants", owner, expect=201, json={
        "name": f"E2E Kitchen {RUN}", "cuisine": "Testing", "address": "1 Test Lane", "city": "Kolkata", "delivery_fee": 20}).json()
    rid = r["id"]
    curry = api("POST", f"/api/restaurants/{rid}/menu", owner, expect=201, json={"name": "Test Curry", "price": 100, "initial_stock": 10}).json()
    rare = api("POST", f"/api/restaurants/{rid}/menu", owner, expect=201, json={"name": "Rare Dish", "price": 500, "initial_stock": 1}).json()
    check("menu visible publicly", len(api("GET", f"/api/restaurants/{rid}/menu").json()) == 2)
    wait_for("inventory created from MenuItemCreated event", lambda: stock_of(rid, curry["id"]) == 10)
    check("inventory synced via RabbitMQ", True)

    def place(items):
        return api("POST", "/api/orders", customer, json={"restaurant_id": rid, "items": items, "delivery_address": "9 E2E Street, Kolkata"})

    print("3. Order + successful payment")
    resp = place([{"menu_item_id": curry["id"], "quantity": 2}])
    check("order created", resp.status_code == 201, resp.text)
    o = resp.json()
    check("status PAYMENT_PENDING", o["status"] == "PAYMENT_PENDING")
    check("total = 2*100 + 20 fee + 5% tax", o["total_amount"] == "230.00", o["total_amount"])
    check("stock reserved (10 -> 8)", stock_of(rid, curry["id"]) == 8)
    paid = api("POST", f"/api/orders/{o['id']}/pay", customer, expect=200, json={"payment_method": "UPI", "upi_id": "asha@upi"}).json()
    check("payment success -> CONFIRMED", paid["status"] == "CONFIRMED" and paid["payment_status"] == "PAID")
    payments = api("GET", f"/api/payments/order/{o['id']}", customer, expect=200).json()
    check("transaction stored in payment_db", payments[0]["transaction_id"].startswith("TXN-"))
    check("restaurant sees incoming order", any(x["id"] == o["id"] for x in api("GET", "/api/orders/restaurant/incoming", owner).json()))

    print("4. Restaurant processing & delivery")
    riders = []
    if DEMO_PASSWORD:
        for email in ("rider.ravi@foodflow.local", "rider.meena@foodflow.local"):
            rr = api("POST", "/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
            if rr.status_code == 200:
                riders.append(rr.json()["access_token"])
    riders.append(user("DELIVERY_PARTNER", "E2E Rider"))
    for t in riders:
        api("PATCH", "/api/deliveries/partners/me/availability", t, expect=200, json={"is_available": True})

    for s in ("ACCEPTED", "PREPARING", "READY_FOR_PICKUP"):
        api("PATCH", f"/api/orders/{o['id']}/status", owner, expect=200, json={"status": s})
    check("restaurant moved order to READY_FOR_PICKUP", order_status(customer, o["id"])["status"] == "READY_FOR_PICKUP")

    def find_assignment():
        for t in riders:
            for d in api("GET", "/api/deliveries/assigned", t).json():
                if d["order_id"] == o["id"]:
                    return t, d
        return None
    rider, delivery = wait_for("delivery assignment (all riders busy?)", find_assignment)
    check(f"delivery auto-assigned to {delivery['partner_name']}", delivery["status"] == "ASSIGNED")
    wait_for("order records partner", lambda: order_status(customer, o["id"])["delivery_partner_id"] is not None)
    for s in ("ACCEPTED", "PICKED_UP", "OUT_FOR_DELIVERY", "DELIVERED"):
        api("PATCH", f"/api/deliveries/{delivery['id']}/status", rider, expect=200, json={"status": s})
    final = wait_for("order DELIVERED via events", lambda: (lambda x: x if x["status"] == "DELIVERED" else None)(order_status(customer, o["id"])))
    check("order DELIVERED", final["status"] == "DELIVERED")
    check("full status history recorded", [h["to_status"] for h in final["history"]][-4:] == ["READY_FOR_PICKUP", "PICKED_UP", "OUT_FOR_DELIVERY", "DELIVERED"])
    api("POST", f"/api/orders/{o['id']}/review", customer, expect=200, json={"rating": 5, "review": "Great!"})
    wait_for("restaurant rating updated", lambda: api("GET", f"/api/restaurants/{rid}").json()["rating_count"] == 1)
    check("review updates restaurant rating (event)", True)

    print("5. Failed payment + retry (saga compensation)")
    o2 = place([{"menu_item_id": curry["id"], "quantity": 3}]).json()
    check("stock reserved (8 -> 5)", stock_of(rid, curry["id"]) == 5)
    failed = api("POST", f"/api/orders/{o2['id']}/pay", customer, expect=200, json={"payment_method": "CARD", "card_last4": "0000"}).json()
    check("declined card -> PAYMENT_FAILED", failed["status"] == "PAYMENT_FAILED")
    wait_for("inventory released after PaymentFailed", lambda: stock_of(rid, curry["id"]) == 8)
    check("reservation released (5 -> 8)", True)
    retried = api("POST", f"/api/orders/{o2['id']}/pay", customer, expect=200, json={"payment_method": "UPI"}).json()
    check("retry succeeds -> CONFIRMED", retried["status"] == "CONFIRMED")
    check("stock re-reserved and committed (8 -> 5)", stock_of(rid, curry["id"]) == 5)

    print("6. Restaurant rejects a paid order")
    api("PATCH", f"/api/orders/{o2['id']}/status", owner, expect=200, json={"status": "REJECTED", "note": "Out of ingredients"})
    wait_for("refund", lambda: order_status(customer, o2["id"])["payment_status"] == "REFUNDED")
    check("payment refunded (RefundInitiated)", True)
    wait_for("restock", lambda: stock_of(rid, curry["id"]) == 8)
    check("stock restocked (5 -> 8)", True)

    print("7. Stock shortage & cancellation")
    short = place([{"menu_item_id": rare["id"], "quantity": 2}])
    check("insufficient stock -> 409", short.status_code == 409)
    o3 = place([{"menu_item_id": rare["id"], "quantity": 1}]).json()
    check("last unit reserved", stock_of(rid, rare["id"]) == 0)
    api("POST", f"/api/orders/{o3['id']}/cancel", customer, expect=200, json={"reason": "Changed my mind"})
    wait_for("release after cancel", lambda: stock_of(rid, rare["id"]) == 1)
    check("cancel releases reservation", True)

    print("8. Notifications (RabbitMQ consumers)")
    notes = wait_for("customer notifications", lambda: (lambda n: n if len(n) >= 8 else None)(api("GET", "/api/notifications", customer).json()))
    types = {n["event_type"] for n in notes}
    check("customer notified of payment, delivery and refund",
          {"PaymentSuccessful", "PaymentFailed", "OrderDelivered", "RefundInitiated"} <= types, types)
    check("restaurant notified of incoming order",
          any(n["event_type"] == "OrderConfirmed" for n in api("GET", "/api/notifications", owner).json()))

    print(f"\nAll {len(PASSED)} checks passed ✅")


if __name__ == "__main__":
    main()
