from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import DbSession, IncludeAlcoholic, Locale
from app.schemas.catalog import ReferenceItem, TagOut
from app.services import catalog

router = APIRouter(tags=["reference"])


@router.get("/tags", response_model=list[TagOut])
def list_tags(
    db: DbSession,
    locale: Locale,
    kind: Annotated[Literal["flavor", "occasion", "style"] | None, Query()] = None,
) -> list[TagOut]:
    return catalog.list_tags(db, locale=locale, kind=kind)


@router.get("/glasses", response_model=list[ReferenceItem])
def list_glasses(
    db: DbSession, locale: Locale, include_alcoholic: IncludeAlcoholic = False
) -> list[ReferenceItem]:
    """Все бокалы с числом видимых коктейлей (у неиспользуемых — 0)."""
    return catalog.list_glasses(db, locale=locale, include_alcoholic=include_alcoholic)


@router.get("/methods", response_model=list[ReferenceItem])
def list_methods(
    db: DbSession, locale: Locale, include_alcoholic: IncludeAlcoholic = False
) -> list[ReferenceItem]:
    """Все методы приготовления с числом видимых коктейлей."""
    return catalog.list_methods(db, locale=locale, include_alcoholic=include_alcoholic)
