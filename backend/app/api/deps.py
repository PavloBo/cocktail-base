"""Общие зависимости API: сессия БД, язык, гейт 18+, пагинация, текущий пользователь."""

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Cookie, Depends, Header, HTTPException, Path, Query, Request, Response
from pydantic import AfterValidator, StringConstraints
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.constants import SLUG_PATTERN
from app.core.i18n import resolve_locale
from app.db.session import get_db
from app.models import User
from app.services.auth import session_user

DbSession = Annotated[Session, Depends(get_db)]

LocaleCode = Literal["ru", "uk", "en"]


def get_locale(
    request: Request,
    response: Response,
    lang: Annotated[
        LocaleCode | None,
        Query(description="Язык контента; важнее заголовка Accept-Language. По умолчанию en."),
    ] = None,
    accept_language: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> str:
    locale = resolve_locale(lang, accept_language)
    request.state.locale = locale  # и для ответов-ошибок (ResponseHeadersMiddleware)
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


# --- Вход ---------------------------------------------------------------------


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


AppSettings = Annotated[Settings, Depends(get_settings_dep)]


def get_optional_user(
    request: Request,
    db: DbSession,
    settings: AppSettings,
    access_token: Annotated[str | None, Cookie(include_in_schema=False)] = None,
) -> User | None:
    user = session_user(db, settings, access_token)
    if user is not None:
        request.state.user_id = user.id  # для журнала запросов
    return user


PRIVATE_CACHE = "private, no-store"


def get_current_user(
    response: Response, user: Annotated[User | None, Depends(get_optional_user)]
) -> User:
    if user is None:
        raise HTTPException(status_code=401, detail="not_authenticated")
    # Личные данные: общим кешам их хранить нельзя.
    response.headers["Cache-Control"] = PRIVATE_CACHE
    return user


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


def require_admin(
    user: Annotated[User, Depends(get_current_user)],
    x_viewer: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> User:
    """Админка (SPEC §2): гостю — 401, вошедшему не администратору — 403.

    Клиент кеширует ответы админки под id вошедшего (`X-Viewer`): если в соседней
    вкладке вошёл другой, расхождение — 401 `session_expired`, как в остальном API.
    """
    if x_viewer is not None and x_viewer != str(user.id):
        raise HTTPException(status_code=401, detail="session_expired")
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="admin_required")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


def get_viewer(
    response: Response,
    user: OptionalUser,
    x_viewer: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> User | None:
    """Кто смотрит ответ, где вошедшему видны и его приватные записи.

    Клиент присылает `X-Viewer: <id>`, если считает себя вошедшим, и кладёт ответ
    в кеш под этим id. Поэтому приватное показывается только при совпадении
    заголовка с сессией: без заголовка — всегда ответ гостя (даже при живой
    cookie), и он не попадёт в «гостевой» кеш клиента с чужими записями.
    Access-cookie живёт 15 минут и исчезает молча: при расхождении — 401, клиент
    обновляет сессию и повторяет запрос (или узнаёт, что вошёл другой).
    """
    if x_viewer is None:
        return None
    if user is None or x_viewer != str(user.id):
        raise HTTPException(status_code=401, detail="session_expired")
    # Ответ зависит от того, кто вошёл: общим кешам его хранить нельзя.
    response.headers["Cache-Control"] = PRIVATE_CACHE
    return user


ViewerUser = Annotated[User | None, Depends(get_viewer)]
CurrentUser = Annotated[User, Depends(get_current_user)]
