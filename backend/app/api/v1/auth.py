from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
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
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new engineer account",
)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return AuthService.register_user(db, payload)


@router.post("/login", response_model=TokenResponse, summary="Authenticate and obtain JWT access token")
def login(payload: UserLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return AuthService.login_user(db, payload)


@router.get("/me", response_model=UserOut, summary="Get current authenticated engineer profile")
def me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)


@router.patch(
    "/me/phone",
    response_model=UserOut,
    summary="Set or update recovery phone number on current engineer profile",
)
def update_phone(
    payload: PhoneUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    return AuthService.update_phone_number(db, current_user, payload)


@router.post(
    "/password-reset/request",
    response_model=PhonePasswordResetRequestResponse,
    summary="Request a phone-number password reset verification code",
)
def request_phone_password_reset(
    payload: PhonePasswordResetRequest,
    db: Session = Depends(get_db),
) -> PhonePasswordResetRequestResponse:
    return AuthService.request_phone_password_reset(db, payload)


@router.post(
    "/password-reset/confirm",
    response_model=MessageResponse,
    summary="Verify phone reset code and set a new password",
)
def confirm_phone_password_reset(
    payload: PhonePasswordResetConfirmRequest,
    db: Session = Depends(get_db),
) -> MessageResponse:
    return AuthService.confirm_phone_password_reset(db, payload)
