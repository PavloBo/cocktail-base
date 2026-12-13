"""Стенд для Playwright E2E: свой бэкенд на отдельной базе.

Каждый запуск пересоздаёт базу `drink_e2e` (рядом с рабочей, те же учётные данные
из `.env`), накатывает миграции и сид, создаёт администратора и поднимает uvicorn.
Рабочая база `drink` и тестовая `drink_test` не трогаются.

Параметры — переменные окружения (их задаёт `frontend/playwright.config.ts`):
- `E2E_PORT` — порт бэкенда (по умолчанию 8001);
- `E2E_FRONTEND_URL` — адрес фронтенда стенда (ссылки в письмах);
- `E2E_ADMIN_EMAIL`, `E2E_ADMIN_PASSWORD` — администратор стенда; пароль
  случайный на каждый запуск и нигде не сохраняется.
"""

import os
import secrets
from datetime import UTC, datetime
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import create_db_engine, create_session_factory
from app.models import User
from app.seed import seed

BACKEND = Path(__file__).resolve().parents[1]
DATABASE = "drink_e2e"


def recreate_database() -> str:
    base = make_url(get_settings().database_url)
    server = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {DATABASE}"))
    server.dispose()
    return base.set(database=DATABASE).render_as_string(hide_password=False)


def prepare() -> None:
    os.environ["DATABASE_URL"] = recreate_database()
    os.environ["FRONTEND_URL"] = os.environ.get("E2E_FRONTEND_URL", "http://localhost:5174")
    os.environ["CORS_ORIGINS"] = os.environ["FRONTEND_URL"]
    os.environ["GEOIP_DB_PATH"] = ""
    os.environ["DEEPL_API_KEY"] = ""
    os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)  # свой на каждый запуск стенда
    # Из `.env` стенду нужны только учётные данные PostgreSQL. Всё, что влияет на
    # поведение, задаётся явно: письма — только в MailHog (даже если в `.env`
    # настоящий SMTP), обычные cookie, X-Forwarded-For — от loopback (фикстура
    # даёт каждому сценарию свой адрес), Google-вход выключен.
    os.environ.update(
        {
            "ENVIRONMENT": "local",
            "SMTP_HOST": "localhost",
            "SMTP_PORT": "1025",
            "COOKIE_SECURE": "false",
            "TRUSTED_PROXIES": "127.0.0.1,::1",
            "GOOGLE_CLIENT_ID": "",
            "GOOGLE_CLIENT_SECRET": "",
        }
    )
    get_settings.cache_clear()

    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")

    engine = create_db_engine(get_settings())
    with create_session_factory(engine)() as session:
        seed(session)
        email = os.environ.get("E2E_ADMIN_EMAIL")
        password = os.environ.get("E2E_ADMIN_PASSWORD")
        if email and password:
            session.add(
                User(
                    email=email,
                    password_hash=hash_password(password),
                    role="admin",
                    email_verified_at=datetime.now(UTC),
                )
            )
        session.commit()
    engine.dispose()


def main() -> None:
    os.chdir(BACKEND)
    prepare()
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host="127.0.0.1",
        port=int(os.environ.get("E2E_PORT", "8001")),
        log_level="warning",
    )


if __name__ == "__main__":
    main()
