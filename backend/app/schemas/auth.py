import re
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def normalize_phone_number(value: Optional[str]) -> Optional[str]:
    """Normalize and validate an international or local phone number."""
    if value is None:
        return None
    cleaned = re.sub(r"[\s\-\(\)\.]+", "", value.strip())
    if not cleaned:
        return None
    if not re.fullmatch(r"\+?[0-9]{10,15}", cleaned):
        raise ValueError("Phone number must contain 10 to 15 digits (optionally starting with '+').")
    return cleaned


class UserRegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    organization: Optional[str] = Field(default=None, max_length=160)
    phone_number: Optional[str] = Field(default=None, max_length=32)

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return normalize_phone_number(v)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class PhoneUpdateRequest(BaseModel):
    phone_number: Optional[str] = Field(default=None, max_length=32)

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return normalize_phone_number(v)


class PhonePasswordResetRequest(BaseModel):
    phone_number: str = Field(min_length=7, max_length=32)
    email: Optional[EmailStr] = None

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        normalized = normalize_phone_number(v)
        if not normalized:
            raise ValueError("Phone number is required.")
        return normalized


class PhonePasswordResetRequestResponse(BaseModel):
    message: str
    expires_in_minutes: int
    delivery_mode: str
    dev_otp: Optional[str] = None


class PhonePasswordResetConfirmRequest(BaseModel):
    phone_number: str = Field(min_length=7, max_length=32)
    code: str = Field(min_length=4, max_length=12)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        normalized = normalize_phone_number(v)
        if not normalized:
            raise ValueError("Phone number is required.")
        return normalized


class MessageResponse(BaseModel):
    message: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    full_name: str
    organization: Optional[str]
    phone_number: Optional[str] = None
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserOut
