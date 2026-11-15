from app.consumers import handle_event
from app.core.messaging import publisher
from tests.conftest import auth, event, published_types

OWNER = auth(10, "RESTAURANT_ADMIN")
OTHER_OWNER = auth(11, "RESTAURANT_ADMIN")
CUSTOMER = auth(1, "CUSTOMER")
ADMIN = auth(99, "SYSTEM_ADMIN")

RESTAURANT = {"name": "Spice Route", "cuisine": "Indian", "address": "1 Food St", "city": "Pune", "delivery_fee": 25}


def create_restaurant(client):
    r = client.post("/api/restaurants", json=RESTAURANT, headers=OWNER)
    assert r.status_code == 201, r.text
    return r.json()


def test_create_and_list_restaurant(client):
    rid = create_restaurant(client)["id"]
    listing = client.get("/api/restaurants").json()
    assert [r["id"] for r in listing] == [rid]
    assert client.get("/api/restaurants?search=spice").json()[0]["name"] == "Spice Route"
    assert client.get("/api/restaurants?cuisine=chinese").json() == []
    assert client.get("/api/restaurants/cuisines").json() == ["Indian"]
    assert client.get("/api/restaurants/mine", headers=OWNER).json()[0]["id"] == rid


def test_customer_cannot_create_restaurant(client):
    assert client.post("/api/restaurants", json=RESTAURANT, headers=CUSTOMER).status_code == 403
    assert client.post("/api/restaurants", json=RESTAURANT).status_code == 401


def test_menu_management_publishes_events(client):
    rid = create_restaurant(client)["id"]
    cat = client.post(f"/api/restaurants/{rid}/categories", json={"name": "Mains"}, headers=OWNER).json()
    item = client.post(
        f"/api/restaurants/{rid}/menu",
        json={"name": "Paneer Tikka", "price": 220, "category_id": cat["id"], "initial_stock": 12},
        headers=OWNER,
    )
    assert item.status_code == 201, item.text
    item = item.json()
    assert item["category_name"] == "Mains"
    created = [e for e in publisher.published if e["event_type"] == "MenuItemCreated"][0]
    assert created["data"]["initial_stock"] == 12 and created["data"]["owner_id"] == 10

    upd = client.put(f"/api/restaurants/{rid}/menu/{item['id']}", json={"name": "Paneer Tikka", "price": 250}, headers=OWNER)
    assert upd.json()["price"] == "250.00"

    client.patch(f"/api/restaurants/{rid}/menu/{item['id']}/availability", json={"is_available": False}, headers=OWNER)
    assert client.get(f"/api/restaurants/{rid}/menu").json() == []
    assert len(client.get(f"/api/restaurants/{rid}/menu?include_unavailable=true").json()) == 1

    assert client.delete(f"/api/restaurants/{rid}/menu/{item['id']}", headers=OWNER).status_code == 204
    assert "MenuItemDeleted" in published_types()


def test_other_owner_cannot_modify_menu(client):
    rid = create_restaurant(client)["id"]
    r = client.post(f"/api/restaurants/{rid}/menu", json={"name": "X", "price": 10}, headers=OTHER_OWNER)
    assert r.status_code == 403


def test_operating_status_and_admin_deactivation(client):
    rid = create_restaurant(client)["id"]
    assert client.patch(f"/api/restaurants/{rid}/operating-status", json={"is_open": False}, headers=OWNER).json()["is_open"] is False
    assert client.patch(f"/api/restaurants/{rid}/active", json={"is_active": False}, headers=OWNER).status_code == 403
    assert client.patch(f"/api/restaurants/{rid}/active", json={"is_active": False}, headers=ADMIN).status_code == 200
    assert client.get("/api/restaurants").json() == []
    assert len(client.get("/api/restaurants/admin/all", headers=ADMIN).json()) == 1


def test_operating_hours(client):
    rid = create_restaurant(client)["id"]
    hours = [{"day_of_week": d, "open_time": "10:00", "close_time": "22:00"} for d in range(7)]
    r = client.put(f"/api/restaurants/{rid}/hours", json=hours, headers=OWNER)
    assert r.status_code == 200 and len(r.json()["operating_hours"]) == 7


def test_review_event_updates_rating_idempotently(client):
    rid = create_restaurant(client)["id"]
    ev = event("OrderReviewed", 1, {"restaurant_id": rid, "rating": 4})
    handle_event(ev)
    handle_event(ev)  # duplicate delivery must be ignored
    handle_event(event("OrderReviewed", 2, {"restaurant_id": rid, "rating": 5}))
    body = client.get(f"/api/restaurants/{rid}").json()
    assert body["rating_count"] == 2 and body["rating_avg"] == "4.50"
