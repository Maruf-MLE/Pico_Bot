import jwt
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.dependencies import get_current_user, decode_supabase_token
from app.core.config import get_settings
from app.core.supabase import get_supabase
from app.schemas.auth import (
    AuthResponse,
    MessageResponse,
    TokenVerifyRequest,
    UserProfile,
)

router = APIRouter(prefix="/auth", tags=["auth"])


# ─────────────────────────────────────────────────────────────────────────────
#  POST /api/v1/auth/verify
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/verify",
    response_model=AuthResponse,
    summary="Verify Supabase access token from frontend",
)
async def verify_token(
    body: TokenVerifyRequest,
    settings=Depends(get_settings),
):
    try:
        payload = decode_supabase_token(body.access_token, settings.supabase_url)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired. Please sign in again.",
        )
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
        )

    user_metadata: dict = payload.get("user_metadata", {})

    user = UserProfile(
        id=payload["sub"],
        email=payload.get("email", user_metadata.get("email", "")),
        full_name=user_metadata.get("full_name") or user_metadata.get("name"),
        avatar_url=user_metadata.get("avatar_url") or user_metadata.get("picture"),
        provider=payload.get("app_metadata", {}).get("provider", "google"),
        is_verified=payload.get("email_confirmed_at") is not None
                    or user_metadata.get("email_verified", False),
    )

    return AuthResponse(user=user, message="Authenticated successfully")


# ─────────────────────────────────────────────────────────────────────────────
#  GET /api/v1/auth/me
# ─────────────────────────────────────────────────────────────────────────────
@router.get(
    "/me",
    response_model=UserProfile,
    summary="Get current authenticated user profile",
)
async def get_me(
    current_user: UserProfile = Depends(get_current_user),
):
    return current_user


# ─────────────────────────────────────────────────────────────────────────────
#  POST /api/v1/auth/logout
# ─────────────────────────────────────────────────────────────────────────────
@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Revoke all server-side sessions for the current user",
)
async def logout(
    current_user: UserProfile = Depends(get_current_user),
    supabase=Depends(get_supabase),
):
    try:
        supabase.auth.admin.sign_out(current_user.id, scope="global")
    except TypeError:
        try:
            supabase.auth.admin.sign_out(current_user.id)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Logout failed on server: {exc}",
            )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Logout failed on server: {exc}",
        )
    return MessageResponse(message="Logged out successfully. All sessions revoked.")
