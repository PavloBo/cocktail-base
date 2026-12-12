from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import LOCALES
from app.models import Cocktail, Ingredient
from app.seed import seed
from app.seed_data import COCKTAILS, INGREDIENTS


def test_seed_is_idempotent(db: Session) -> None:
    first = seed(db)
    second = seed(db)
    assert first == second
    assert first["cocktails"] == len(COCKTAILS) == 10
    assert first["ingredients"] == len(INGREDIENTS) == 30
    assert first["categories"] == 8
    assert first["substitutions"] == 5


def test_seed_data_is_complete(db: Session) -> None:
    seed(db)
    cocktails = db.scalars(select(Cocktail)).all()
    for cocktail in cocktails:
        assert set(cocktail.translations) == set(LOCALES), cocktail.slug
        for translation in cocktail.translations.values():
            assert translation.name and translation.description and translation.instructions
        assert cocktail.ingredients, cocktail.slug
    for ingredient in db.scalars(select(Ingredient)).all():
        assert set(ingredient.translations) == set(LOCALES), ingredient.slug
        assert ingredient.category is not None, ingredient.slug


def test_seed_alcoholic_flags(db: Session) -> None:
    seed(db)
    flags = {
        slug: value for slug, value in db.execute(select(Cocktail.slug, Cocktail.is_alcoholic))
    }
    assert flags["mojito"] is True
    assert flags["negroni"] is True
    assert flags["virgin-mojito"] is False
    assert flags["shirley-temple"] is False
    assert sum(not value for value in flags.values()) == 3


def test_seed_recipe_details(db: Session) -> None:
    seed(db)
    margarita = db.scalars(select(Cocktail).where(Cocktail.slug == "margarita")).one()
    salt = next(link for link in margarita.ingredients if link.ingredient.slug == "salt")
    assert salt.is_optional is True
    assert {tag.slug for tag in margarita.tags} == {"sour", "party", "classic"}
    assert margarita.translations["uk"].name == "Маргарита"
