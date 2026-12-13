"""Личные данные вошедшего (SPEC §6 «Мой бар», «Избранное», «Оценки/заметки»,
«Список покупок»). Коктейли и ингредиенты — по slug, как во всём API.

Гейт 18+: личное к алкогольному коктейлю (прочитать, добавить в избранное,
оценить, добавить недостающее) — только с include_alcoholic=true, иначе 451, как у
карточки. Убрать из избранного и оценку можно всегда. Бар — собственный набор
пользователя, гейта нет: в подборе алкогольное без 18+ и так не участвует."""

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Response

from app.api.deps import CurrentUser, DbSession, IncludeAlcoholic, Locale, PageParams, SlugPath
from app.api.errors import AGE_GATE_RESPONSE
from app.schemas.catalog import CocktailSummary, Page
from app.schemas.personal import (
    BarSlugs,
    BarState,
    CocktailPersonal,
    RatingState,
    RatingUpdate,
    ShoppingAdd,
    ShoppingAdded,
    ShoppingList,
)
from app.services import personal
from app.services.catalog import NotFound

router = APIRouter(prefix="/me", tags=["personal"])

NOT_FOUND = {404: {"description": "Не найдено (или запись недоступна)"}}
LIMIT = {409: {"description": "Бар (`bar_full`) или список покупок (`shopping_list_full`) полон"}}


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except NotFound:
        raise HTTPException(status_code=404, detail="not_found") from None
    except personal.LimitReached as exc:
        raise HTTPException(status_code=409, detail=exc.code) from None


# --- Мой бар ------------------------------------------------------------------


@router.get("/bar", response_model=BarState, summary="Бар на сервере")
def get_bar(user: CurrentUser, db: DbSession) -> BarState:
    return BarState(ingredients=personal.bar_slugs(db, user))


@router.put("/bar", response_model=BarState, summary="Заменить бар целиком")
def replace_bar(body: BarSlugs, user: CurrentUser, db: DbSession) -> BarState:
    """Неизвестные и чужие приватные ингредиенты пропускаются."""
    personal.replace_bar(db, user, body.ingredients)
    db.commit()
    return BarState(ingredients=personal.bar_slugs(db, user))


@router.post("/bar/merge", response_model=BarState, summary="Добавить гостевой бар к серверному")
def merge_bar(body: BarSlugs, user: CurrentUser, db: DbSession) -> BarState:
    """Добавляется, сколько поместится; неизвестные ингредиенты пропускаются."""
    personal.merge_bar(db, user, body.ingredients)
    db.commit()
    return BarState(ingredients=personal.bar_slugs(db, user))


@router.put(
    "/bar/{slug}", response_model=BarState, summary="Добавить в бар", responses=NOT_FOUND | LIMIT
)
def add_to_bar(slug: SlugPath, user: CurrentUser, db: DbSession) -> BarState:
    with _errors():
        personal.add_one_to_bar(db, user, slug)
    db.commit()
    return BarState(ingredients=personal.bar_slugs(db, user))


@router.delete("/bar/{slug}", response_model=BarState, summary="Убрать из бара")
def remove_from_bar(slug: SlugPath, user: CurrentUser, db: DbSession) -> BarState:
    personal.remove_from_bar(db, user, slug)
    db.commit()
    return BarState(ingredients=personal.bar_slugs(db, user))


# --- Избранное ----------------------------------------------------------------


class FavoritesPage(Page[CocktailSummary]):
    hidden_alcoholic: int


@router.get("/favorites", response_model=FavoritesPage, summary="Избранное, новое сверху")
def list_favorites(
    user: CurrentUser,
    db: DbSession,
    locale: Locale,
    pagination: PageParams,
    include_alcoholic: IncludeAlcoholic = False,
) -> FavoritesPage:
    items, total, hidden = personal.list_favorites(
        db,
        user,
        locale=locale,
        include_alcoholic=include_alcoholic,
        offset=pagination.offset,
        limit=pagination.page_size,
    )
    return FavoritesPage(
        items=items,
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        hidden_alcoholic=hidden,
    )


@router.put(
    "/favorites/{slug}",
    status_code=204,
    summary="Добавить в избранное",
    responses=AGE_GATE_RESPONSE,
)
def add_favorite(
    slug: SlugPath, user: CurrentUser, db: DbSession, include_alcoholic: IncludeAlcoholic = False
) -> Response:
    with _errors():
        personal.set_favorite(db, user, slug, True, include_alcoholic=include_alcoholic)
    db.commit()
    return Response(status_code=204)


@router.delete(
    "/favorites/{slug}", status_code=204, summary="Убрать из избранного", responses=NOT_FOUND
)
def remove_favorite(slug: SlugPath, user: CurrentUser, db: DbSession) -> Response:
    with _errors():
        personal.set_favorite(db, user, slug, False, include_alcoholic=True)
    db.commit()
    return Response(status_code=204)


# --- Оценки и заметки ---------------------------------------------------------


@router.get(
    "/cocktails/{slug}",
    response_model=CocktailPersonal,
    summary="Личное к коктейлю: избранное, оценка, заметка, что уже в списке покупок",
    responses=AGE_GATE_RESPONSE,
)
def get_cocktail_personal(
    slug: SlugPath, user: CurrentUser, db: DbSession, include_alcoholic: IncludeAlcoholic = False
) -> CocktailPersonal:
    with _errors():
        return personal.cocktail_personal(db, user, slug, include_alcoholic=include_alcoholic)


@router.put(
    "/ratings/{slug}",
    response_model=RatingState,
    summary="Оценка 1–5 и заметка (целиком)",
    responses=AGE_GATE_RESPONSE,
)
def set_rating(
    slug: SlugPath,
    body: RatingUpdate,
    user: CurrentUser,
    db: DbSession,
    include_alcoholic: IncludeAlcoholic = False,
) -> RatingState:
    with _errors():
        state = personal.set_rating(
            db, user, slug, body.rating, body.note, include_alcoholic=include_alcoholic
        )
    db.commit()
    return state


@router.delete(
    "/ratings/{slug}", status_code=204, summary="Убрать оценку и заметку", responses=NOT_FOUND
)
def delete_rating(slug: SlugPath, user: CurrentUser, db: DbSession) -> Response:
    with _errors():
        personal.set_rating(db, user, slug, None, None, include_alcoholic=True)
    db.commit()
    return Response(status_code=204)


# --- Список покупок -----------------------------------------------------------


@router.get("/shopping-list", response_model=ShoppingList, summary="Список покупок")
def get_shopping_list(
    user: CurrentUser, db: DbSession, locale: Locale, include_alcoholic: IncludeAlcoholic = False
) -> ShoppingList:
    return personal.shopping_list(db, user, locale=locale, include_alcoholic=include_alcoholic)


@router.post(
    "/shopping-list",
    response_model=ShoppingAdded,
    summary="Добавить недостающее для коктейлей",
    responses=AGE_GATE_RESPONSE | LIMIT,
)
def add_to_shopping_list(
    body: ShoppingAdd,
    user: CurrentUser,
    db: DbSession,
    locale: Locale,
    include_alcoholic: IncludeAlcoholic = False,
) -> ShoppingAdded:
    """Недостающее считается по серверному бару, как в подборе: базовые есть всегда,
    опциональные не нужны, замена из бара закрывает ингредиент."""
    with _errors():
        added = personal.add_cocktails_to_shopping(
            db, user, body.cocktails, include_alcoholic=include_alcoholic
        )
    db.commit()
    current = personal.shopping_list(db, user, locale=locale, include_alcoholic=include_alcoholic)
    return ShoppingAdded(**current.model_dump(), added=added)


@router.post(
    "/shopping-list/{slug}/bought",
    status_code=204,
    summary="Куплено: в бар и из списка",
    responses=NOT_FOUND | LIMIT,
)
def mark_bought(slug: SlugPath, user: CurrentUser, db: DbSession) -> Response:
    with _errors():
        personal.mark_bought(db, user, slug)
    db.commit()
    return Response(status_code=204)


@router.delete(
    "/shopping-list/{slug}", status_code=204, summary="Убрать из списка", responses=NOT_FOUND
)
def remove_from_shopping_list(slug: SlugPath, user: CurrentUser, db: DbSession) -> Response:
    with _errors():
        personal.remove_from_shopping(db, user, slug)
    db.commit()
    return Response(status_code=204)


@router.delete("/shopping-list", status_code=204, summary="Очистить список покупок")
def clear_shopping_list(user: CurrentUser, db: DbSession) -> Response:
    personal.clear_shopping(db, user)
    db.commit()
    return Response(status_code=204)
