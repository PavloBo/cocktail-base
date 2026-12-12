from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import (
    DbSession,
    IncludeAlcoholic,
    Locale,
    PageParams,
    SlugPath,
    SlugValue,
    slug_list,
)
from app.api.errors import AGE_GATE_RESPONSE
from app.schemas.catalog import CategoryOut, IngredientDetail, IngredientSummary, Page
from app.services import catalog

router = APIRouter(tags=["ingredients"])


@router.get("/ingredients", response_model=Page[IngredientSummary])
def list_ingredients(
    db: DbSession,
    locale: Locale,
    pagination: PageParams,
    include_alcoholic: IncludeAlcoholic = False,
    alcoholic: Annotated[bool | None, Query()] = None,
    category: Annotated[list[SlugValue] | None, slug_list("Slug категории")] = None,
    slug: Annotated[list[SlugValue] | None, slug_list("Только эти ингредиенты (по slug)")] = None,
) -> Page[IngredientSummary]:
    """Ингредиенты по алфавиту на языке запроса, с числом коктейлей."""
    items, total = catalog.list_ingredients(
        db,
        include_alcoholic=include_alcoholic,
        alcoholic=alcoholic,
        categories=tuple(category or ()),
        slugs=tuple(slug or ()),
        locale=locale,
        offset=pagination.offset,
        limit=pagination.page_size,
    )
    return Page(items=items, total=total, page=pagination.page, page_size=pagination.page_size)


@router.get("/ingredients/{slug}", response_model=IngredientDetail, responses=AGE_GATE_RESPONSE)
def get_ingredient(
    slug: SlugPath, db: DbSession, locale: Locale, include_alcoholic: IncludeAlcoholic = False
) -> IngredientDetail:
    """Карточка ингредиента: описание, замены, коктейли с ним."""
    try:
        return catalog.get_ingredient(db, slug, locale=locale, include_alcoholic=include_alcoholic)
    except catalog.NotFound:
        raise HTTPException(404, "Ingredient not found") from None


@router.get("/ingredient-categories", response_model=list[CategoryOut])
def list_categories(db: DbSession, locale: Locale) -> list[CategoryOut]:
    return catalog.list_categories(db, locale=locale)
