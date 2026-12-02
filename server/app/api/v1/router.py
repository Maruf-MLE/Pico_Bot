from fastapi import APIRouter
from app.api.v1.endpoints import auth, qr_auth, ai, realtime_stt

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(qr_auth.router)
api_router.include_router(ai.router)
api_router.include_router(realtime_stt.router)
