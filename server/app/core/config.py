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
    gemini_max_output_tokens: int = 8192  # Increased for very long responses (200-line poems, long stories, etc.)

    # Google embedding model (gemini-embedding-001)
    embedding_model: str = "gemini-embedding-001"

    # ── Speech-to-Text Service Selection ──────────────────────────────────────
    # Controls which STT service to use for transcription
    # Options:
    #   - "auto": Try Deepgram first, fallback to Gemini (default)
    #   - "deepgram": Only use Deepgram (fails if API key missing)
    #   - "assemblyai": Only use AssemblyAI (fails if API key missing)
    #   - "gemini": Only use Gemini (never try Deepgram/AssemblyAI)
    stt_service: str = "auto"

    # ── Deepgram Speech-to-Text (Primary - Real-time WebSocket Streaming) ─────
    # Free tier: $200 credit (~40,000+ minutes) - NO CREDIT CARD REQUIRED
    # Signup: https://console.deepgram.com/signup
    # Features:
    #   • TRUE WebSocket streaming (~300ms latency!)
    #   • 60+ languages supported
    #   • Nova-3 model (fastest & most accurate)
    #   • Perfect for voice bots and real-time apps
    # 
    # Note: Does NOT support Bengali (bn-BD)
    #       For Bengali, the system automatically falls back to Gemini
    deepgram_api_key: str = ""

    # ── AssemblyAI Speech-to-Text (Alternative transcription service) ─────────
    # Free tier: $50 credit (~700 hours) - NO CREDIT CARD REQUIRED
    # Signup: https://www.assemblyai.com/dashboard/signup
    # Note: Real-time streaming designed for live microphone, not pre-recorded
    assemblyai_api_key: str = ""

    # ── Google Cloud Speech-to-Text V2 (Optional - for Bengali support) ──────
    # Only needed if you want Google Cloud Speech instead of AssemblyAI fallback
    # Get these from: https://console.cloud.google.com/
    # 1. Create/select a project
    # 2. Enable Speech-to-Text API
    # 3. Create a service account with "Speech-to-Text User" role
    # 4. Download JSON key and set path in GOOGLE_APPLICATION_CREDENTIALS
    google_cloud_project: str = ""  # Your GCP project ID (optional)
    google_application_credentials: str = ""  # path to service-account JSON (optional)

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
