"""JWT verification and role-based access control.

Tokens are issued by the Auth Service and verified locally by every service
using the shared JWT_SECRET (stateless validation, no call to Auth needed).
"""
from dataclasses import dataclass
from typing import Optional

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings

CUSTOMER = "CUSTOMER"
RESTAURANT_ADMIN = "RESTAURANT_ADMIN"
DELIVERY_PARTNER = "DELIVERY_PARTNER"
SYSTEM_ADMIN = "SYSTEM_ADMIN"

_bearer = HTTPBearer(auto_error=False)


@dataclass
class CurrentUser:
    id: int
    email: str
    role: str
    name: str

    @property
    def is_admin(self) -> bool:
        return self.role == SYSTEM_ADMIN


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid authentication token")
    if payload.get("type") != "access":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token type")
    return payload


def get_current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> CurrentUser:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    p = decode_token(creds.credentials)
    return CurrentUser(id=int(p["sub"]), email=p.get("email", ""), role=p.get("role", ""), name=p.get("name", ""))


def require_roles(*roles: str):
    def dependency(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")
        return user

    return dependency


def require_internal(x_internal_key: Optional[str] = Header(default=None)) -> None:
    """Protects /internal/* endpoints used only for service-to-service calls."""
    if x_internal_key != settings.INTERNAL_API_KEY:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Internal endpoint")
