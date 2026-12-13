from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AfterValidator, Field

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
from app.core.constants import DIFFICULTY_RANGE, GLASSES, METHODS
from app.schemas.catalog import CocktailDetail, CocktailSummary, Page
from app.services import catalog
from app.services.catalog import CocktailFilters, CocktailSort

router = APIRouter(prefix="/cocktails", tags=["cocktails"])


GlassSlug = Literal[GLASSES]  # type: ignore[valid-type]
MethodSlug = Literal[METHODS]  # type: ignore[valid-type]
Difficulty = Annotated[int, Field(ge=DIFFICULTY_RANGE[0], le=DIFFICULTY_RANGE[1])]


def cocktail_filters(
    include_alcoholic: IncludeAlcoholic = False,
    alcoholic: Annotated[
        bool | None, Query(description="true — только алкогольные, false — только безалкогольные")
    ] = None,
    abv_min: Annotated[float | None, Query(ge=0, le=100, description="Крепость от, %")] = None,
    abv_max: Annotated[float | None, Query(ge=0, le=100, description="Крепость до, %")] = None,
    tag: Annotated[list[SlugValue] | None, slug_list("Slug тега; несколько — все сразу")] = None,
    glass: Annotated[list[GlassSlug] | None, Query(description="Бокал; несколько — любой")] = None,
    method: Annotated[
        list[MethodSlug] | None, Query(description="Метод; несколько — любой")
    ] = None,
    difficulty: Annotated[
        list[Difficulty] | None, Query(description="Сложность 1–3; несколько — любая")
    ] = None,
    ingredient: Annotated[
        list[SlugValue] | None, slug_list("Slug ингредиента; несколько — все сразу")
    ] = None,
    q: Annotated[
        str | None,
        Query(
            min_length=SEARCH_MIN_LENGTH,
            max_length=100,
            description="Часть названия на любом языке; с sort=relevance — по совпадению",
        ),
        AfterValidator(lambda value: clean_search_query(value) if value is not None else None),
    ] = None,
) -> CocktailFilters:
    if abv_min is not None and abv_max is not None and abv_min > abv_max:
        raise HTTPException(status_code=422, detail="invalid_abv_range")
    return CocktailFilters(
        include_alcoholic=include_alcoholic,
        alcoholic=alcoholic,
        abv_min=abv_min,
        abv_max=abv_max,
        tags=tuple(tag or ()),
        glasses=tuple(glass or ()),
        methods=tuple(method or ()),
        difficulties=tuple(difficulty or ()),
        ingredients=tuple(ingredient or ()),
        query=q,
    )


Filters = Annotated[CocktailFilters, Depends(cocktail_filters)]


@router.get("", response_model=Page[CocktailSummary])
def list_cocktails(
    db: DbSession,
    locale: Locale,
    filters: Filters,
    pagination: PageParams,
    sort: CocktailSort = "popular",
) -> Page[CocktailSummary]:
    """Каталог с фильтрами, сортировкой и пагинацией."""
    items, total = catalog.list_cocktails(
        db,
        filters,
        locale=locale,
        sort=sort,
        offset=pagination.offset,
        limit=pagination.page_size,
    )
    return Page(items=items, total=total, page=pagination.page, page_size=pagination.page_size)


@router.get(
    "/random", response_model=CocktailDetail, responses={404: {"description": "Нет подходящих"}}
)
def random_cocktail(db: DbSession, locale: Locale, filters: Filters) -> CocktailDetail:
    """Случайный коктейль с учётом тех же фильтров."""
    try:
        return catalog.random_cocktail(db, filters, locale=locale)
    except catalog.NotFound:
        raise HTTPException(404, "No cocktails match the filters") from None


@router.get("/{slug}", response_model=CocktailDetail, responses=AGE_GATE_RESPONSE)
def get_cocktail(
    slug: SlugPath,
    db: DbSession,
    locale: Locale,
    user: ViewerUser,
    include_alcoholic: IncludeAlcoholic = False,
) -> CocktailDetail:
    """Карточка коктейля: рецепт, шаги, замены ингредиентов. Свой рецепт — только владельцу."""
    try:
        return catalog.get_cocktail(
            db,
            slug,
            locale=locale,
            include_alcoholic=include_alcoholic,
            viewer_id=user.id if user else None,
        )
    except catalog.NotFound:
        raise HTTPException(404, "Cocktail not found") from None
