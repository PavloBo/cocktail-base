"""Минимальные фабрики тестовых данных."""

from sqlalchemy.orm import Session

from app.models import (
    Cocktail,
    CocktailIngredient,
    CocktailTranslation,
    Ingredient,
    IngredientTranslation,
    User,
)


def make_ingredient(
    db: Session, slug: str, *, is_alcoholic: bool = False, owner: User | None = None
) -> Ingredient:
    ingredient = Ingredient(
        slug=slug, is_alcoholic=is_alcoholic, owner_id=owner.id if owner else None
    )
    ingredient.translations["en"] = IngredientTranslation(locale="en", name=slug.title())
    db.add(ingredient)
    db.flush()
    return ingredient


def make_cocktail(
    db: Session, slug: str, ingredients: list[Ingredient], *, owner: User | None = None
) -> Cocktail:
    cocktail = Cocktail(slug=slug, owner_id=owner.id if owner else None)
    cocktail.translations["en"] = CocktailTranslation(
        locale="en", name=slug.title(), instructions=["Mix."]
    )
    cocktail.ingredients = [
        CocktailIngredient(ingredient=ingredient, sort_order=order)
        for order, ingredient in enumerate(ingredients)
    ]
    db.add(cocktail)
    db.flush()
    return cocktail


def make_user(db: Session, email: str = "user@example.com") -> User:
    user = User(email=email)
    db.add(user)
    db.flush()
    return user
