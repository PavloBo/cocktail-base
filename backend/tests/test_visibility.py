import pytest
from sqlalchemy import Select
from sqlalchemy.orm import Session

from app.models import Cocktail, Ingredient
from app.models.visibility import select_public, select_visible
from tests.conftest import PrivateCatalog, ensure_test_database


def slugs(db: Session, stmt: Select) -> set[str]:
    return {row.slug for row in db.scalars(stmt)}


def test_public_selects_exclude_private_rows(db: Session, private_catalog: PrivateCatalog) -> None:
    assert slugs(db, select_public(Cocktail)) == {"public-daiquiri"}
    assert slugs(db, select_public(Ingredient)) == {"public-rum"}


def test_guest_sees_only_public(db: Session, private_catalog: PrivateCatalog) -> None:
    assert slugs(db, select_visible(Cocktail, None)) == {"public-daiquiri"}


def test_owner_sees_own_private_rows(db: Session, private_catalog: PrivateCatalog) -> None:
    owner_id = private_catalog.owner.id
    assert slugs(db, select_visible(Cocktail, owner_id)) == {
        "public-daiquiri",
        "secret-daiquiri--mine",
    }
    assert slugs(db, select_visible(Ingredient, owner_id)) == {"public-rum", "secret-syrup--mine"}


def test_other_user_does_not_see_private_rows(db: Session, private_catalog: PrivateCatalog) -> None:
    other_id = private_catalog.other_user.id
    assert slugs(db, select_visible(Cocktail, other_id)) == {"public-daiquiri"}
    assert slugs(db, select_visible(Ingredient, other_id)) == {"public-rum"}


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://drink:drink@localhost:5432/drink",
        "postgresql+psycopg://drink:drink@localhost:5432/drink_test_copy",
        "postgresql+psycopg://drink:drink@localhost:5432/",
    ],
)
def test_tests_refuse_non_test_database(url: str) -> None:
    with pytest.raises(RuntimeError, match="must end with '_test'"):
        ensure_test_database(url)


def test_test_database_name_accepted() -> None:
    ensure_test_database("postgresql+psycopg://drink:drink@localhost:5432/drink_test")
