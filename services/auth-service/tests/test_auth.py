from tests.conftest import INTERNAL, auth, published_types


def register(client, email="alice@example.com", role="CUSTOMER", password="Secret123!"):
    return client.post("/api/auth/register", json={"email": email, "password": password, "full_name": "Alice", "role": role})


def login(client, email="alice@example.com", password="Secret123!"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_register_and_login_returns_jwt(client):
    r = register(client)
    assert r.status_code == 201, r.text
    assert r.json()["role"] == "CUSTOMER"
    assert "UserRegistered" in published_types()

    r = login(client)
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_password_is_hashed(client):
    from app.core.database import SessionLocal
    from app.models import User

    register(client)
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == "alice@example.com").one()
        assert user.password_hash != "Secret123!"
        assert user.password_hash.startswith("$2")


def test_duplicate_email_rejected(client):
    register(client)
    assert register(client).status_code == 409


def test_wrong_password_rejected(client):
    register(client)
    assert login(client, password="nope-nope").status_code == 401


def test_cannot_self_register_as_admin(client):
    r = client.post("/api/auth/register", json={"email": "x@y.com", "password": "Secret123!", "full_name": "X", "role": "SYSTEM_ADMIN"})
    assert r.status_code == 422


def test_invalid_and_missing_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_bootstrap_admin_can_login_and_list_users(client):
    register(client)
    r = login(client, "admin@test.local", "AdminPass123")
    assert r.status_code == 200
    token = r.json()["access_token"]
    users = client.get("/api/users", headers={"Authorization": f"Bearer {token}"})
    assert users.status_code == 200
    assert {u["role"] for u in users.json()} == {"CUSTOMER", "SYSTEM_ADMIN"}


def test_rbac_customer_cannot_list_users(client):
    register(client)
    uid = login(client).json()["user"]["id"]
    assert client.get("/api/users", headers=auth(uid, "CUSTOMER")).status_code == 403


def test_deactivated_user_cannot_login(client):
    uid = register(client).json()["id"]
    admin_token = login(client, "admin@test.local", "AdminPass123").json()["access_token"]
    r = client.patch(f"/api/users/{uid}/status", json={"is_active": False}, headers={"Authorization": f"Bearer {admin_token}"})
    assert r.status_code == 200
    assert login(client).status_code == 403


def test_profile_and_addresses(client):
    register(client)
    token = login(client).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    r = client.put("/api/users/me/profile", json={"phone": "+91 9876543210", "bio": "Loves biryani"}, headers=h)
    assert r.status_code == 200 and r.json()["bio"] == "Loves biryani"

    a1 = client.post("/api/users/me/addresses", json={"line1": "12 MG Road", "city": "Pune", "postal_code": "411001"}, headers=h)
    assert a1.status_code == 201 and a1.json()["is_default"] is True
    a2 = client.post("/api/users/me/addresses", json={"label": "Work", "line1": "IT Park", "city": "Pune", "postal_code": "411057", "is_default": True}, headers=h)
    addresses = client.get("/api/users/me/addresses", headers=h).json()
    assert addresses[0]["id"] == a2.json()["id"] and sum(a["is_default"] for a in addresses) == 1
    assert client.delete(f"/api/users/me/addresses/{a1.json()['id']}", headers=h).status_code == 204


def test_internal_endpoint_requires_key(client):
    uid = register(client).json()["id"]
    assert client.get(f"/internal/users/{uid}").status_code == 403
    assert client.get(f"/internal/users/{uid}", headers=INTERNAL).status_code == 200
