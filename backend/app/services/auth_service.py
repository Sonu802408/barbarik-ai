import logging
import secrets
from datetime import timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, ServiceUnavailableError, UnauthorizedError
from app.core.security import create_access_token, hash_password, verify_password
from app.db.base import utc_now
from app.models.user import User
from app.schemas.auth import (
    MessageResponse,
    PhonePasswordResetConfirmRequest,
    PhonePasswordResetRequest,
    PhonePasswordResetRequestResponse,
    PhoneUpdateRequest,
    TokenResponse,
    UserLoginRequest,
    UserOut,
    UserRegisterRequest,
)

logger = logging.getLogger("barbarik.auth")
RESET_OTP_EXPIRE_MINUTES = 10
RESET_MAX_ATTEMPTS = 5


class AuthService:
    @staticmethod
    def register_user(db: Session, payload: UserRegisterRequest) -> TokenResponse:
        normalized_email = payload.email.strip().lower()
        existing = db.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        if payload.phone_number:
            existing_phone = db.scalar(select(User).where(User.phone_number == payload.phone_number))
            if existing_phone is not None:
                raise ConflictError("An account with this phone number already exists.")

        user = User(
            email=normalized_email,
            full_name=payload.full_name.strip(),
            organization=payload.organization.strip() if payload.organization else None,
            phone_number=payload.phone_number,
            password_hash=hash_password(payload.password),
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        settings = get_settings()
        token = create_access_token(subject=user.id, extra_claims={"email": user.email})
        return TokenResponse(
            access_token=token,
            expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
            user=UserOut.model_validate(user),
        )

    @staticmethod
    def login_user(db: Session, payload: UserLoginRequest) -> TokenResponse:
        normalized_email = payload.email.strip().lower()
        user = db.scalar(select(User).where(User.email == normalized_email))
        if user is None or not verify_password(payload.password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.")
        if not user.is_active:
            raise UnauthorizedError("This account is inactive.")

        settings = get_settings()
        token = create_access_token(subject=user.id, extra_claims={"email": user.email})
        return TokenResponse(
            access_token=token,
            expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
            user=UserOut.model_validate(user),
        )

    @staticmethod
    def update_phone_number(db: Session, user: User, payload: PhoneUpdateRequest) -> UserOut:
        if payload.phone_number:
            existing_phone = db.scalar(
                select(User).where(User.phone_number == payload.phone_number, User.id != user.id)
            )
            if existing_phone is not None:
                raise ConflictError("Another account is already using this phone number.")

        user.phone_number = payload.phone_number
        db.add(user)
        db.commit()
        db.refresh(user)
        return UserOut.model_validate(user)

    @staticmethod
    def request_phone_password_reset(
        db: Session, payload: PhonePasswordResetRequest
    ) -> PhonePasswordResetRequestResponse:
        user = db.scalar(select(User).where(User.phone_number == payload.phone_number))
        if user is None or not user.is_active:
            raise NotFoundError("Account", payload.phone_number)
        if payload.email and user.email != payload.email.strip().lower():
            raise UnauthorizedError("Email does not match the account registered to this phone number.")

        settings = get_settings()
        otp = f"{secrets.randbelow(1_000_000):06d}"
        user.password_reset_code_hash = hash_password(otp)
        user.password_reset_expires_at = utc_now() + timedelta(minutes=RESET_OTP_EXPIRE_MINUTES)
        user.password_reset_attempts = 0
        db.add(user)
        db.commit()

        sms_provider = settings.SMS_PROVIDER.strip().lower()
        if sms_provider == "twilio":
            if not (settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER):
                raise ServiceUnavailableError(
                    "Twilio SMS credentials are incomplete on the server.",
                    code="SMS_PROVIDER_NOT_CONFIGURED",
                )
            twilio_url = (
                f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
            )
            try:
                resp = httpx.post(
                    twilio_url,
                    data={
                        "To": payload.phone_number,
                        "From": settings.TWILIO_FROM_NUMBER,
                        "Body": f"BARBARIK AI password reset code: {otp} (valid for {RESET_OTP_EXPIRE_MINUTES} minutes).",
                    },
                    auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                    timeout=15.0,
                )
                resp.raise_for_status()
            except httpx.HTTPError as exc:
                raise ServiceUnavailableError(
                    f"Failed to dispatch SMS reset code: {exc}",
                    code="SMS_DELIVERY_FAILED",
                ) from exc

            return PhonePasswordResetRequestResponse(
                message=f"Verification code sent via SMS to {payload.phone_number}.",
                expires_in_minutes=RESET_OTP_EXPIRE_MINUTES,
                delivery_mode="sms",
                dev_otp=None,
            )

        if sms_provider == "none" and settings.APP_ENV.strip().lower() in {"development", "test"}:
            logger.info(
                "Issued local-dev phone password reset OTP",
                extra={"user_id": user.id, "phone_number": payload.phone_number},
            )
            return PhonePasswordResetRequestResponse(
                message="Local development verification code generated (no external SMS provider configured).",
                expires_in_minutes=RESET_OTP_EXPIRE_MINUTES,
                delivery_mode="local_dev",
                dev_otp=otp,
            )

        raise ServiceUnavailableError(
            "SMS provider is not configured for phone password resets.",
            code="SMS_PROVIDER_NOT_CONFIGURED",
        )

    @staticmethod
    def confirm_phone_password_reset(
        db: Session, payload: PhonePasswordResetConfirmRequest
    ) -> MessageResponse:
        user = db.scalar(select(User).where(User.phone_number == payload.phone_number))
        if user is None or not user.is_active:
            raise NotFoundError("Account", payload.phone_number)

        if not user.password_reset_code_hash or not user.password_reset_expires_at:
            raise UnauthorizedError("No active password reset request found. Please request a new code.")

        expires_at = user.password_reset_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if utc_now() > expires_at:
            user.password_reset_code_hash = None
            user.password_reset_expires_at = None
            user.password_reset_attempts = 0
            db.add(user)
            db.commit()
            raise UnauthorizedError("Verification code has expired. Please request a new code.")

        if user.password_reset_attempts >= RESET_MAX_ATTEMPTS:
            raise UnauthorizedError("Too many invalid verification attempts. Please request a new code.")

        if not verify_password(payload.code.strip(), user.password_reset_code_hash):
            user.password_reset_attempts += 1
            db.add(user)
            db.commit()
            raise UnauthorizedError("Invalid verification code.")

        user.password_hash = hash_password(payload.new_password)
        user.password_reset_code_hash = None
        user.password_reset_expires_at = None
        user.password_reset_attempts = 0
        db.add(user)
        db.commit()
        return MessageResponse(message="Password updated successfully. You can now sign in with your new password.")
