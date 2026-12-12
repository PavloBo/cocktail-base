from decimal import Decimal

import pytest
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Cocktail,
    CocktailIngredient,
    CocktailTranslation,
    Favorite,
    IngredientTranslation,
    OAuthAccount,
    RatingNote,
    ShoppingListItem,
    Substitution,
    User,
    UserBarItem,
)
from tests.factories import make_cocktail, make_ingredient, make_user


def count(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


# --- Связи ------------------------------------------------------------------


def test_cocktail_relations_and_translations(db: Session) -> None:
    gin = make_ingredient(db, "gin", is_alcoholic=True)
    tonic = make_ingredient(db, "tonic")
    cocktail = make_cocktail(db, "gin-tonic", [gin, tonic])
    cocktail.translations["ru"] = CocktailTranslation(
        locale="ru", name="Джин-тоник", instructions=["Смешать."]
    )
    db.flush()
    db.expire_all()

    loaded = db.scalars(select(Cocktail).where(Cocktail.slug == "gin-tonic")).one()
    assert [link.ingredient.slug for link in loaded.ingredients] == ["gin", "tonic"]
    assert loaded.translations["ru"].name == "Джин-тоник"
    assert loaded.translations["en"].instructions == ["Mix."]
    assert [link.cocktail.slug for link in gin.cocktail_links] == ["gin-tonic"]


def test_substitution_links_two_ingredients(db: Session) -> None:
    lime = make_ingredient(db, "lime-juice")
    lemon = make_ingredient(db, "lemon-juice")
    db.add(Substitution(ingredient_id=lime.id, substitute_id=lemon.id, notes={"en": "Ok"}))
    db.flush()
    db.expire_all()

    assert [s.substitute.slug for s in lime.substitutions] == ["lemon-juice"]
    assert lime.substitutions[0].notes == {"en": "Ok"}


def test_substitution_cannot_point_to_itself(db: Session) -> None:
    lime = make_ingredient(db, "lime-juice")
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(Substitution(ingredient_id=lime.id, substitute_id=lime.id))
        db.flush()


# --- Уникальность и ограничения ----------------------------------------------


def test_translation_unique_per_entity_and_locale(db: Session) -> None:
    gin = make_ingredient(db, "gin")
    row = {"ingredient_id": gin.id, "locale": "ru", "name": "Джин"}
    db.execute(insert(IngredientTranslation).values(**row))
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(insert(IngredientTranslation).values(**row))


def test_translation_locale_is_restricted(db: Session) -> None:
    gin = make_ingredient(db, "gin")
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(
            insert(IngredientTranslation).values(ingredient_id=gin.id, locale="de", name="Gin")
        )


def test_public_slug_is_unique(db: Session) -> None:
    make_ingredient(db, "gin")
    with pytest.raises(IntegrityError), db.begin_nested():
        make_ingredient(db, "gin")


def test_private_slug_is_unique_per_owner_only(db: Session) -> None:
    alice = make_user(db, "alice@example.com")
    bob = make_user(db, "bob@example.com")
    make_ingredient(db, "gin")
    make_ingredient(db, "gin", owner=alice)
    make_ingredient(db, "gin", owner=bob)
    with pytest.raises(IntegrityError), db.begin_nested():
        make_ingredient(db, "gin", owner=alice)


def test_basic_ingredient_cannot_be_alcoholic(db: Session) -> None:
    with pytest.raises(IntegrityError), db.begin_nested():
        ingredient = make_ingredient(db, "ice", is_alcoholic=True)
        ingredient.is_basic = True
        db.flush()


def test_rating_range_and_rating_or_note(db: Session) -> None:
    user = make_user(db)
    cocktail = make_cocktail(db, "daiquiri", [make_ingredient(db, "rum", is_alcoholic=True)])
    db.add(RatingNote(user_id=user.id, cocktail_id=cocktail.id, rating=5))
    db.flush()
    for bad in ({"rating": 6}, {"rating": None, "note": None}):
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(insert(RatingNote).values(user_id=user.id, cocktail_id=cocktail.id, **bad))


def test_user_email_is_normalized_and_unique(db: Session) -> None:
    user = make_user(db, "  Alice@Example.COM ")
    assert user.email == "alice@example.com"
    assert user.role == "user"
    assert user.is_admin is False
    with pytest.raises(IntegrityError), db.begin_nested():
        make_user(db, "ALICE@example.com")


# --- Каскадное удаление -----------------------------------------------------


def test_deleting_cocktail_removes_translations_and_lines(db: Session) -> None:
    cocktail = make_cocktail(db, "mojito", [make_ingredient(db, "rum", is_alcoholic=True)])
    db.delete(cocktail)
    db.flush()
    assert count(db, CocktailTranslation) == 0
    assert count(db, CocktailIngredient) == 0


def test_ingredient_used_in_recipe_cannot_be_deleted(db: Session) -> None:
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    make_cocktail(db, "daiquiri", [rum])
    with pytest.raises(IntegrityError), db.begin_nested():
        db.delete(rum)
        db.flush()


def test_deleting_user_removes_personal_data(db: Session) -> None:
    user = make_user(db)
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    cocktail = make_cocktail(db, "daiquiri", [rum])
    private = make_cocktail(db, "my-daiquiri", [rum], owner=user)
    db.add_all(
        [
            OAuthAccount(user_id=user.id, provider="google", provider_user_id="123"),
            UserBarItem(user_id=user.id, ingredient_id=rum.id),
            Favorite(user_id=user.id, cocktail_id=cocktail.id),
            RatingNote(user_id=user.id, cocktail_id=cocktail.id, note="Nice"),
            ShoppingListItem(user_id=user.id, ingredient_id=rum.id, for_cocktail_ids=[cocktail.id]),
        ]
    )
    db.flush()
    private_id = private.id

    db.delete(user)
    db.flush()
    db.expire_all()

    for model in (OAuthAccount, UserBarItem, Favorite, RatingNote, ShoppingListItem):
        assert count(db, model) == 0, model.__name__
    assert db.get(Cocktail, private_id) is None
    assert db.get(Cocktail, cocktail.id) is not None
    assert count(db, User) == 0


# --- Автовычисление is_alcoholic ----------------------------------------------


def test_is_alcoholic_follows_ingredients(db: Session) -> None:
    lime = make_ingredient(db, "lime-juice")
    rum = make_ingredient(db, "rum", is_alcoholic=True)

    cocktail = make_cocktail(db, "lime-soda", [lime])
    assert cocktail.is_alcoholic is False

    cocktail.ingredients.append(CocktailIngredient(ingredient=rum, sort_order=1))
    db.flush()
    assert cocktail.is_alcoholic is True

    cocktail.ingredients = [link for link in cocktail.ingredients if link.ingredient is lime]
    db.flush()
    assert cocktail.is_alcoholic is False


def test_is_alcoholic_override_wins(db: Session) -> None:
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    cocktail = make_cocktail(db, "daiquiri", [rum])
    assert cocktail.is_alcoholic is True

    cocktail.is_alcoholic_override = False
    db.flush()
    assert cocktail.is_alcoholic is False

    cocktail.is_alcoholic_override = None
    db.flush()
    assert cocktail.is_alcoholic is True


def test_is_alcoholic_updates_when_ingredient_flag_changes(db: Session) -> None:
    bitters = make_ingredient(db, "bitters")
    cocktail = make_cocktail(db, "bitter-soda", [bitters])
    assert cocktail.is_alcoholic is False

    bitters.is_alcoholic = True
    bitters.abv = Decimal("44.7")
    db.flush()
    assert cocktail.is_alcoholic is True


def test_is_alcoholic_with_link_set_by_id(db: Session) -> None:
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    cocktail = make_cocktail(db, "empty", [])
    db.add(CocktailIngredient(cocktail_id=cocktail.id, ingredient_id=rum.id))
    db.flush()
    db.refresh(cocktail)
    cocktail.popularity = 1  # любое изменение запускает пересчёт
    db.flush()
    assert cocktail.is_alcoholic is True
