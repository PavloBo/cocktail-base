import ipaddress
import json
import logging
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# .env лежит в корне репозитория (на уровень выше backend/)
ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"

MIN_SECRET_LENGTH = 32
WEAK_SECRETS = {"", "change-me", "changeme", "secret"}

logger = logging.getLogger("app.config")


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
    # Прокси, которым верим в X-Forwarded-For (адрес клиента для лимитов попыток).
    # Иначе за прокси (Vite в dev, nginx/Caddy после деплоя) у всех один адрес и
    # лимит — общий на всех. От остальных X-Forwarded-For игнорируется: его
    # подделывает клиент. Loopback безопасен и без прокси: снаружи с него не придут.
    trusted_proxies: Annotated[list[str], NoDecode] = ["127.0.0.1", "::1"]

    # Подпись JWT (сессии, письма, вход через Google). В production обязателен:
    # не короче 32 символов и не значение-заглушка. Локально и в тестах слабый или
    # пустой секрет заменяется случайным на время процесса (сессии сбросятся
    # при перезапуске) — с предупреждением в логе.
    jwt_secret: SecretStr = SecretStr("")
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    # Куда ведут ссылки из писем и редиректы после входа через Google.
    frontend_url: str = "http://localhost:5173"
    # Фото, загруженные в админке; отдаются по /media/<имя>.
    media_dir: Path = Path(__file__).resolve().parents[2] / "media"
    # Secure у cookie. По умолчанию — только в production (локально http).
    cookie_secure: bool | None = None

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    mail_from: str = "Drink <no-reply@drink.local>"

    # Машинные черновики переводов RU/UK (этап 11): ключ DeepL API. Ключ бесплатного
    # тарифа кончается на «:fx» — тогда запросы идут на api-free.deepl.com.
    deepl_api_key: SecretStr = SecretStr("")

    # Статистика (этап 12): путь к офлайн-базе DB-IP Lite «IP to Country» (MMDB).
    # Пусто — страна посетителя не определяется.
    geoip_db_path: str = ""

    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")

    @property
    def secure_cookies(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.environment == "production"

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret.get_secret_value())

    @property
    def google_redirect_uri(self) -> str:
        # Через прокси фронтенда: cookie ставятся на тот же origin, что и сайт.
        return f"{self.frontend_url}/api/v1/auth/google/callback"

    @model_validator(mode="after")
    def check_jwt_secret(self) -> "Settings":
        secret = self.jwt_secret.get_secret_value()
        if secret.lower() not in WEAK_SECRETS and len(secret) >= MIN_SECRET_LENGTH:
            return self
        if self.environment == "production":
            raise ValueError(
                f"JWT_SECRET must be at least {MIN_SECRET_LENGTH} characters and not a placeholder"
            )
        if self.environment == "local":
            logger.warning(
                "JWT_SECRET is weak or empty: using a random one for this process. "
                "Sessions reset on restart. Set JWT_SECRET in .env."
            )
        self.jwt_secret = SecretStr(secrets.token_urlsafe(48))
        return self

    @field_validator("frontend_url")
    @classmethod
    def validate_frontend_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")) or value.endswith("/"):
            raise ValueError("FRONTEND_URL must be an http(s) origin without a trailing '/'")
        return value

    @field_validator("cors_origins", "trusted_proxies", mode="before")
    @classmethod
    def parse_list(cls, value: Any) -> Any:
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

    @field_validator("trusted_proxies")
    @classmethod
    def validate_trusted_proxies(cls, value: list[str]) -> list[str]:
        for address in value:
            ipaddress.ip_address(address)  # ValueError на не-IP (подсети не поддерживаем)
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
