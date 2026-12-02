import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.api.v1.router import api_router

settings = get_settings()

# ── Configure Logging ─────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# Enable detailed logging for our modules
logging.getLogger("app").setLevel(logging.INFO)
logging.getLogger("app.core.deepgram_stt").setLevel(logging.INFO)
logging.getLogger("app.core.assemblyai_stt").setLevel(logging.INFO)
logging.getLogger("app.agent").setLevel(logging.INFO)

app = FastAPI(
    title="Pico Bot API",
    version="0.1.0",
    debug=settings.app_debug,
    docs_url="/docs" if settings.app_debug else None,
    redoc_url="/redoc" if settings.app_debug else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(api_router)


# ── Health & Root ─────────────────────────────────────────────────────────────
@app.get("/", tags=["root"])
async def root() -> dict:
    return {
        "title": "Pico Bot API",
        "status": "running",
        "version": "0.1.0",
        "env": settings.app_env,
        "health": "/health",
    }


@app.get("/health", tags=["health"])
async def health_check() -> dict:
    return {"status": "ok", "env": settings.app_env}
