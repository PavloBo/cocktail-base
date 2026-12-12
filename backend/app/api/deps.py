"""Общие зависимости API: сессия БД, язык, гейт 18+, пагинация."""

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, Header, Query, Response
from sqlalchemy.orm import Session

from app.core.i18n import resolve_locale
from app.db.session import get_db

DbSession = Annotated[Session, Depends(get_db)]

LocaleCode = Literal["ru", "uk", "en"]


def get_locale(
    response: Response,
    lang: Annotated[
        LocaleCode | None,
        Query(description="Язык контента; важнее заголовка Accept-Language. По умолчанию en."),
    ] = None,
    accept_language: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> str:
    locale = resolve_locale(lang, accept_language)
    response.headers["Content-Language"] = locale
    response.headers["Vary"] = "Accept-Language"
    return locale


Locale = Annotated[str, Depends(get_locale)]

IncludeAlcoholic = Annotated[
    bool,
    Query(
        description=(
            "Показывать алкогольное. Клиент передаёт true только после подтверждения 18+; "
            "без него алкогольное исключается из списков и поиска, а карточка отвечает 451."
        )
    ),
]


@dataclass(frozen=True)
class Pagination:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def get_pagination(
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 24,
) -> Pagination:
    return Pagination(page=page, page_size=page_size)


PageParams = Annotated[Pagination, Depends(get_pagination)]
