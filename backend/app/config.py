from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://prism:prism@postgres:5432/prism"
    redis_url: str = "redis://redis:6379/0"

    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_model: str = "qwen2.5:7b-instruct-q4_K_M"
    ollama_keep_alive: str = "24h"
    ollama_json_schema_format: bool = True

    fetch_interval_minutes: int = 60
    worker_concurrency: int = 2

    backend_log_level: str = "info"

    embedding_prewarm: bool = False


settings = Settings()
