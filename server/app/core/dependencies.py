import logging
from functools import lru_cache

import jwt
from jwt import PyJWKClient
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.schemas.auth import UserProfile

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=True)


@lru_cache(maxsize=1)
def _get_jwks_client(supabase_url: str) -> PyJWKClient:
    """
    Cached JWKS client — fetches Supabase public keys once and caches them.
    Supabase uses ES256 (Elliptic Curve) for new projects.
    """
    jwks_url = f"{supabase_url}/auth/v1/.well-known/jwks.json"
    return PyJWKClient(jwks_url, cache_keys=True)


def _decode_jwt_secret(secret: str) -> bytes:
    """
    Legacy helper kept for any caller that still needs the raw HS256 secret bytes.
    Supabase Base64url-encodes the secret in the dashboard.
    """
    import base64
    padded = secret + "=" * (-len(secret) % 4)
    return base64.b64decode(padded)


def decode_supabase_token(token: str, supabase_url: str) -> dict:
    """
    Decode and verify a Supabase JWT.
    Supports ES256 (new projects) via JWKS and HS256 (legacy) as fallback.
    """
    # ── Try ES256 via JWKS first (new Supabase projects) ─────────────────────
    try:
        jwks_client = _get_jwks_client(supabase_url)
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise  # re-raise — caller handles this
    except jwt.InvalidTokenError:
        raise  # re-raise


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    settings=Depends(get_settings),
) -> UserProfile:
    """
    FastAPI dependency — validates the Supabase JWT via JWKS (ES256/RS256).
    Falls back to HS256 with raw secret for legacy projects.
    No Supabase Admin API call needed.
    """
    token = credentials.credentials

    try:
        payload = decode_supabase_token(token, settings.supabase_url)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError as exc:
        # Fallback: try HS256 with decoded secret (legacy Supabase projects)
        try:
            secret_bytes = _decode_jwt_secret(settings.supabase_jwt_secret)
            payload = jwt.decode(
                token,
                secret_bytes,
                algorithms=["HS256"],
                audience="authenticated",
            )
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired. Please sign in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except jwt.InvalidTokenError as exc2:
            logger.warning("JWT validation failed (ES256+HS256): %s | %s", exc, exc2)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid token: {exc2}",
                headers={"WWW-Authenticate": "Bearer"},
            )

    user_metadata: dict = payload.get("user_metadata", {})

    return UserProfile(
        id=payload["sub"],
        email=payload.get("email", user_metadata.get("email", "")),
        full_name=user_metadata.get("full_name") or user_metadata.get("name"),
        avatar_url=user_metadata.get("avatar_url") or user_metadata.get("picture"),
        provider=payload.get("app_metadata", {}).get("provider", "google"),
        is_verified=payload.get("email_confirmed_at") is not None
                    or user_metadata.get("email_verified", False),
    )
