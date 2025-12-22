from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database
    postgres_db: str = "news"
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # NER inference (optional)
    # - disabled: always return 503 for NER
    # - mock: return empty entities
    # - hf: try to load HuggingFace pipeline from model_path
    model_backend: str = "disabled"
    model_path: str = "models/xlm-roberta-ner/checkpoint-582"


def get_settings() -> Settings:
    return Settings()

