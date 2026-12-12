import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# .env лежит в корне репозитория (на уровень выше backend/)
ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV, env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Drink API"
    environment: Literal["local", "test", "production"] = "local"
    database_url: str = "postgresql+psycopg://drink:drink@localhost:5432/drink"
    test_database_url: str = "postgresql+psycopg://drink:drink@localhost:5432/drink_test"
    # В dev запросы идут через прокси Vite (тот же origin), CORS нужен только
    # для прямых обращений к API с другого адреса. "*" запрещён: с credentials
    # это открыло бы API для любого сайта.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> Any:
        """Принимает JSON-список или строку через запятую."""
        if isinstance(value, str):
            value = value.strip()
            if value.startswith("["):
                return json.loads(value)
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: list[str]) -> list[str]:
        for origin in value:
            if origin == "*" or "*" in origin:
                raise ValueError("CORS origin '*' is not allowed together with credentials")
            if not origin.startswith(("http://", "https://")):
                raise ValueError(f"CORS origin must start with http:// or https://: {origin!r}")
            if origin.endswith("/"):
                raise ValueError(f"CORS origin must not end with '/': {origin!r}")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
