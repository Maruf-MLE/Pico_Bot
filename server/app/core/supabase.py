from supabase import create_client, Client
from functools import lru_cache

from app.core.config import get_settings


@lru_cache
def get_supabase() -> Client:
    """
    Returns a cached Supabase client using the service role key.
    Use the anon key if you only need public/RLS-restricted access.
    """
    settings = get_settings()
    return create_client(
        settings.supabase_url,
        settings.supabase_service_role_key,
    )
