from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import AfterValidator

from app.api.deps import (
    SEARCH_MIN_LENGTH,
    DbSession,
    IncludeAlcoholic,
    Locale,
    PageParams,
    SlugPath,
    SlugValue,
    ViewerUser,
    clean_search_query,
    slug_list,
)
from app.api.errors import AGE_GATE_RESPONSE
from app.api.reference import REFERENCE_CACHE
from app.core.constants import MAX_BAR_SIZE
from app.schemas.catalog import CategoryOut, IngredientDetail, IngredientSummary, Page
from app.services import catalog

router = APIRouter(tags=["ingredients"])


@router.get("/ingredients", response_model=Page[IngredientSummary])
def list_ingredients(
    db: DbSession,
    locale: Locale,
    user: ViewerUser,
    pagination: PageParams,
    include_alcoholic: IncludeAlcoholic = False,
    alcoholic: Annotated[bool | None, Query()] = None,
    category: Annotated[list[SlugValue] | None, slug_list("Slug категории")] = None,
    slug: Annotated[
        list[SlugValue] | None,
        Query(
            max_length=MAX_BAR_SIZE,
            description=f"Только эти ингредиенты (до {MAX_BAR_SIZE}, например весь бар)",
        ),
    ] = None,
    basic: Annotated[
        bool | None, Query(description="true — только базовые (лёд, вода…), false — без них")
    ] = None,
    q: Annotated[
        str | None,
        Query(min_length=SEARCH_MIN_LENGTH, max_length=100, description="Часть названия"),
        AfterValidator(lambda value: clean_search_query(value) if value is not None else None),
    ] = None,
) -> Page[IngredientSummary]:
    """Ингредиенты по алфавиту на языке запроса, с числом коктейлей. Вошедшему — и свои."""
    items, total = catalog.list_ingredients(
        db,
        include_alcoholic=include_alcoholic,
        alcoholic=alcoholic,
        categories=tuple(category or ()),
        slugs=tuple(slug or ()),
        basic=basic,
        query=q,
        viewer_id=user.id if user else None,
        locale=locale,
        offset=pagination.offset,
        limit=pagination.page_size,
    )
    return Page(items=items, total=total, page=pagination.page, page_size=pagination.page_size)


@router.get("/ingredients/{slug}", response_model=IngredientDetail, responses=AGE_GATE_RESPONSE)
def get_ingredient(
    slug: SlugPath,
    db: DbSession,
    locale: Locale,
    user: ViewerUser,
    include_alcoholic: IncludeAlcoholic = False,
) -> IngredientDetail:
    """Карточка ингредиента: описание, замены, коктейли с ним. Свой — только владельцу."""
    try:
        return catalog.get_ingredient(
            db,
            slug,
            locale=locale,
            include_alcoholic=include_alcoholic,
            viewer_id=user.id if user else None,
        )
    except catalog.NotFound:
        raise HTTPException(404, "Ingredient not found") from None


@router.get("/ingredient-categories", response_model=list[CategoryOut])
def list_categories(db: DbSession, locale: Locale, response: Response) -> list[CategoryOut]:
    response.headers["Cache-Control"] = REFERENCE_CACHE
    return catalog.list_categories(db, locale=locale)
