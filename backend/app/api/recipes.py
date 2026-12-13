"""Свои рецепты и свои ингредиенты (SPEC §4.8, §6 «Свои рецепты»).

Гейт 18+ действует и на свои записи (как в карточке): без подтверждения
алкогольный рецепт отвечает 451, алкогольные ингредиенты не выбрать и не создать.

Карточка своего рецепта — обычная `GET /cocktails/{slug}` (видна только владельцу,
`recipe_id` в ответе); здесь — список для «Моих рецептов», форма правки,
создание, изменение и удаление. Чужие записи — 404.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response

from app.api.deps import CurrentUser, DbSession, IncludeAlcoholic, Locale
from app.schemas.recipes import OwnIngredientIn, OwnIngredientOut, RecipeIn, RecipeList, RecipeOut
from app.services import recipes
from app.services.catalog import NotFound
from app.services.personal import LimitReached

router = APIRouter(prefix="/me", tags=["recipes"])

RecordId = Annotated[int, Path(ge=1, le=2**31 - 1)]

NOT_FOUND = {404: {"description": "Нет такой своей записи"}}
INVALID = {
    422: {
        "description": "Неверные данные; `unknown_ingredient` / `unknown_category` — "
        "нет такого публичного или своего ингредиента (категории)"
    }
}


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except NotFound:
        raise HTTPException(status_code=404, detail="not_found") from None
    except LimitReached as exc:
        raise HTTPException(status_code=409, detail=exc.code) from None
    except recipes.IngredientInUse:
        raise HTTPException(status_code=409, detail="ingredient_in_use") from None
    except recipes.UnknownReference as exc:
        raise HTTPException(
            status_code=422, detail={"code": exc.code, "values": exc.values}
        ) from None


# --- Рецепты ------------------------------------------------------------------


@router.get("/recipes", response_model=RecipeList, summary="Мои рецепты, новые сверху")
def list_recipes(
    user: CurrentUser, db: DbSession, locale: Locale, include_alcoholic: IncludeAlcoholic = False
) -> RecipeList:
    items, hidden = recipes.list_recipes(
        db, user, locale=locale, include_alcoholic=include_alcoholic
    )
    return RecipeList(items=items, hidden_alcoholic=hidden)


@router.post(
    "/recipes",
    status_code=201,
    response_model=RecipeOut,
    summary="Создать рецепт",
    responses={409: {"description": "Рецептов уже 100 (`recipes_full`)"}} | INVALID,
)
def create_recipe(
    body: RecipeIn,
    user: CurrentUser,
    db: DbSession,
    locale: Locale,
    include_alcoholic: IncludeAlcoholic = False,
) -> RecipeOut:
    with _errors():
        recipe = recipes.create_recipe(
            db, user, body, locale=locale, include_alcoholic=include_alcoholic
        )
    db.commit()
    return recipe


@router.get(
    "/recipes/{recipe_id}",
    response_model=RecipeOut,
    summary="Рецепт для формы правки",
    responses=NOT_FOUND,
)
def get_recipe(
    recipe_id: RecordId,
    user: CurrentUser,
    db: DbSession,
    locale: Locale,
    include_alcoholic: IncludeAlcoholic = False,
) -> RecipeOut:
    with _errors():
        return recipes.get_recipe(
            db, user, recipe_id, locale=locale, include_alcoholic=include_alcoholic
        )


@router.put(
    "/recipes/{recipe_id}",
    response_model=RecipeOut,
    summary="Сохранить рецепт целиком",
    responses=NOT_FOUND | INVALID,
)
def update_recipe(
    recipe_id: RecordId,
    body: RecipeIn,
    user: CurrentUser,
    db: DbSession,
    locale: Locale,
    include_alcoholic: IncludeAlcoholic = False,
) -> RecipeOut:
    with _errors():
        recipe = recipes.update_recipe(
            db, user, recipe_id, body, locale=locale, include_alcoholic=include_alcoholic
        )
    db.commit()
    return recipe


@router.delete(
    "/recipes/{recipe_id}", status_code=204, summary="Удалить рецепт", responses=NOT_FOUND
)
def delete_recipe(recipe_id: RecordId, user: CurrentUser, db: DbSession) -> Response:
    with _errors():
        recipes.delete_recipe(db, user, recipe_id)
    db.commit()
    return Response(status_code=204)


# --- Свои ингредиенты ------------------------------------------------------------


@router.get(
    "/ingredients", response_model=list[OwnIngredientOut], summary="Свои ингредиенты по алфавиту"
)
def list_own_ingredients(
    user: CurrentUser, db: DbSession, locale: Locale, include_alcoholic: IncludeAlcoholic = False
) -> list[OwnIngredientOut]:
    return recipes.list_own_ingredients(
        db, user, locale=locale, include_alcoholic=include_alcoholic
    )


@router.post(
    "/ingredients",
    status_code=201,
    response_model=OwnIngredientOut,
    summary="Создать свой ингредиент",
    responses={409: {"description": "Своих ингредиентов уже 100 (`ingredients_full`)"}} | INVALID,
)
def create_ingredient(
    body: OwnIngredientIn,
    user: CurrentUser,
    db: DbSession,
    locale: Locale,
    include_alcoholic: IncludeAlcoholic = False,
) -> OwnIngredientOut:
    with _errors():
        ingredient = recipes.create_ingredient(
            db, user, body, locale=locale, include_alcoholic=include_alcoholic
        )
    db.commit()
    return ingredient


@router.put(
    "/ingredients/{ingredient_id}",
    response_model=OwnIngredientOut,
    summary="Изменить свой ингредиент",
    responses=NOT_FOUND | INVALID,
)
def update_ingredient(
    ingredient_id: RecordId,
    body: OwnIngredientIn,
    user: CurrentUser,
    db: DbSession,
    locale: Locale,
    include_alcoholic: IncludeAlcoholic = False,
) -> OwnIngredientOut:
    with _errors():
        ingredient = recipes.update_ingredient(
            db, user, ingredient_id, body, locale=locale, include_alcoholic=include_alcoholic
        )
    db.commit()
    return ingredient


@router.delete(
    "/ingredients/{ingredient_id}",
    status_code=204,
    summary="Удалить свой ингредиент",
    responses=NOT_FOUND | {409: {"description": "Используется в рецептах (`ingredient_in_use`)"}},
)
def delete_ingredient(ingredient_id: RecordId, user: CurrentUser, db: DbSession) -> Response:
    with _errors():
        recipes.delete_ingredient(db, user, ingredient_id)
    db.commit()
    return Response(status_code=204)
