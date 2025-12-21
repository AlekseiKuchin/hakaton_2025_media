from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Database
    postgres_db: str = "news"
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    model_backend: str = "hf"
    model_path: str = "gqpbar/az-ner-xlm-roberta"
    model_load_timeout_seconds: int = 12000


def get_settings() -> Settings:
    return Settings()

