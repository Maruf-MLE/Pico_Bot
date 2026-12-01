from pydantic import BaseModel, EmailStr, Field
from typing import Optional


# ── Token sent FROM frontend TO backend ──────────────────────────────────────
class TokenVerifyRequest(BaseModel):
    """Frontend sends the Supabase access_token for server-side verification."""
    access_token: str = Field(..., min_length=10, description="Supabase JWT access token")


# ── Authenticated user profile returned by backend ───────────────────────────
class UserProfile(BaseModel):
    id: str                         = Field(..., description="Supabase user UUID")
    email: EmailStr                 = Field(..., description="User email from Google")
    full_name: Optional[str]        = Field(None, description="Full name from Google")
    avatar_url: Optional[str]       = Field(None, description="Google profile picture URL")
    provider: str                   = Field(default="google")
    is_verified: bool               = Field(default=False)


# ── Response returned after successful token verification ─────────────────────
class AuthResponse(BaseModel):
    user: UserProfile
    message: str = "Authenticated successfully"


# ── Generic success message ───────────────────────────────────────────────────
class MessageResponse(BaseModel):
    message: str


# ── Error response ────────────────────────────────────────────────────────────
class ErrorResponse(BaseModel):
    detail: str
