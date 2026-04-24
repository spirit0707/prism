from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://prism:prism@postgres:5432/prism"
    redis_url: str = "redis://redis:6379/0"

    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_model: str = "qwen3.5:9b"
    ollama_keep_alive: str = "24h"

    fetch_interval_minutes: int = 60
    worker_concurrency: int = 2

    backend_log_level: str = "info"


settings = Settings()
