from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, make_url
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app
from app.models import Cocktail, Ingredient, User
from tests.factories import make_cocktail, make_ingredient, make_user

BACKEND_DIR = Path(__file__).resolve().parents[1]


def ensure_test_database(database_url: str) -> None:
    """Тесты пересоздают схему (downgrade base), поэтому работают только с базой *_test."""
    name = make_url(database_url).database or ""
    if not name.endswith("_test"):
        raise RuntimeError(
            f"Refusing to run tests against database {name!r}: its name must end with '_test'. "
            "Set TEST_DATABASE_URL to a dedicated test database."
        )


@pytest.fixture(scope="session")
def settings() -> Settings:
    """Настройки для тестов: без чтения .env; база — test_database_url
    (по умолчанию drink_test, переопределяется переменной TEST_DATABASE_URL)."""
    base = Settings(_env_file=None)
    ensure_test_database(base.test_database_url)
    return Settings(
        _env_file=None,
        environment="test",
        database_url=base.test_database_url,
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
    ensure_test_database(settings.database_url)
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


@dataclass
class PrivateCatalog:
    """Приватные записи пользователя рядом с публичными — для проверки, что они не утекают."""

    owner: User
    other_user: User
    public_ingredient: Ingredient
    public_cocktail: Cocktail
    private_ingredient: Ingredient
    private_cocktail: Cocktail


@pytest.fixture
def private_catalog(db: Session) -> PrivateCatalog:
    """Публичный и приватный коктейль/ингредиент. Тесты публичного API (этап 2+) должны
    использовать эту фикстуру и проверять, что приватные записи не попадают в выдачу."""
    owner = make_user(db, "owner@example.com")
    other = make_user(db, "other@example.com")
    public_ingredient = make_ingredient(db, "public-rum", is_alcoholic=True)
    private_ingredient = make_ingredient(db, "secret-syrup--mine", owner=owner)
    return PrivateCatalog(
        owner=owner,
        other_user=other,
        public_ingredient=public_ingredient,
        public_cocktail=make_cocktail(db, "public-daiquiri", [public_ingredient]),
        private_ingredient=private_ingredient,
        private_cocktail=make_cocktail(
            db, "secret-daiquiri--mine", [public_ingredient, private_ingredient], owner=owner
        ),
    )
