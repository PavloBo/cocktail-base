"""Загрузка стартовых данных: python -m app.seed

Демо-данные для разработки. Идемпотентно: записи ищутся по slug и обновляются,
повторный запуск не создаёт дублей. Затрагивает только публичные записи (owner_id IS NULL).

Записи, которые принадлежат импорту (есть external_id — например, импорт TheCocktailDB
привязал к ним свой ID), сид не перезаписывает: только добавляет недостающие переводы.
"""

from collections.abc import Callable, Mapping
from typing import Any

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    Cocktail,
    CocktailIngredient,
    CocktailTranslation,
    Ingredient,
    IngredientCategory,
    IngredientCategoryTranslation,
    IngredientTranslation,
    Substitution,
    Tag,
    TagTranslation,
)
from app.models.visibility import is_public
from app.seed_data import CATEGORIES, COCKTAILS, INGREDIENTS, SUBSTITUTIONS, TAGS

COUNTED_MODELS = {
    "categories": IngredientCategory,
    "ingredients": Ingredient,
    "tags": Tag,
    "cocktails": Cocktail,
    "cocktail_ingredients": CocktailIngredient,
    "substitutions": Substitution,
}


def add_missing_translations(
    translations: dict[str, Any],
    factory: Callable[..., Any],
    values_by_locale: Mapping[str, Mapping[str, Any]],
) -> None:
    """Добавляет переводы только для языков, которых ещё нет; существующие не трогает."""
    for locale, values in values_by_locale.items():
        if locale not in translations:
            translations[locale] = factory(locale=locale, **values)


def upsert_translations(
    translations: dict[str, Any],
    factory: Callable[..., Any],
    values_by_locale: Mapping[str, Mapping[str, Any]],
) -> None:
    """Создаёт или обновляет переводы в словаре obj.translations (ключ — locale)."""
    for locale, values in values_by_locale.items():
        translation = translations.get(locale)
        if translation is None:
            translations[locale] = factory(locale=locale, **values)
        else:
            for key, value in values.items():
                setattr(translation, key, value)


def get_public_by_slug[T](session: Session, model: type[T], slug: str) -> T | None:
    stmt = select(model).where(model.slug == slug)  # type: ignore[attr-defined]
    if model in (Cocktail, Ingredient):
        stmt = stmt.where(is_public(model))  # type: ignore[arg-type]
    return session.scalar(stmt)


def seed(session: Session) -> dict[str, int]:
    categories: dict[str, IngredientCategory] = {}
    for item in CATEGORIES:
        category = get_public_by_slug(session, IngredientCategory, item.slug)
        if category is None:
            category = IngredientCategory(slug=item.slug)
            session.add(category)
        category.sort_order = item.sort_order
        upsert_translations(
            category.translations,
            IngredientCategoryTranslation,
            {locale: {"name": name} for locale, name in item.names.items()},
        )
        categories[item.slug] = category

    ingredients: dict[str, Ingredient] = {}
    for item in INGREDIENTS:
        ingredient = get_public_by_slug(session, Ingredient, item.slug)
        names = {locale: {"name": name, "is_reviewed": True} for locale, name in item.names.items()}
        if ingredient is not None and ingredient.external_id is not None:
            add_missing_translations(ingredient.translations, IngredientTranslation, names)
            ingredients[item.slug] = ingredient
            continue
        if ingredient is None:
            ingredient = Ingredient(slug=item.slug)
            session.add(ingredient)
        ingredient.category = categories[item.category]
        ingredient.is_alcoholic = item.is_alcoholic
        ingredient.abv = item.abv
        ingredient.is_basic = item.is_basic
        upsert_translations(ingredient.translations, IngredientTranslation, names)
        ingredients[item.slug] = ingredient

    tags: dict[str, Tag] = {}
    for item in TAGS:
        tag = get_public_by_slug(session, Tag, item.slug)
        if tag is None:
            tag = Tag(slug=item.slug)
            session.add(tag)
        tag.kind = item.kind
        upsert_translations(
            tag.translations,
            TagTranslation,
            {locale: {"name": name} for locale, name in item.names.items()},
        )
        tags[item.slug] = tag

    for item in COCKTAILS:
        cocktail = get_public_by_slug(session, Cocktail, item.slug)
        texts = {
            locale: {
                "name": item.names[locale],
                "description": item.descriptions[locale],
                "instructions": item.steps[locale],
                "is_reviewed": True,
            }
            for locale in item.names
        }
        if cocktail is not None and cocktail.external_id is not None:
            add_missing_translations(cocktail.translations, CocktailTranslation, texts)
            continue
        if cocktail is None:
            cocktail = Cocktail(slug=item.slug)
            session.add(cocktail)
        cocktail.glass = item.glass
        cocktail.method = item.method
        cocktail.difficulty = item.difficulty
        cocktail.abv_estimate = item.abv_estimate
        cocktail.popularity = item.popularity
        cocktail.tags = [tags[slug] for slug in item.tags]
        upsert_translations(cocktail.translations, CocktailTranslation, texts)
        # Строки рецепта обновляются на месте: удалить и вставить заново с тем же
        # первичным ключом в одном flush нельзя (вставки идут раньше удалений).
        existing = {link.ingredient.slug: link for link in cocktail.ingredients}
        new_links = []
        for order, line in enumerate(item.lines):
            link = existing.pop(line.ingredient, None) or CocktailIngredient(
                ingredient=ingredients[line.ingredient]
            )
            link.amount = line.amount
            link.unit = line.unit
            link.amount_text = line.amount_text
            link.is_optional = line.is_optional
            link.sort_order = order
            new_links.append(link)
        cocktail.ingredients = new_links

    session.flush()
    for item in SUBSTITUTIONS:
        key = (ingredients[item.ingredient].id, ingredients[item.substitute].id)
        substitution = session.get(Substitution, key)
        if substitution is None:
            substitution = Substitution(ingredient_id=key[0], substitute_id=key[1])
            session.add(substitution)
        substitution.notes = dict(item.notes)

    session.flush()
    return {
        name: session.scalar(select(func.count()).select_from(model)) or 0
        for name, model in COUNTED_MODELS.items()
    }


def main() -> None:
    engine = create_engine(get_settings().database_url)
    try:
        with Session(engine) as session:
            counts = seed(session)
            session.commit()
    finally:
        engine.dispose()
    print("Seed complete:", ", ".join(f"{name}={count}" for name, count in counts.items()))


if __name__ == "__main__":
    main()
