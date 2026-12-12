from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text

from app.core.config import Settings
from app.db.base import Base
from tests.conftest import alembic_config

EXPECTED_TABLES = {
    "users",
    "oauth_accounts",
    "ingredient_categories",
    "ingredient_category_translations",
    "ingredients",
    "ingredient_translations",
    "substitutions",
    "tags",
    "tag_translations",
    "cocktails",
    "cocktail_translations",
    "cocktail_ingredients",
    "cocktail_tags",
    "user_bar",
    "favorites",
    "ratings_notes",
    "shopping_list_items",
}


def test_all_tables_created(migrated_engine: Engine) -> None:
    tables = set(inspect(migrated_engine).get_table_names()) - {"alembic_version"}
    assert tables == EXPECTED_TABLES


def test_models_match_migrations(migrated_engine: Engine) -> None:
    """Модели и миграции не разошлись (аналог `alembic check`)."""
    with migrated_engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert diff == []


def test_pg_trgm_enabled(migrated_engine: Engine) -> None:
    with migrated_engine.connect() as connection:
        installed = connection.scalar(
            text("SELECT count(*) FROM pg_extension WHERE extname = 'pg_trgm'")
        )
    assert installed == 1


def test_downgrade_and_upgrade_again(migrated_engine: Engine, settings: Settings) -> None:
    config = alembic_config(settings.database_url)

    command.downgrade(config, "base")
    assert set(inspect(migrated_engine).get_table_names()) <= {"alembic_version"}

    command.upgrade(config, "head")
    tables = set(inspect(migrated_engine).get_table_names()) - {"alembic_version"}
    assert tables == EXPECTED_TABLES
