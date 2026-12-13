"""Схемы статистики: входящие события (белый список типов и полей) и отчёт."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.constants import SLUG_PATTERN

Text100 = Annotated[str, StringConstraints(max_length=100)]
Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN, max_length=100)]
EventLocale = Literal["ru", "uk", "en"]
FILTERS = (
    "q",
    "alcoholic",
    "strength",
    "tag",
    "glass",
    "method",
    "difficulty",
    "ingredient",
    "sort",
)


class _Event(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locale: EventLocale | None = None


class PageviewEvent(_Event):
    type: Literal["pageview"]
    # Путь с языковым префиксом или без; query и fragment сервер отбрасывает.
    path: Annotated[str, StringConstraints(max_length=300, pattern=r"^/")]
    referrer: Annotated[str, StringConstraints(max_length=500)] | None = None
    utm_source: Text100 | None = None
    utm_medium: Text100 | None = None
    utm_campaign: Text100 | None = None


class SearchEvent(_Event):
    type: Literal["search"]
    query: Text100
    results: int = Field(ge=0, le=1_000_000)


class FilterEvent(_Event):
    type: Literal["filter"]
    filters: list[Literal[FILTERS]] = Field(max_length=len(FILTERS))  # type: ignore[valid-type]


class BarAddEvent(_Event):
    type: Literal["bar_add"]
    ingredient: Slug


class MatchEvent(_Event):
    type: Literal["match"]
    ingredients: int = Field(ge=0, le=1000)
    found: int = Field(ge=0, le=100_000)


class AgeGateEvent(_Event):
    type: Literal["age_gate"]
    action: Literal["shown", "confirmed", "declined"]


class SignupEvent(_Event):
    type: Literal["signup"]
    method: Literal["email", "google"]


class LoginEvent(_Event):
    type: Literal["login"]
    method: Literal["email", "google"]


# Что присылает браузер. Регистрации и входы пишет сам сервер (вход через Google
# браузер не видит), поэтому снаружи их не принимаем — иначе они бы удваивались.
PublicEventIn = Annotated[
    PageviewEvent | SearchEvent | FilterEvent | BarAddEvent | MatchEvent | AgeGateEvent,
    Field(discriminator="type"),
]
EventIn = Annotated[
    PageviewEvent
    | SearchEvent
    | FilterEvent
    | BarAddEvent
    | MatchEvent
    | AgeGateEvent
    | SignupEvent
    | LoginEvent,
    Field(discriminator="type"),
]


# --- Отчёт ----------------------------------------------------------------------


class DayPoint(BaseModel):
    day: date
    visitors: int
    pageviews: int


class Row(BaseModel):
    value: str
    count: int


class AnalyticsReport(BaseModel):
    """Отчёт за период (дни по UTC, обе границы включительно)."""

    date_from: date
    date_to: date
    visitors: int = Field(description="Сумма дневных уникальных посетителей")
    pageviews: int
    pages_per_visitor: float
    days: list[DayPoint]
    pages: list[Row]
    cocktails: list[Row]
    ingredients: list[Row]
    searches: list[Row]
    empty_searches: list[Row] = Field(description="Запросы без результатов")
    filters: list[Row]
    bar_ingredients: list[Row]
    matches: int
    empty_matches: int
    referrers: list[Row]
    utm_sources: list[Row]
    utm_mediums: list[Row]
    utm_campaigns: list[Row]
    locales: list[Row]
    devices: list[Row]
    browsers: list[Row]
    systems: list[Row]
    countries: list[Row]
    age_gate: list[Row] = Field(description="shown / confirmed / declined")
    signups: list[Row]
    logins: list[Row]
