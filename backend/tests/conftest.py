import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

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


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    # Контекстный менеджер запускает lifespan приложения (startup/shutdown).
    with TestClient(create_app(settings)) as test_client:
        yield test_client
