from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ───────────────────────────────────────────────────────────────────
    app_env: str = "development"
    app_debug: bool = True
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # CORS — frontend origin(s), comma-separated in .env
    # e.g. CORS_ORIGINS=http://localhost:3000,https://yourapp.com
    cors_origins: str = "http://localhost:3000"

    # ── Supabase ──────────────────────────────────────────────────────────────
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    # JWT secret — copy from Supabase Dashboard → Settings → API → JWT Secret
    supabase_jwt_secret: str

    # ── Google / Gemini ───────────────────────────────────────────────────────
    # Google AI Studio — https://aistudio.google.com/app/apikey
    google_api_key: str

    # Gemini chat model (gemini-2.0-flash is fast & cost-effective)
    gemini_model: str = "gemini-2.0-flash"
    gemini_transcribe_model: str = "gemini-3.5-transcribe"
    gemini_temperature: float = 0.3
    gemini_max_output_tokens: int = 1024

    # Google embedding model (gemini-embedding-001)
    embedding_model: str = "gemini-embedding-001"

    # Google Cloud Speech-to-Text (for audio transcription)
    # Leave empty to use the AI Studio key-based REST approach instead
    google_cloud_project: str = ""
    google_application_credentials: str = ""  # path to service-account JSON

    # ── RAG / Vector store ────────────────────────────────────────────────────
    rag_top_k: int = 4                   # number of chunks to retrieve
    rag_score_threshold: float = 0.5     # minimum cosine similarity score
    rag_chunk_size: int = 800            # characters per chunk
    rag_chunk_overlap: int = 150         # overlap between adjacent chunks

    # ── Properties ───────────────────────────────────────────────────────────
    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",")]


@lru_cache
def get_settings() -> Settings:
    return Settings()
