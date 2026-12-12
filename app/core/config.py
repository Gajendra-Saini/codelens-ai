# This file manages the application configuration.
# It loads settings such as the app name, environment,
# and Gemini API key from the .env file.

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    app_name: str = "CodeLens AI"

    environment: str = "development"

    gemini_api_key: str

    gemini_model: str = "gemini-3.8-flash"

    qdrant_url: str = "http://localhost:6333"

    qdrant_api_key: str | None = None

    max_repo_size_mb: int = 500

    relevance_threshold: float = -5.0

    max_context_tokens: int = 3000

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )


settings = Settings()