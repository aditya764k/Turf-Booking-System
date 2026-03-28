from supabase import create_client, Client
from app.config import get_settings
from functools import lru_cache


@lru_cache()
def get_supabase() -> Client:
    """
    The ANON client — used for operations where the user's own JWT
    provides the auth context. RLS policies apply normally.
    Use this for most operations.
    """
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_anon_key)


@lru_cache()
def get_supabase_admin() -> Client:
    """
    The SERVICE ROLE client — bypasses ALL RLS policies.
    Use this ONLY for admin operations that need to cross tenant boundaries:
    - Onboarding a new tenant (creating their first owner user)
    - Internal analytics across all tenants
    - Scheduled jobs

    WARNING: Never expose this client to user-facing routes directly.
    If you use it in a route, make sure you manually enforce access control.
    """
    settings = get_settings()
    return create_client(
        settings.supabase_url,
        settings.supabase_service_role_key
    )