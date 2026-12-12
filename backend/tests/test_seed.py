from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.core.constants import LOCALES
from app.models import Cocktail, CocktailIngredient, Ingredient
from app.seed import seed
from app.seed_data import COCKTAILS, INGREDIENTS


def test_seed_is_idempotent(db: Session) -> None:
    first = seed(db)
    db.expunge_all()  # второй прогон читает всё из БД, а не из identity map
    second = seed(db)
    assert first == second
    assert first["cocktails"] == len(COCKTAILS) == 10
    assert first["ingredients"] == len(INGREDIENTS) == 30
    assert first["categories"] == 8
    assert first["substitutions"] == 5


def recipe(db: Session, slug: str) -> list[str]:
    stmt = (
        select(Ingredient.slug)
        .join(CocktailIngredient, CocktailIngredient.ingredient_id == Ingredient.id)
        .join(Cocktail, Cocktail.id == CocktailIngredient.cocktail_id)
        .where(Cocktail.slug == slug)
        .order_by(CocktailIngredient.sort_order)
    )
    return list(db.scalars(stmt))


def test_seed_restores_recipe_changed_in_db(db: Session) -> None:
    seed(db)
    db.commit()
    expected = recipe(db, "mojito")
    mojito_id = db.scalar(select(Cocktail.id).where(Cocktail.slug == "mojito"))
    ids = dict(db.execute(select(Ingredient.slug, Ingredient.id)).all())

    # Кто-то удалил строку рецепта и добавил лишнюю — в обход ORM.
    db.execute(
        delete(CocktailIngredient).where(
            CocktailIngredient.cocktail_id == mojito_id,
            CocktailIngredient.ingredient_id == ids["mint"],
        )
    )
    db.execute(
        insert(CocktailIngredient).values(
            cocktail_id=mojito_id, ingredient_id=ids["cola"], sort_order=99
        )
    )
    db.expunge_all()
    assert "mint" not in recipe(db, "mojito")

    seed(db)
    db.expunge_all()
    assert recipe(db, "mojito") == expected
    assert "cola" not in expected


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
