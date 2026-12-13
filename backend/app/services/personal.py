"""Личные данные вошедшего (SPEC §4.6–4.7, §4.9): бар, избранное, оценки и заметки,
список покупок.

Все запросы фильтруются по user_id текущего пользователя: чужие записи не видны и
не меняются — для API они просто «не найдены». Коктейли и ингредиенты — публичные
или свои приватные (`visible_to`).
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import any_, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.core.constants import MAX_BAR_SIZE
from app.models import (
    Cocktail,
    Favorite,
    Ingredient,
    IngredientCategory,
    RatingNote,
    ShoppingListItem,
    User,
    UserBarItem,
)
from app.models.visibility import visible_to
from app.schemas.catalog import CocktailSummary, Named
from app.schemas.personal import CocktailPersonal, RatingState, ShoppingItem, ShoppingList
from app.services.catalog import (
    AgeGateRequired,
    NotFound,
    cocktail_brief,
    cocktail_list_options,
    cocktail_summary,
    ingredient_ref,
    named,
)
from app.services.matching import missing_ingredients

# Сколько позиций может быть в списке покупок и сколько коктейлей помнит позиция.
MAX_SHOPPING_ITEMS = 200
MAX_COCKTAILS_PER_ITEM = 50


class LimitReached(Exception):
    """Бар или список покупок заполнен (API отвечает 409)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def lock_user(db: Session, user: User) -> None:
    """Изменения бара и списка покупок одного пользователя — по очереди: иначе два
    параллельных запроса вместе перешли бы лимит."""
    db.execute(select(User.id).where(User.id == user.id).with_for_update())


def visible_ingredient_id(db: Session, user: User, slug: str) -> int:
    ingredient_id = db.scalar(
        select(Ingredient.id).where(Ingredient.slug == slug, visible_to(Ingredient, user.id))
    )
    if ingredient_id is None:
        raise NotFound
    return ingredient_id


def visible_cocktail(
    db: Session, user: User, slug: str, *, include_alcoholic: bool = True
) -> Cocktail:
    """Коктейль, видимый пользователю. include_alcoholic=False — гейт 18+, как у
    карточки: алкогольный коктейль даёт AgeGateRequired (451)."""
    cocktail = db.scalar(
        select(Cocktail).where(Cocktail.slug == slug, visible_to(Cocktail, user.id))
    )
    if cocktail is None:
        raise NotFound
    if cocktail.is_alcoholic and not include_alcoholic:
        raise AgeGateRequired
    return cocktail


# --- Бар ----------------------------------------------------------------------


def bar_slugs(db: Session, user: User) -> list[str]:
    return list(
        db.scalars(
            select(Ingredient.slug)
            .join(UserBarItem, UserBarItem.ingredient_id == Ingredient.id)
            .where(UserBarItem.user_id == user.id)
            .order_by(UserBarItem.created_at, Ingredient.id)
        )
    )


def _visible_ids(db: Session, user: User, slugs: Sequence[str]) -> list[int]:
    """id видимых ингредиентов в порядке slug; неизвестные пропускаются."""
    found = dict(
        db.execute(
            select(Ingredient.slug, Ingredient.id).where(
                Ingredient.slug.in_(slugs), visible_to(Ingredient, user.id)
            )
        ).all()
    )
    return [found[slug] for slug in dict.fromkeys(slugs) if slug in found]


def add_to_bar(db: Session, user: User, ingredient_ids: Sequence[int]) -> list[int]:
    """Добавляет, сколько поместится (до MAX_BAR_SIZE); возвращает добавленные."""
    lock_user(db, user)
    current = set(
        db.scalars(select(UserBarItem.ingredient_id).where(UserBarItem.user_id == user.id))
    )
    room = max(MAX_BAR_SIZE - len(current), 0)
    new = [i for i in dict.fromkeys(ingredient_ids) if i not in current][:room]
    if new:
        db.execute(insert(UserBarItem).values(_bar_rows(user, new)).on_conflict_do_nothing())
    return new


def _bar_rows(user: User, ingredient_ids: Sequence[int]) -> list[dict]:
    """Строки бара с возрастающим created_at: бар показывается в порядке добавления,
    и вставленные одним запросом сохраняют порядок из запроса."""
    start = datetime.now(UTC)
    return [
        {
            "user_id": user.id,
            "ingredient_id": ingredient_id,
            "created_at": start + timedelta(microseconds=position),
        }
        for position, ingredient_id in enumerate(ingredient_ids)
    ]


def merge_bar(db: Session, user: User, slugs: Sequence[str]) -> None:
    add_to_bar(db, user, _visible_ids(db, user, slugs))


def add_one_to_bar(db: Session, user: User, slug: str) -> None:
    ingredient_id = visible_ingredient_id(db, user, slug)
    # Сначала блокировка, потом проверка: иначе два одновременных добавления одного
    # ингредиента оба решили бы, что его нет, и второе ответило бы «бар полон».
    lock_user(db, user)
    in_bar = db.get(UserBarItem, (user.id, ingredient_id)) is not None
    if not in_bar and not add_to_bar(db, user, [ingredient_id]):
        raise LimitReached("bar_full")


def replace_bar(db: Session, user: User, slugs: Sequence[str]) -> None:
    lock_user(db, user)
    db.execute(delete(UserBarItem).where(UserBarItem.user_id == user.id))
    ids = _visible_ids(db, user, slugs)[:MAX_BAR_SIZE]
    if ids:
        db.execute(insert(UserBarItem).values(_bar_rows(user, ids)))


def remove_from_bar(db: Session, user: User, slug: str) -> None:
    db.execute(
        delete(UserBarItem).where(
            UserBarItem.user_id == user.id,
            UserBarItem.ingredient_id.in_(select(Ingredient.id).where(Ingredient.slug == slug)),
        )
    )


# --- Избранное ----------------------------------------------------------------


def list_favorites(
    db: Session, user: User, *, locale: str, include_alcoholic: bool, offset: int, limit: int
) -> tuple[list[CocktailSummary], int, int]:
    """Избранное, новое сверху: (страница, всего видно, скрыто алкогольных)."""
    base = (
        select(Cocktail)
        .join(Favorite, Favorite.cocktail_id == Cocktail.id)
        .where(Favorite.user_id == user.id, visible_to(Cocktail, user.id))
    )
    hidden = 0
    if not include_alcoholic:
        hidden = (
            db.scalar(
                select(func.count()).select_from(base.where(Cocktail.is_alcoholic).subquery())
            )
            or 0
        )
        base = base.where(~Cocktail.is_alcoholic)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    cocktails = db.scalars(
        base.options(*cocktail_list_options())
        .order_by(Favorite.created_at.desc(), Cocktail.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return [cocktail_summary(c, locale) for c in cocktails], total, hidden


def set_favorite(
    db: Session, user: User, slug: str, value: bool, *, include_alcoholic: bool
) -> None:
    # Убрать можно всегда; добавить алкогольный — только с 18+.
    cocktail = visible_cocktail(db, user, slug, include_alcoholic=include_alcoholic or not value)
    if value:
        db.execute(
            insert(Favorite)
            # Время из приложения, а не now() транзакции: порядок «новое сверху»
            # различает и добавленное в одной транзакции.
            .values(user_id=user.id, cocktail_id=cocktail.id, created_at=datetime.now(UTC))
            .on_conflict_do_nothing()
        )
    else:
        db.execute(
            delete(Favorite).where(Favorite.user_id == user.id, Favorite.cocktail_id == cocktail.id)
        )


# --- Оценки и заметки ---------------------------------------------------------


def cocktail_personal(
    db: Session, user: User, slug: str, *, include_alcoholic: bool
) -> CocktailPersonal:
    cocktail = visible_cocktail(db, user, slug, include_alcoholic=include_alcoholic)
    favorite = db.get(Favorite, (user.id, cocktail.id)) is not None
    rating = db.get(RatingNote, (user.id, cocktail.id))
    shopping = db.scalars(
        select(Ingredient.slug)
        .join(ShoppingListItem, ShoppingListItem.ingredient_id == Ingredient.id)
        .where(
            ShoppingListItem.user_id == user.id,
            cocktail.id == any_(ShoppingListItem.for_cocktail_ids),
        )
        .order_by(Ingredient.slug)
    )
    return CocktailPersonal(
        favorite=favorite,
        rating=rating.rating if rating else None,
        note=rating.note if rating else None,
        shopping=list(shopping),
    )


def set_rating(
    db: Session,
    user: User,
    slug: str,
    rating: int | None,
    note: str | None,
    *,
    include_alcoholic: bool,
) -> RatingState:
    note = note or None
    # Убрать оценку можно всегда; поставить алкогольному — только с 18+.
    cocktail = visible_cocktail(
        db, user, slug, include_alcoholic=include_alcoholic or (rating is None and note is None)
    )
    if rating is None and note is None:
        db.execute(
            delete(RatingNote).where(
                RatingNote.user_id == user.id, RatingNote.cocktail_id == cocktail.id
            )
        )
    else:
        values = {"rating": rating, "note": note, "updated_at": func.now()}
        db.execute(
            insert(RatingNote)
            .values(user_id=user.id, cocktail_id=cocktail.id, **values)
            .on_conflict_do_update(index_elements=["user_id", "cocktail_id"], set_=values)
        )
    return RatingState(rating=rating, note=note)


# --- Список покупок -----------------------------------------------------------


def shopping_list(db: Session, user: User, *, locale: str, include_alcoholic: bool) -> ShoppingList:
    items = db.scalars(select(ShoppingListItem).where(ShoppingListItem.user_id == user.id)).all()
    ingredients = {
        ingredient.id: ingredient
        for ingredient in db.scalars(
            select(Ingredient)
            .where(
                Ingredient.id.in_([item.ingredient_id for item in items]),
                visible_to(Ingredient, user.id),
            )
            .options(
                selectinload(Ingredient.translations),
                selectinload(Ingredient.category).selectinload(IngredientCategory.translations),
            )
        )
    }
    cocktail_ids = {i for item in items for i in item.for_cocktail_ids}
    cocktail_rows = select(Cocktail).where(
        Cocktail.id.in_(cocktail_ids), visible_to(Cocktail, user.id)
    )
    if not include_alcoholic:
        cocktail_rows = cocktail_rows.where(~Cocktail.is_alcoholic)
    cocktails = {
        cocktail.id: cocktail
        for cocktail in db.scalars(cocktail_rows.options(selectinload(Cocktail.translations)))
    }

    hidden = 0
    result: list[tuple[tuple, ShoppingItem]] = []
    for item in items:
        ingredient = ingredients.get(item.ingredient_id)
        if ingredient is None:
            continue
        if ingredient.is_alcoholic and not include_alcoholic:
            hidden += 1
            continue
        category = ingredient.category
        category_out = None
        if category is not None:
            name, is_fallback = named(category.slug, category.translations, locale)
            category_out = Named(slug=category.slug, name=name, is_fallback=is_fallback)
        ref = ingredient_ref(ingredient, locale)
        result.append(
            (
                (
                    category is None,
                    category.sort_order if category else 0,
                    category.slug if category else "",
                    ref.name.lower(),
                    ref.slug,
                ),
                ShoppingItem(
                    ingredient=ref,
                    category=category_out,
                    cocktails=[
                        cocktail_brief(cocktails[i], locale)
                        for i in item.for_cocktail_ids
                        if i in cocktails
                    ],
                ),
            )
        )
    result.sort(key=lambda pair: pair[0])
    return ShoppingList(items=[item for _, item in result], hidden_alcoholic=hidden)


def add_cocktails_to_shopping(
    db: Session, user: User, slugs: Sequence[str], *, include_alcoholic: bool
) -> list[str]:
    """Недостающее для коктейлей — в список покупок. Возвращает slug ингредиентов,
    которых в списке ещё не было."""
    cocktails = []
    for slug in dict.fromkeys(slugs):
        cocktail = visible_cocktail(db, user, slug)
        if cocktail.is_alcoholic and not include_alcoholic:
            raise AgeGateRequired
        cocktails.append(cocktail)

    lock_user(db, user)
    missing = missing_ingredients(
        db,
        [c.id for c in cocktails],
        bar_slugs(db, user),
        user_id=user.id,
        include_alcoholic=include_alcoholic,
    )
    existing = {
        item.ingredient_id: item
        for item in db.scalars(select(ShoppingListItem).where(ShoppingListItem.user_id == user.id))
    }
    added: list[int] = []
    for cocktail in cocktails:
        for ingredient_id in missing[cocktail.id]:
            item = existing.get(ingredient_id)
            if item is None:
                if len(existing) >= MAX_SHOPPING_ITEMS:
                    raise LimitReached("shopping_list_full")
                item = ShoppingListItem(
                    user_id=user.id, ingredient_id=ingredient_id, for_cocktail_ids=[]
                )
                db.add(item)
                existing[ingredient_id] = item
                added.append(ingredient_id)
            if cocktail.id not in item.for_cocktail_ids:
                # Новый список, а не append: ORM не замечает изменений внутри массива.
                item.for_cocktail_ids = [*item.for_cocktail_ids, cocktail.id][
                    -MAX_COCKTAILS_PER_ITEM:
                ]
    if not added:
        return []
    by_id = dict(
        db.execute(select(Ingredient.id, Ingredient.slug).where(Ingredient.id.in_(added))).all()
    )
    return [by_id[i] for i in added]


def _shopping_item(db: Session, user: User, slug: str) -> ShoppingListItem:
    item = db.scalar(
        select(ShoppingListItem)
        .join(Ingredient, Ingredient.id == ShoppingListItem.ingredient_id)
        .where(ShoppingListItem.user_id == user.id, Ingredient.slug == slug)
    )
    if item is None:
        raise NotFound
    return item


def mark_bought(db: Session, user: User, slug: str) -> None:
    """Куплено: ингредиент — в бар, позиция — из списка (SPEC §4.6)."""
    lock_user(db, user)
    item = _shopping_item(db, user, slug)
    in_bar = db.get(UserBarItem, (user.id, item.ingredient_id)) is not None
    if not in_bar and not add_to_bar(db, user, [item.ingredient_id]):
        raise LimitReached("bar_full")
    db.delete(item)


def remove_from_shopping(db: Session, user: User, slug: str) -> None:
    # Под той же блокировкой, что и добавление: иначе параллельное добавление
    # обновило бы уже удалённую позицию (StaleDataError → 500).
    lock_user(db, user)
    db.delete(_shopping_item(db, user, slug))


def clear_shopping(db: Session, user: User) -> None:
    db.execute(delete(ShoppingListItem).where(ShoppingListItem.user_id == user.id))
