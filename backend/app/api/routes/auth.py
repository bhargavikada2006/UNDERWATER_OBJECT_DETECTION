from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.auth import AuthTokenResponse, LoginRequest, RegisterRequest, ResetPasswordRequest, UserProfileOut
from app.services.auth_service import authenticate_user, get_user_from_token, register_user, reset_user_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authorization header.")
    return parts[1].strip()


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_endpoint(payload: RegisterRequest, db: Session = Depends(get_db)):
    return register_user(db, payload)


@router.post("/login", response_model=AuthTokenResponse)
def login_endpoint(payload: LoginRequest, db: Session = Depends(get_db)):
    return authenticate_user(db, payload)


@router.post("/reset-password", response_model=AuthTokenResponse)
def reset_password_endpoint(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    return reset_user_password(db, payload)


@router.get("/me", response_model=UserProfileOut)
def me_endpoint(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    token = _extract_bearer_token(authorization)
    return get_user_from_token(db, token)


@router.post("/logout")
def logout_endpoint():
    return {"status": "signed_out"}
