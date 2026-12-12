from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DbSession, IncludeAlcoholic, Locale, SearchQuery
from app.schemas.catalog import SearchResult
from app.services import catalog

router = APIRouter(tags=["search"])


@router.get("/search", response_model=SearchResult)
def search(
    db: DbSession,
    locale: Locale,
    q: SearchQuery,
    include_alcoholic: IncludeAlcoholic = False,
    limit: Annotated[int, Query(ge=1, le=20, description="Максимум на каждый тип")] = 8,
) -> SearchResult:
    """Автодополнение: коктейли и ингредиенты по названию на любом из трёх языков,
    с устойчивостью к опечаткам. Результаты названы на языке запроса."""
    return catalog.search(db, q, locale=locale, include_alcoholic=include_alcoholic, limit=limit)
