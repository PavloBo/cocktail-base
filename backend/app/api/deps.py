"""Общие зависимости API: сессия БД, язык, гейт 18+, пагинация."""

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, Header, Path, Query, Response
from pydantic import AfterValidator, StringConstraints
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


# Slug — строчные латинские буквы, цифры и дефисы. Строгий формат заодно отсекает
# NUL-байты и прочий мусор, на котором драйвер БД падал бы с 500.
SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
SlugValue = Annotated[str, StringConstraints(pattern=SLUG_PATTERN, max_length=100)]
SlugPath = Annotated[str, Path(pattern=SLUG_PATTERN, max_length=100)]

# Сколько значений можно передать в один фильтр-список (tag=, ingredient=, category=).
MAX_FILTER_VALUES = 10


def slug_list(description: str) -> object:
    return Query(
        description=f"{description} (до {MAX_FILTER_VALUES} значений)", max_length=MAX_FILTER_VALUES
    )


SEARCH_MIN_LENGTH = 2


def clean_search_query(value: str) -> str:
    """Обрезает пробелы; длина проверяется уже после обрезки, NUL запрещён."""
    if "\x00" in value:
        raise ValueError("Query must not contain NUL characters")
    value = " ".join(value.split())
    if len(value) < SEARCH_MIN_LENGTH:
        raise ValueError(f"Query must have at least {SEARCH_MIN_LENGTH} non-space characters")
    return value


SearchQuery = Annotated[
    str,
    Query(min_length=SEARCH_MIN_LENGTH, max_length=100, description="Часть названия"),
    AfterValidator(clean_search_query),
]
