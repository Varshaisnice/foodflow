"""Test setup: isolated SQLite database, RabbitMQ disabled (events captured in memory)."""
import os
import tempfile
import time

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["INTERNAL_API_KEY"] = "test-internal-key"
os.environ["EVENTS_ENABLED"] = "false"
os.environ["TAX_RATE"] = "0.05"
os.environ["PAYMENT_RANDOM_FAILURE_RATE"] = "0"
os.environ["ADMIN_EMAIL"] = "admin@test.local"
os.environ["ADMIN_PASSWORD"] = "AdminPass123"

import jwt  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import Base, engine  # noqa: E402
from app.core.messaging import publisher  # noqa: E402
from app.main import app  # noqa: E402

INTERNAL = {"X-Internal-Key": "test-internal-key"}


def make_token(user_id: int, role: str, name: str = "Test User") -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": str(user_id), "email": f"u{user_id}@test.local", "role": role, "name": name,
         "type": "access", "iat": now, "exp": now + 3600},
        "test-secret", algorithm="HS256",
    )


def auth(user_id: int, role: str, name: str = "Test User") -> dict:
    return {"Authorization": f"Bearer {make_token(user_id, role, name)}"}


def published_types() -> list[str]:
    return [e["event_type"] for e in publisher.published]


def event(event_type: str, order_id=None, data=None, event_id=None) -> dict:
    import uuid
    return {"event_id": event_id or str(uuid.uuid4()), "event_type": event_type, "order_id": order_id,
            "timestamp": "2026-01-01T00:00:00+00:00", "source": "test", "data": data or {}}


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    publisher.published.clear()
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
