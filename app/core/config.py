# This file manages the application configuration.
# It loads settings such as the app name, environment,
# and Gemini API key from the .env file.

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    app_name: str = "CodeLens AI"

    environment: str = "development"

    gemini_api_key: str

    gemini_model: str = "gemini-3.8-flash"

    gemini_fallback_model: str | None = "gemini-3.5-flash-lite"

    llm_timeout_ms: int = 30_000

    qdrant_url: str = "http://localhost:6333"

    qdrant_api_key: str | None = None

    max_repo_size_mb: int = 500

    relevance_threshold: float = -1.8

    max_context_tokens: int = 3000

    cors_origins: str = "http://localhost:8080"

    max_pipeline_cache_size: int = 32

    max_upload_files: int = 200

    max_upload_total_bytes: int = 10 * 1024 * 1024

    rate_limit_per_minute: int = 30

    preload_models: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


settings = Settings()