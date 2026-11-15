"""Business logic: password hashing, token issuing, bootstrap data."""
from datetime import datetime, timedelta, timezone
import logging

import bcrypt
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Role, User, UserProfile
from app.schemas import UserOut

log = logging.getLogger("auth.services")

ROLE_DESCRIPTIONS = {
    "CUSTOMER": "Orders food from restaurants",
    "RESTAURANT_ADMIN": "Manages a restaurant, its menu and incoming orders",
    "DELIVERY_PARTNER": "Picks up and delivers orders",
    "SYSTEM_ADMIN": "Administers the whole platform",
}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def create_access_token(user: User) -> tuple[str, int]:
    expires_in = settings.JWT_EXPIRE_MINUTES * 60
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role.name,
        "name": user.full_name,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM), expires_in


def to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id, email=user.email, full_name=user.full_name, phone=user.phone,
        role=user.role.name, is_active=user.is_active, created_at=user.created_at,
    )


def get_role(db: Session, name: str) -> Role:
    role = db.scalar(select(Role).where(Role.name == name))
    if role is None:
        raise RuntimeError(f"Role {name} missing; bootstrap did not run")
    return role


def bootstrap(db: Session) -> None:
    """Ensure the four roles exist and (optionally) a system admin account."""
    for name, desc in ROLE_DESCRIPTIONS.items():
        if db.scalar(select(Role).where(Role.name == name)) is None:
            db.add(Role(name=name, description=desc))
    db.commit()

    if settings.ADMIN_EMAIL and settings.ADMIN_PASSWORD:
        email = settings.ADMIN_EMAIL.lower()
        if db.scalar(select(User).where(User.email == email)) is None:
            admin = User(
                email=email,
                password_hash=hash_password(settings.ADMIN_PASSWORD),
                full_name="System Administrator",
                role_id=get_role(db, "SYSTEM_ADMIN").id,
            )
            admin.profile = UserProfile()
            db.add(admin)
            db.commit()
            log.info("Bootstrapped system admin %s", email)
