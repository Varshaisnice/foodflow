from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import Optional
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import SYSTEM_ADMIN, CurrentUser, get_current_user, require_roles
from app.models import Notification, NotificationPreference

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    audience: str
    event_type: str
    order_id: Optional[int]
    title: str
    message: str
    channel: str
    is_read: bool
    created_at: datetime


class PreferencesIn(BaseModel):
    in_app_enabled: bool = True
    email_enabled: bool = False
    order_updates: bool = True
    promotions: bool = False


class PreferencesOut(PreferencesIn):
    model_config = ConfigDict(from_attributes=True)
    user_id: int


@router.get("", response_model=list[NotificationOut])
def list_notifications(unread_only: bool = False, limit: int = Query(default=50, le=200),
                       user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        q = q.where(Notification.is_read.is_(False))
    return db.scalars(q.order_by(Notification.id.desc()).limit(limit)).all()


@router.get("/unread-count")
def unread_count(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False)))
    return {"unread": n or 0}


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if n is None or n.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    n.is_read = True
    db.commit()
    db.refresh(n)
    return n


@router.post("/read-all")
def mark_all_read(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    result = db.execute(update(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False)).values(is_read=True))
    db.commit()
    return {"updated": result.rowcount}


def _prefs(db: Session, user_id: int) -> NotificationPreference:
    pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user_id))
    if pref is None:
        pref = NotificationPreference(user_id=user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


@router.get("/preferences", response_model=PreferencesOut)
def get_preferences(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return _prefs(db, user.id)


@router.put("/preferences", response_model=PreferencesOut)
def set_preferences(body: PreferencesIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = _prefs(db, user.id)
    for k, v in body.model_dump().items():
        setattr(pref, k, v)
    db.commit()
    db.refresh(pref)
    return pref


@router.get("/admin/recent", response_model=list[NotificationOut])
def recent(limit: int = Query(default=100, le=500), _: CurrentUser = Depends(require_roles(SYSTEM_ADMIN)), db: Session = Depends(get_db)):
    return db.scalars(select(Notification).order_by(Notification.id.desc()).limit(limit)).all()
