from fastapi import APIRouter
from app.api.v1.endpoints import auth, qr_auth, ai

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(qr_auth.router)
api_router.include_router(ai.router)
