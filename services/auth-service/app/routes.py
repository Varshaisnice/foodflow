from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.messaging import publisher
from app.core.security import SYSTEM_ADMIN, CurrentUser, get_current_user, require_internal, require_roles
from app.models import Address, Role, User, UserProfile
from app.schemas import (
    AddressIn, AddressOut, LoginRequest, ProfileOut, ProfileUpdate, RegisterRequest,
    TokenResponse, UserOut, UserStats, UserStatusUpdate,
)
from app.services import create_access_token, get_role, hash_password, to_user_out, verify_password

auth_router = APIRouter(prefix="/api/auth", tags=["Authentication"])
users_router = APIRouter(prefix="/api/users", tags=["Users"])
internal_router = APIRouter(prefix="/internal", tags=["Internal"], dependencies=[Depends(require_internal)])


def _load_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user


# ---------------------------------------------------------------- auth
@auth_router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        full_name=body.full_name.strip(),
        phone=body.phone,
        role_id=get_role(db, body.role).id,
    )
    user.profile = UserProfile()
    db.add(user)
    db.commit()
    db.refresh(user)
    publisher.publish("UserRegistered", None, {
        "user_id": user.id, "email": user.email, "full_name": user.full_name,
        "phone": user.phone, "role": user.role.name,
    })
    return to_user_out(user)


@auth_router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated")
    token, expires_in = create_access_token(user)
    return TokenResponse(access_token=token, expires_in=expires_in, user=to_user_out(user))


@auth_router.get("/me", response_model=UserOut)
def me(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return to_user_out(_load_user(db, current.id))


@auth_router.post("/verify")
def verify(current: CurrentUser = Depends(get_current_user)):
    """Validates the bearer token and returns its claims (useful for demos/Postman)."""
    return {"valid": True, "user_id": current.id, "email": current.email, "role": current.role, "name": current.name}


# ---------------------------------------------------------------- profile
@users_router.get("/me/profile", response_model=ProfileOut)
def get_profile(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    user = _load_user(db, current.id)
    profile = user.profile or UserProfile()
    return ProfileOut(user=to_user_out(user), avatar_url=profile.avatar_url, bio=profile.bio)


@users_router.put("/me/profile", response_model=ProfileOut)
def update_profile(body: ProfileUpdate, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    user = _load_user(db, current.id)
    if user.profile is None:
        user.profile = UserProfile()
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if body.phone is not None:
        user.phone = body.phone
    if body.avatar_url is not None:
        user.profile.avatar_url = body.avatar_url
    if body.bio is not None:
        user.profile.bio = body.bio
    db.commit()
    db.refresh(user)
    return ProfileOut(user=to_user_out(user), avatar_url=user.profile.avatar_url, bio=user.profile.bio)


# ---------------------------------------------------------------- addresses
def _clear_default(db: Session, user_id: int) -> None:
    for addr in db.scalars(select(Address).where(Address.user_id == user_id, Address.is_default.is_(True))):
        addr.is_default = False


@users_router.get("/me/addresses", response_model=list[AddressOut])
def list_addresses(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(Address).where(Address.user_id == current.id).order_by(Address.is_default.desc(), Address.id)
    ).all()


@users_router.post("/me/addresses", response_model=AddressOut, status_code=201)
def add_address(body: AddressIn, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    has_any = db.scalar(select(func.count()).select_from(Address).where(Address.user_id == current.id))
    data = body.model_dump()
    if not has_any:
        data["is_default"] = True
    if data["is_default"]:
        _clear_default(db, current.id)
    addr = Address(user_id=current.id, **data)
    db.add(addr)
    db.commit()
    db.refresh(addr)
    return addr


def _own_address(db: Session, address_id: int, user_id: int) -> Address:
    addr = db.get(Address, address_id)
    if addr is None or addr.user_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Address not found")
    return addr


@users_router.put("/me/addresses/{address_id}", response_model=AddressOut)
def update_address(address_id: int, body: AddressIn, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    addr = _own_address(db, address_id, current.id)
    if body.is_default:
        _clear_default(db, current.id)
    for k, v in body.model_dump().items():
        setattr(addr, k, v)
    db.commit()
    db.refresh(addr)
    return addr


@users_router.delete("/me/addresses/{address_id}", status_code=204)
def delete_address(address_id: int, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own_address(db, address_id, current.id))
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- admin
@users_router.get("", response_model=list[UserOut])
def list_users(
    role: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    _: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)),
    db: Session = Depends(get_db),
):
    q = select(User).join(Role)
    if role:
        q = q.where(Role.name == role.upper())
    if search:
        like = f"%{search.lower()}%"
        q = q.where(func.lower(User.full_name).like(like) | User.email.like(like))
    return [to_user_out(u) for u in db.scalars(q.order_by(User.id)).all()]


@users_router.get("/stats", response_model=UserStats)
def user_stats(_: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    rows = db.execute(select(Role.name, func.count(User.id)).join(User, User.role_id == Role.id, isouter=True).group_by(Role.name)).all()
    total = db.scalar(select(func.count()).select_from(User)) or 0
    active = db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True))) or 0
    return UserStats(total=total, active=active, by_role={name: count for name, count in rows})


@users_router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, _: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    return to_user_out(_load_user(db, user_id))


@users_router.patch("/{user_id}/status", response_model=UserOut)
def set_user_status(user_id: int, body: UserStatusUpdate, current: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    user = _load_user(db, user_id)
    if user.id == current.id and not body.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate your own account")
    user.is_active = body.is_active
    db.commit()
    db.refresh(user)
    publisher.publish("UserStatusChanged", None, {"user_id": user.id, "role": user.role.name, "is_active": user.is_active})
    return to_user_out(user)


# ---------------------------------------------------------------- internal
@internal_router.get("/users/{user_id}", response_model=UserOut)
def internal_get_user(user_id: int, db: Session = Depends(get_db)):
    return to_user_out(_load_user(db, user_id))
