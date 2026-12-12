from fastapi import APIRouter

from app.api.cocktails import Filters
from app.api.deps import DbSession, Locale, PageParams
from app.schemas.catalog import MatchPage, MatchRequest
from app.services.matching import match_cocktails

router = APIRouter(tags=["match"])


@router.post("/match", response_model=MatchPage)
def match(
    body: MatchRequest,
    db: DbSession,
    locale: Locale,
    filters: Filters,
    pagination: PageParams,
) -> MatchPage:
    """Что приготовить из бара: коктейли, где хватает всего или не хватает 1–2
    ингредиентов. Базовые (лёд, вода, сахар…) есть всегда, опциональные не считаются,
    замены из бара засчитываются. Фильтры каталога и гейт 18+ — как у GET /cocktails."""
    outcome = match_cocktails(
        db,
        list(dict.fromkeys(body.ingredients)),
        filters,
        locale=locale,
        max_missing=body.max_missing,
        missing=body.missing,
        offset=pagination.offset,
        limit=pagination.page_size,
    )
    return MatchPage(
        items=outcome.items,
        total=outcome.total,
        page=pagination.page,
        page_size=pagination.page_size,
        counts=outcome.counts,
    )
