import asyncio
import base64
import io
import json
import time

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.dependencies import get_current_user
from app.core.qr_store import QRStatus, qr_store
from app.schemas.auth import UserProfile

router = APIRouter(prefix="/auth/qr", tags=["qr-auth"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class QRCreateResponse(BaseModel):
    session_id: str
    qr_image_b64: str          # PNG as base64 — desktop renders as <img>
    expires_in: int = 300      # seconds


class QRConfirmRequest(BaseModel):
    access_token: str
    refresh_token: str


class QRStatusResponse(BaseModel):
    status: QRStatus
    # returned only when status == confirmed
    access_token: str | None  = None
    refresh_token: str | None = None
    user_email: str | None    = None
    user_name: str | None     = None
    avatar_url: str | None    = None


# ── Helper ────────────────────────────────────────────────────────────────────

def _make_qr_b64(url: str) -> str:
    """Generate a QR code PNG and return it as a base64 string."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#111827", back_color="#F9FAFB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


# ── Endpoints ─────────────────────────────────────────────────────────────────

# POST /api/v1/auth/qr/create
# Desktop calls this to get a fresh QR session.
@router.post("/create", response_model=QRCreateResponse)
async def qr_create(request: Request, settings=Depends(get_settings)):
    """
    Desktop এ QR login শুরু করতে এই endpoint call করো।
    একটা unique session_id তৈরি করে, সেই session_id সহ phone-side URL QR এ encode করে দেয়।
    """
    session = qr_store.create()

    # URL যেটা phone QR scan করলে খুলবে
    frontend_origin = settings.cors_origins_list[0]  # e.g. http://localhost:3000
    phone_url = f"{frontend_origin}/qr-auth/{session.session_id}"

    qr_b64 = _make_qr_b64(phone_url)

    return QRCreateResponse(
        session_id=session.session_id,
        qr_image_b64=qr_b64,
        expires_in=300,
    )


# GET /api/v1/auth/qr/status/{session_id}  (SSE — Server-Sent Events)
# Desktop polls this. When phone confirms login, desktop receives tokens.
@router.get("/status/{session_id}")
async def qr_status_sse(session_id: str, request: Request):
    """
    Server-Sent Events stream — desktop এটা subscribe করে।
    Phone confirm করলেই desktop tokens পেয়ে redirect হয়।
    """

    async def event_stream():
        while True:
            # Client disconnect হয়ে গেলে বন্ধ করো
            if await request.is_disconnected():
                break

            session = qr_store.get(session_id)

            if session is None:
                # Expired or not found
                data = json.dumps({"status": QRStatus.EXPIRED})
                yield f"data: {data}\n\n"
                break

            payload: dict = {"status": session.status}

            if session.status == QRStatus.CONFIRMED:
                payload.update({
                    "access_token":  session.access_token,
                    "refresh_token": session.refresh_token,
                    "user_email":    session.user_email,
                    "user_name":     session.user_name,
                    "avatar_url":    session.avatar_url,
                })
                yield f"data: {json.dumps(payload)}\n\n"
                # Session consumed — delete it so tokens aren't re-served
                qr_store.delete(session_id)
                break

            yield f"data: {json.dumps(payload)}\n\n"
            await asyncio.sleep(2)  # poll every 2 seconds

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",   # disable nginx buffering
        },
    )


# POST /api/v1/auth/qr/scan/{session_id}
# Phone calls this just after scanning (before Google login) to mark scanned.
@router.post("/scan/{session_id}", status_code=status.HTTP_200_OK)
async def qr_scan(session_id: str):
    """
    Phone QR scan করার সাথে সাথে এটা call করে।
    Desktop 'scanned' state দেখে QR এ visual feedback দিতে পারে।
    """
    ok = qr_store.mark_scanned(session_id)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="QR session not found or already used.",
        )
    return {"message": "scanned"}


# POST /api/v1/auth/qr/confirm/{session_id}
# Phone calls this AFTER completing Google OAuth — passes tokens to desktop.
@router.post("/confirm/{session_id}", status_code=status.HTTP_200_OK)
async def qr_confirm(
    session_id: str,
    body: QRConfirmRequest,
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Phone Google login সম্পন্ন হলে এই endpoint call করো।
    Authorization: Bearer <phone's access_token> header দিতে হবে।
    Desktop এর SSE stream এ tokens push হবে।
    """
    ok = qr_store.confirm(
        session_id=session_id,
        access_token=body.access_token,
        refresh_token=body.refresh_token,
        user_email=current_user.email,
        user_name=current_user.full_name,
        avatar_url=current_user.avatar_url,
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="QR session not found, already confirmed, or expired.",
        )
    return {"message": "confirmed"}
