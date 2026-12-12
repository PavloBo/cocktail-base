import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://drink:drink@localhost:5432/drink_test"


@pytest.fixture(scope="session")
def settings() -> Settings:
    """Настройки для тестов: без чтения .env, база — отдельная drink_test."""
    return Settings(
        _env_file=None,
        environment="test",
        database_url=os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL),
        cors_origins=["http://localhost:5173"],
    )


def alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture(scope="session")
def migrated_engine(settings: Settings) -> Iterator[Engine]:
    """Тестовая БД со схемой, собранной миграциями с нуля (а не create_all):
    так тесты заодно проверяют сами миграции."""
    config = alembic_config(settings.database_url)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    engine = create_engine(settings.database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def db(migrated_engine: Engine) -> Iterator[Session]:
    """Сессия в транзакции, которая откатывается после теста.

    commit() внутри кода фиксирует только SAVEPOINT, поэтому тесты не влияют друг на друга.
    """
    with migrated_engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """Клиент API без базы данных (для эндпоинтов, которым БД не нужна)."""
    # Контекстный менеджер запускает lifespan приложения (startup/shutdown).
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def db_client(settings: Settings, db: Session) -> Iterator[TestClient]:
    """Клиент API, у которого get_db отдаёт тестовую сессию с откатом."""
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
