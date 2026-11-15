from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
SelfRegistrableRole = Literal["CUSTOMER", "RESTAURANT_ADMIN", "DELIVERY_PARTNER"]


class RegisterRequest(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, pattern=r"^[0-9+\-\s]{7,20}$")
    role: SelfRegistrableRole = "CUSTOMER"

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.strip().lower()


class LoginRequest(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.strip().lower()


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    phone: Optional[str]
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class ProfileOut(BaseModel):
    user: UserOut
    avatar_url: Optional[str] = None
    bio: Optional[str] = None


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, pattern=r"^[0-9+\-\s]{7,20}$")
    avatar_url: Optional[str] = Field(default=None, max_length=500)
    bio: Optional[str] = Field(default=None, max_length=1000)


class AddressIn(BaseModel):
    label: str = Field(default="Home", max_length=50)
    line1: str = Field(min_length=3, max_length=255)
    line2: Optional[str] = Field(default=None, max_length=255)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(default="", max_length=100)
    postal_code: str = Field(min_length=3, max_length=20)
    landmark: Optional[str] = Field(default=None, max_length=255)
    is_default: bool = False


class AddressOut(AddressIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


class UserStatusUpdate(BaseModel):
    is_active: bool


class UserStats(BaseModel):
    total: int
    active: int
    by_role: dict[str, int]
