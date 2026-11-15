"""Loads demo data through the API Gateway (exactly like a real client would).

Idempotent: safe to run on every `docker compose up`. All demo accounts use
DEMO_PASSWORD from .env.

Run manually:  GATEWAY_URL=http://localhost:8080 DEMO_PASSWORD=... python scripts/seed.py
"""
import os
import sys
import time

import requests

GATEWAY = os.getenv("GATEWAY_URL", "http://localhost:8080").rstrip("/")
PASSWORD = os.environ.get("DEMO_PASSWORD")
if not PASSWORD:
    sys.exit("DEMO_PASSWORD must be set")

RESTAURANTS = [
    {
        "owner": ("owner.spiceroute@foodflow.local", "Rohan Mehta"),
        "restaurant": {"name": "Spice Route", "cuisine": "North Indian", "address": "12 Park Street", "city": "Kolkata",
                       "description": "Tandoor classics and rich curries.", "delivery_fee": 30, "avg_prep_minutes": 25,
                       "image_url": "https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=800"},
        "menu": {
            "Starters": [("Paneer Tikka", 220, True, "Char-grilled cottage cheese with peppers", 40),
                         ("Chicken Seekh Kebab", 260, False, "Minced chicken skewers", 30)],
            "Mains": [("Butter Chicken", 320, False, "Creamy tomato gravy", 35),
                      ("Dal Makhani", 210, True, "Slow-cooked black lentils", 50),
                      ("Kadai Paneer", 250, True, "Paneer tossed with capsicum and spices", 25)],
            "Breads": [("Butter Naan", 45, True, "Tandoor-baked", 120), ("Garlic Naan", 55, True, "With roasted garlic", 100)],
        },
    },
    {
        "owner": ("owner.dragonwok@foodflow.local", "Lin Chen"),
        "restaurant": {"name": "Dragon Wok", "cuisine": "Chinese", "address": "45 Tangra Road", "city": "Kolkata",
                       "description": "Indo-Chinese favourites from Tangra.", "delivery_fee": 25, "avg_prep_minutes": 20,
                       "image_url": "https://images.unsplash.com/photo-1563245372-f21724e3856d?w=800"},
        "menu": {
            "Noodles & Rice": [("Hakka Noodles", 180, True, "Wok-tossed noodles", 60), ("Chicken Fried Rice", 200, False, "Classic", 50)],
            "Starters": [("Chilli Chicken", 240, False, "Dry, spicy", 40), ("Veg Manchurian", 190, True, "In garlic sauce", 3)],
        },
    },
    {
        "owner": ("owner.bellanapoli@foodflow.local", "Marco Rossi"),
        "restaurant": {"name": "Bella Napoli", "cuisine": "Italian", "address": "8 Camac Street", "city": "Kolkata",
                       "description": "Wood-fired pizzas and fresh pasta.", "delivery_fee": 40, "avg_prep_minutes": 30,
                       "image_url": "https://images.unsplash.com/photo-1513104890138-7c749659a591?w=800"},
        "menu": {
            "Pizza": [("Margherita", 350, True, "Tomato, mozzarella, basil", 30), ("Pepperoni", 450, False, "Spicy salami", 20)],
            "Pasta": [("Penne Arrabbiata", 320, True, "Spicy tomato sauce", 25), ("Fettuccine Alfredo", 360, True, "Cream and parmesan", 25)],
            "Desserts": [("Tiramisu", 220, True, "Classic", 15)],
        },
    },
    {
        "owner": ("owner.dosaplaza@foodflow.local", "Lakshmi Iyer"),
        "restaurant": {"name": "Dosa Plaza", "cuisine": "South Indian", "address": "22 Gariahat Road", "city": "Kolkata",
                       "description": "Crispy dosas, idlis and filter coffee.", "delivery_fee": 20, "avg_prep_minutes": 15,
                       "image_url": "https://images.unsplash.com/photo-1630383249896-424e482df921?w=800"},
        "menu": {
            "Dosa": [("Masala Dosa", 120, True, "Potato masala filling", 80), ("Mysore Masala Dosa", 140, True, "With red chutney", 60)],
            "Tiffin": [("Idli Sambar", 90, True, "Two idlis", 80), ("Medu Vada", 80, True, "Crispy lentil fritters", 70)],
            "Beverages": [("Filter Coffee", 50, True, "Strong and frothy", 100)],
        },
    },
]

PARTNERS = [
    ("rider.ravi@foodflow.local", "Ravi Kumar", "BIKE", "WB-02-AB-1234"),
    ("rider.meena@foodflow.local", "Meena Das", "SCOOTER", "WB-06-CD-5678"),
]
CUSTOMERS = [("customer@foodflow.local", "Asha Sharma"), ("customer2@foodflow.local", "Vikram Singh")]


def wait_for_gateway() -> None:
    for attempt in range(60):
        try:
            if requests.get(f"{GATEWAY}/api/restaurants", timeout=3).status_code == 200:
                return
        except requests.RequestException:
            pass
        print(f"waiting for gateway ({attempt})…", flush=True)
        time.sleep(3)
    sys.exit("Gateway did not become ready")


def call(method: str, path: str, token: str | None = None, ok=(200, 201, 204), **kw):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    for attempt in range(5):
        r = requests.request(method, f"{GATEWAY}{path}", headers=headers, timeout=15, **kw)
        if r.status_code in (502, 503, 504):
            time.sleep(2)
            continue
        if r.status_code not in ok:
            raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else None
    raise RuntimeError(f"{method} {path} kept failing")


def account(email: str, name: str, role: str) -> str:
    call("POST", "/api/auth/register", ok=(201, 409),
         json={"email": email, "password": PASSWORD, "full_name": name, "role": role})
    return call("POST", "/api/auth/login", json={"email": email, "password": PASSWORD})["access_token"]


def seed_restaurant(spec: dict) -> None:
    email, name = spec["owner"]
    token = account(email, name, "RESTAURANT_ADMIN")
    mine = call("GET", "/api/restaurants/mine", token)
    if mine:
        print(f"  ✓ {spec['restaurant']['name']} already exists")
        return
    r = call("POST", "/api/restaurants", token, json=spec["restaurant"])
    rid = r["id"]
    call("PUT", f"/api/restaurants/{rid}/hours", token,
         json=[{"day_of_week": d, "open_time": "10:00", "close_time": "23:00"} for d in range(7)])
    for order, (category, items) in enumerate(spec["menu"].items()):
        cat = call("POST", f"/api/restaurants/{rid}/categories", token, json={"name": category, "sort_order": order})
        for item_name, price, veg, desc, stock in items:
            call("POST", f"/api/restaurants/{rid}/menu", token, json={
                "name": item_name, "price": price, "is_veg": veg, "description": desc,
                "category_id": cat["id"], "initial_stock": stock,
            })
    print(f"  + created {spec['restaurant']['name']} (id {rid})")


def main() -> None:
    wait_for_gateway()
    print("Seeding FoodFlow demo data via", GATEWAY)
    for spec in RESTAURANTS:
        seed_restaurant(spec)

    for email, name, vehicle, number in PARTNERS:
        token = account(email, name, "DELIVERY_PARTNER")
        call("PUT", "/api/deliveries/partners/me", token, json={"name": name, "vehicle_type": vehicle, "vehicle_number": number, "phone": "+91 98300 00000"})
        call("PATCH", "/api/deliveries/partners/me/availability", token, json={"is_available": True})
        print(f"  ✓ delivery partner {name} is online")

    for email, name in CUSTOMERS:
        token = account(email, name, "CUSTOMER")
        if not call("GET", "/api/users/me/addresses", token):
            call("POST", "/api/users/me/addresses", token, json={
                "label": "Home", "line1": "Flat 4B, Lake View Apartments", "line2": "Southern Avenue",
                "city": "Kolkata", "state": "West Bengal", "postal_code": "700029", "is_default": True,
            })
        print(f"  ✓ customer {name}")

    print("\nDemo accounts (password = DEMO_PASSWORD from .env):")
    print("  customer@foodflow.local · owner.spiceroute@foodflow.local · rider.ravi@foodflow.local")
    print("  admin: ADMIN_EMAIL / ADMIN_PASSWORD from .env")
    print("Open http://localhost:8080")


if __name__ == "__main__":
    main()
