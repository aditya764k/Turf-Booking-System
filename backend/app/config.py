from pydantic_settings import BaseSettings
from functools import lru_cache 

class Settings(BaseSettings):

    supabase_url : str
    supabase_anon_key : str
    supabase_service_role_key : str
    supabase_jwt_secret : str

    app_env : str = "development"
    app_name : str = "TurfApp"

    class Config:
        env_file = ".env"
        case_sensitive = False



@lru_cache()
def get_settings() -> Settings:

    return Settings()
