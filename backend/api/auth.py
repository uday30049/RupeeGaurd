import os
import logging
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Depends, Request, Response, status
from pydantic import BaseModel, Field

from backend.services.auth_service import (
    create_user,
    authenticate_user,
    authenticate_google_user,
    create_token_pair,
    decode_token,
    get_user_by_id,
    serialize_user,
    REFRESH_TOKEN_EXPIRE_DAYS,
)
from backend.services.auth_dependencies import get_current_user


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])

IS_PRODUCTION = (
    os.getenv("ENVIRONMENT", "").lower() == "production"
)

COOKIE_SECURE = IS_PRODUCTION
COOKIE_SAMESITE = "none" if IS_PRODUCTION else "lax"


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    name: str | None = Field(default=None, max_length=100)


class LoginRequest(BaseModel):
    email: str
    password: str


class GoogleLoginRequest(BaseModel):
    credential: str


def set_refresh_cookie(response: Response, token: str):
    response.set_cookie(
        key="recall_refresh_token",
        value=token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        max_age=int(timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS).total_seconds()),
        path="/api/auth",
    )


def clear_refresh_cookie(response: Response):
    response.delete_cookie(
        key="recall_refresh_token",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        path="/api/auth",
    )


def token_response(user: dict, response: Response):
    tokens = create_token_pair(user)

    set_refresh_cookie(
        response,
        tokens["refresh_token"],
    )

    return {
        "access_token": tokens["access_token"],
        "token_type": tokens["token_type"],
        "user": tokens["user"],
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    response: Response,
):
    try:
        user = await create_user(
            email=payload.email,
            password=payload.password,
            name=payload.name,
        )

        return token_response(user, response)

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )

    except Exception:
        logger.exception("Unexpected error during registration.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration failed. Please try again.",
        )


@router.post("/login")
async def login(
    payload: LoginRequest,
    response: Response,
):
    user = await authenticate_user(
        email=payload.email,
        password=payload.password,
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    return token_response(user, response)


@router.post("/google")
async def google_login(
    payload: GoogleLoginRequest,
    response: Response,
):
    try:
        user = await authenticate_google_user(
            payload.credential,
        )

        return token_response(user, response)

    except ValueError as exc:
        logger.warning(
            "Google sign-in validation failed: %s",
            exc,
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        )

    except Exception:
        logger.exception(
            "Unexpected error during Google sign-in."
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Google sign-in failed. Check backend logs.",
        )


@router.post("/refresh")
async def refresh_access_token(
    request: Request,
    response: Response,
):
    refresh_token = request.cookies.get(
        "recall_refresh_token"
    )

    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing. Please sign in again.",
        )

    user_id = decode_token(
        refresh_token,
        expected_type="refresh",
    )

    if not user_id:
        clear_refresh_cookie(response)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token is invalid or expired.",
        )

    user = await get_user_by_id(user_id)

    if not user:
        clear_refresh_cookie(response)

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
        )

    tokens = create_token_pair(user)

    set_refresh_cookie(
        response,
        tokens["refresh_token"],
    )

    return {
        "access_token": tokens["access_token"],
        "token_type": tokens["token_type"],
        "user": tokens["user"],
    }


@router.post("/logout")
async def logout(response: Response):
    clear_refresh_cookie(response)

    return {
        "message": "Logged out successfully."
    }


@router.get("/me")
async def get_me(
    current_user: dict = Depends(get_current_user),
):
    return {
        "user": serialize_user(current_user)
    }