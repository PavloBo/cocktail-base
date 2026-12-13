"""Свои рецепты и свои ингредиенты (SPEC §4.8).

Это обычные коктейли и ингредиенты с owner_id: карточка, избранное, оценки, бар,
список покупок и подбор работают с ними как с публичными, но видит их только
владелец (`visible_to`). Здесь — создание, правка и удаление. Записи ищутся по id и
только среди своих: чужое для API просто «не найдено».
"""

from collections.abc import Sequence

from sqlalchemy import ScalarSelect, func, select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Cocktail,
    CocktailIngredient,
    CocktailTranslation,
    Ingredient,
    IngredientCategory,
    IngredientTranslation,
    User,
)
from app.schemas.catalog import Named
from app.schemas.recipes import (
    MAX_OWN_INGREDIENTS,
    MAX_RECIPES,
    OwnIngredientIn,
    OwnIngredientOut,
    RecipeIn,
    RecipeItem,
    RecipeLineOut,
    RecipeOut,
)
from app.services.catalog import (
    AgeGateRequired,
    NotFound,
    cocktail_list_options,
    cocktail_summary,
    ingredient_ref,
    named,
    to_float,
    visible_ingredient,
)
from app.services.personal import LimitReached, lock_user
from app.services.slugs import private_slug


class UnknownReference(Exception):
    """Ингредиент рецепта или категория не найдены среди видимых (API отвечает 422)."""

    def __init__(self, code: str, values: Sequence[str]) -> None:
        super().__init__(code)
        self.code = code
        self.values = list(values)


class IngredientInUse(Exception):
    """Свой ингредиент нельзя удалить, пока он в своих рецептах (API отвечает 409)."""


# --- Рецепты ------------------------------------------------------------------


def _own_recipe(db: Session, user: User, recipe_id: int) -> Cocktail:
    cocktail = db.scalar(
        select(Cocktail)
        .where(Cocktail.id == recipe_id, Cocktail.owner_id == user.id)
        .options(
            selectinload(Cocktail.translations),
            selectinload(Cocktail.ingredients)
            .selectinload(CocktailIngredient.ingredient)
            .selectinload(Ingredient.translations),
        )
    )
    if cocktail is None:
        raise NotFound
    return cocktail


def recipe_out(cocktail: Cocktail, locale: str) -> RecipeOut:
    # Рецепт написан на одном языке — его и отдаём.
    translation = next(iter(cocktail.translations.values()))
    return RecipeOut(
        id=cocktail.id,
        slug=cocktail.slug,
        locale=translation.locale,
        name=translation.name,
        description=translation.description,
        instructions=list(translation.instructions),
        glass=cocktail.glass,
        method=cocktail.method,
        difficulty=cocktail.difficulty,
        is_alcoholic=cocktail.is_alcoholic,
        ingredients=[
            RecipeLineOut(
                ingredient=ingredient_ref(link.ingredient, locale),
                amount=to_float(link.amount),
                unit=link.unit,
                is_optional=link.is_optional,
            )
            for link in cocktail.ingredients
        ],
    )


def list_recipes(
    db: Session, user: User, *, locale: str, include_alcoholic: bool
) -> tuple[list[RecipeItem], int]:
    """Свои рецепты, новые сверху: (рецепты, скрыто алкогольных без 18+)."""
    cocktails = db.scalars(
        select(Cocktail)
        .where(Cocktail.owner_id == user.id)
        .options(*cocktail_list_options())
        .order_by(Cocktail.created_at.desc(), Cocktail.id.desc())
    ).all()
    visible = [c for c in cocktails if include_alcoholic or not c.is_alcoholic]
    items = [RecipeItem(**cocktail_summary(c, locale).model_dump(), id=c.id) for c in visible]
    return items, len(cocktails) - len(visible)


def _gated_recipe(db: Session, user: User, recipe_id: int, include_alcoholic: bool) -> Cocktail:
    """Свой рецепт; гейт 18+ действует и на свои записи, как в карточке."""
    cocktail = _own_recipe(db, user, recipe_id)
    if cocktail.is_alcoholic and not include_alcoholic:
        raise AgeGateRequired
    return cocktail


def get_recipe(
    db: Session, user: User, recipe_id: int, *, locale: str, include_alcoholic: bool
) -> RecipeOut:
    return recipe_out(_gated_recipe(db, user, recipe_id, include_alcoholic), locale)


def _apply_recipe(
    db: Session, user: User, cocktail: Cocktail, body: RecipeIn, include_alcoholic: bool
) -> None:
    slugs = [line.ingredient for line in body.ingredients]
    # Без 18+ алкогольные ингредиенты (и свои тоже) не видны — значит, и не выбрать.
    ingredients = {
        ingredient.slug: ingredient
        for ingredient in db.scalars(
            select(Ingredient).where(
                Ingredient.slug.in_(slugs), visible_ingredient(include_alcoholic, user.id)
            )
        )
    }
    unknown = [slug for slug in slugs if slug not in ingredients]
    if unknown:
        raise UnknownReference("unknown_ingredient", unknown)

    cocktail.glass = body.glass
    cocktail.method = body.method
    cocktail.difficulty = body.difficulty

    # Одна строка перевода — на языке рецепта. Тот же язык правим на месте: замена
    # строки с тем же ключом (cocktail_id, locale) столкнулась бы при flush.
    for locale in list(cocktail.translations):
        if locale != body.locale:
            del cocktail.translations[locale]
    translation = cocktail.translations.get(body.locale)
    if translation is None:
        translation = CocktailTranslation(locale=body.locale)
        cocktail.translations[body.locale] = translation
    translation.name = body.name
    translation.description = body.description or None
    translation.instructions = list(body.instructions)
    translation.is_reviewed = True  # написан автором, машинного перевода нет

    # Строки рецепта — так же: оставшиеся ингредиенты правим, лишние убираем.
    existing = {link.ingredient_id: link for link in cocktail.ingredients}
    lines = []
    for order, line in enumerate(body.ingredients):
        ingredient = ingredients[line.ingredient]
        link = existing.get(ingredient.id) or CocktailIngredient(ingredient=ingredient)
        link.amount = line.amount
        link.unit = line.unit
        link.amount_text = None
        link.is_optional = line.is_optional
        link.sort_order = order
        lines.append(link)
    cocktail.ingredients = lines


def create_recipe(
    db: Session, user: User, body: RecipeIn, *, locale: str, include_alcoholic: bool
) -> RecipeOut:
    lock_user(db, user)
    count = db.scalar(select(func.count()).where(Cocktail.owner_id == user.id)) or 0
    if count >= MAX_RECIPES:
        raise LimitReached("recipes_full")
    cocktail = Cocktail(owner_id=user.id, slug=private_slug(db, Cocktail, body.name, user.id))
    db.add(cocktail)
    _apply_recipe(db, user, cocktail, body, include_alcoholic)
    db.flush()  # триггер БД считает is_alcoholic
    return recipe_out(_own_recipe(db, user, cocktail.id), locale)


def update_recipe(
    db: Session,
    user: User,
    recipe_id: int,
    body: RecipeIn,
    *,
    locale: str,
    include_alcoholic: bool,
) -> RecipeOut:
    # Slug не меняется вместе с названием: ссылки на карточку остаются рабочими.
    # Под блокировкой: удаление своего ингредиента ждёт, пока рецепт с ним сохранится.
    lock_user(db, user)
    cocktail = _gated_recipe(db, user, recipe_id, include_alcoholic)
    _apply_recipe(db, user, cocktail, body, include_alcoholic)
    db.flush()
    db.expire(cocktail)
    return recipe_out(_own_recipe(db, user, recipe_id), locale)


def delete_recipe(db: Session, user: User, recipe_id: int) -> None:
    # Под блокировкой, как и сохранение: одновременные «сохранить» и «удалить»
    # идут по очереди, второй получает 404, а не ошибку БД.
    lock_user(db, user)
    # Избранное, оценка и строки рецепта уходят каскадом в БД.
    db.delete(_own_recipe(db, user, recipe_id))


# --- Свои ингредиенты ------------------------------------------------------------


def _recipe_count() -> ScalarSelect[int]:
    return (
        select(func.count())
        .select_from(CocktailIngredient)
        .where(CocktailIngredient.ingredient_id == Ingredient.id)
        .correlate(Ingredient)
        .scalar_subquery()
    )


def _own_ingredient(db: Session, user: User, ingredient_id: int) -> Ingredient:
    ingredient = db.scalar(
        select(Ingredient)
        .where(Ingredient.id == ingredient_id, Ingredient.owner_id == user.id)
        .options(
            selectinload(Ingredient.translations),
            selectinload(Ingredient.category).selectinload(IngredientCategory.translations),
        )
    )
    if ingredient is None:
        raise NotFound
    return ingredient


def ingredient_out(ingredient: Ingredient, recipe_count: int, locale: str) -> OwnIngredientOut:
    translation = next(iter(ingredient.translations.values()))
    category = None
    if ingredient.category is not None:
        name, is_fallback = named(
            ingredient.category.slug, ingredient.category.translations, locale
        )
        category = Named(slug=ingredient.category.slug, name=name, is_fallback=is_fallback)
    return OwnIngredientOut(
        **ingredient_ref(ingredient, locale).model_dump(),
        id=ingredient.id,
        locale=translation.locale,
        abv=to_float(ingredient.abv),
        category=category,
        recipe_count=recipe_count,
    )


def list_own_ingredients(
    db: Session, user: User, *, locale: str, include_alcoholic: bool
) -> list[OwnIngredientOut]:
    stmt = select(Ingredient, _recipe_count().label("recipe_count")).where(
        Ingredient.owner_id == user.id
    )
    if not include_alcoholic:
        stmt = stmt.where(~Ingredient.is_alcoholic)
    rows = db.execute(
        stmt.options(
            selectinload(Ingredient.translations),
            selectinload(Ingredient.category).selectinload(IngredientCategory.translations),
        )
    ).all()
    items = [ingredient_out(row[0], row.recipe_count, locale) for row in rows]
    return sorted(items, key=lambda item: item.name.casefold())


def _own_ingredient_out(
    db: Session, user: User, ingredient_id: int, locale: str
) -> OwnIngredientOut:
    ingredient = _own_ingredient(db, user, ingredient_id)
    count = db.scalar(select(func.count()).where(CocktailIngredient.ingredient_id == ingredient.id))
    return ingredient_out(ingredient, count or 0, locale)


def _apply_ingredient(db: Session, ingredient: Ingredient, body: OwnIngredientIn) -> None:
    category_id = None
    if body.category is not None:
        category_id = db.scalar(
            select(IngredientCategory.id).where(IngredientCategory.slug == body.category)
        )
        if category_id is None:
            raise UnknownReference("unknown_category", [body.category])
    ingredient.category_id = category_id
    ingredient.is_alcoholic = body.is_alcoholic
    ingredient.abv = body.abv if body.is_alcoholic else None  # type: ignore[assignment]
    for locale in list(ingredient.translations):
        if locale != body.locale:
            del ingredient.translations[locale]
    translation = ingredient.translations.get(body.locale)
    if translation is None:
        translation = IngredientTranslation(locale=body.locale)
        ingredient.translations[body.locale] = translation
    translation.name = body.name
    translation.is_reviewed = True


def create_ingredient(
    db: Session, user: User, body: OwnIngredientIn, *, locale: str, include_alcoholic: bool
) -> OwnIngredientOut:
    if body.is_alcoholic and not include_alcoholic:
        raise AgeGateRequired
    lock_user(db, user)
    count = db.scalar(select(func.count()).where(Ingredient.owner_id == user.id)) or 0
    if count >= MAX_OWN_INGREDIENTS:
        raise LimitReached("ingredients_full")
    ingredient = Ingredient(owner_id=user.id, slug=private_slug(db, Ingredient, body.name, user.id))
    db.add(ingredient)
    _apply_ingredient(db, ingredient, body)
    db.flush()
    return _own_ingredient_out(db, user, ingredient.id, locale)


def update_ingredient(
    db: Session,
    user: User,
    ingredient_id: int,
    body: OwnIngredientIn,
    *,
    locale: str,
    include_alcoholic: bool,
) -> OwnIngredientOut:
    # Под блокировкой: правка не столкнётся с удалением или другой правкой.
    lock_user(db, user)
    ingredient = _own_ingredient(db, user, ingredient_id)
    if (ingredient.is_alcoholic or body.is_alcoholic) and not include_alcoholic:
        raise AgeGateRequired
    _apply_ingredient(db, ingredient, body)
    db.flush()  # триггер БД пересчитает is_alcoholic рецептов с ним
    db.expire_all()
    return _own_ingredient_out(db, user, ingredient_id, locale)


def delete_ingredient(db: Session, user: User, ingredient_id: int) -> None:
    lock_user(db, user)  # рецепты пишутся под той же блокировкой — проверка «не занят» верна
    ingredient = _own_ingredient(db, user, ingredient_id)
    used = db.scalar(select(func.count()).where(CocktailIngredient.ingredient_id == ingredient.id))
    if used:
        raise IngredientInUse
    # Из бара и списка покупок он уходит каскадом в БД.
    db.delete(ingredient)
