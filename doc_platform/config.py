from functools import lru_cache
from dotenv import load_dotenv

load_dotenv(".env", override=False)
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    environment: str = "local"
    auth_mode: str = "jwt"
    database_url: str = "sqlite:///./data/platform.db"
    adk_database_url: str = "sqlite+aiosqlite:///./data/agent_sessions.db"
    object_dir: str = "./data/objects"
    model: str = "gemini-2.5-flash"
    jwt_issuer: str = ""
    jwt_audience: str = "document-platform"
    jwt_jwks_url: str = ""
    elasticsearch_url: str = ""
    clickhouse_url: str = ""
    redis_url: str = ""
    max_upload_bytes: int = 1048576
    max_model_calls: int = 12

@lru_cache
def settings():
    s = Settings()
    if s.auth_mode == "dev" and s.environment != "local":
        raise RuntimeError("Development authentication is local-only")
    return s
