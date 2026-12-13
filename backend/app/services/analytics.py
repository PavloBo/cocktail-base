"""Статистика посещений (SPEC §4.10): запись событий, дневные агрегаты, отчёт.

Дни считаются по UTC. Все метрики описаны один раз (`METRICS`) как «сколько событий
(или уникальных посетителей дня) на значение измерения»: ночная задача сохраняет их
в `analytics_daily`, а отчёт берёт свёрнутые дни из агрегатов и досчитывает
несвёрнутые (сегодня) по сырым событиям — цифры совпадают при любом способе подсчёта.
Посетители за период — сумма дневных уникальных: идентификатор живёт сутки.

Чтобы событие нельзя было связать с аккаунтом по времени (вход, регистрация,
запись бара вошедшего), время хранится с точностью до часа, а регистрации и входы
пишутся без идентификатора посетителя и в подсчёт посетителей не входят.
"""

import csv
import hashlib
import io
import os
import re
import secrets
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import Date, String, and_, cast, delete, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.constants import SLUG_PATTERN
from app.core.geo import CountryLookup
from app.core.user_agent import Agent
from app.models import AnalyticsDaily, AnalyticsEvent, AnalyticsSalt, Cocktail, Ingredient
from app.models.visibility import is_public
from app.schemas.analytics import (
    AgeGateEvent,
    AnalyticsReport,
    BarAddEvent,
    DayPoint,
    EventIn,
    FilterEvent,
    LoginEvent,
    MatchEvent,
    PageviewEvent,
    Row,
    SearchEvent,
    SignupEvent,
)

RAW_RETENTION_DAYS = 180
POPULARITY_DAYS = 30
TOP = 20
ROLLUP = "rollup"  # строка-отметка в analytics_daily: день свёрнут

_SLUG = re.compile(SLUG_PATTERN)
_EMAIL = re.compile(r"\S+@\S+")
_DIGITS = re.compile(r"\d")
_SPACES = re.compile(r"\s+")

# Страницы сайта: первый сегмент пути → тип страницы. Остальное — «not_found»,
# без пути: в статистику не попадают произвольные адреса (и опечатки с данными).
PAGES = {
    "": "home",
    "cocktails": "catalog",
    "ingredients": "ingredients",
    "bar": "bar",
    "favorites": "favorites",
    "shopping-list": "shopping_list",
    "my-recipes": "my_recipes",
    "login": "login",
    "register": "register",
    "reset-password": "reset_password",
    "verify-email": "verify_email",
    "profile": "profile",
    "about": "about",
}
DETAIL_PAGES = {"cocktails": "cocktail", "ingredients": "ingredient"}
LOCALES = ("ru", "uk", "en")


# --- Нормализация входящих данных -----------------------------------------------


@dataclass(frozen=True)
class Page:
    path: str
    page_type: str
    slug: str | None = None


def normalize_page(raw: str) -> Page | None:
    """Путь без языка, query и личных данных. None — админка (не пишется)."""
    path = urlsplit(raw).path
    parts = [part for part in path.split("/") if part]
    if parts and parts[0] in LOCALES:
        parts = parts[1:]
    if parts and parts[0] == "admin":
        return None
    head = parts[0] if parts else ""
    if head not in PAGES:
        return Page("/(not-found)", "not_found")
    if len(parts) == 1 or not parts:
        return Page("/" + head, PAGES[head])
    if head in DETAIL_PAGES and len(parts) == 2:
        slug = parts[1]
        if not _SLUG.match(slug) or len(slug) > 100:
            return Page("/(not-found)", "not_found")
        if "--" in slug:  # личный рецепт или ингредиент: адрес не сохраняется
            return Page(f"/{head}/(private)", f"private_{DETAIL_PAGES[head]}")
        return Page(f"/{head}/{slug}", DETAIL_PAGES[head], slug)
    if head == "my-recipes":
        # /my-recipes/new, /my-recipes/123/edit — без номеров.
        rest = "/".join(":id" if part.isdigit() else part for part in parts[1:])
        if rest in ("new", ":id/edit"):
            return Page(f"/my-recipes/{rest}", "my_recipes")
    return Page("/(not-found)", "not_found")


def _bare_host(value: str) -> str:
    return value.split(":")[0].lower().removeprefix("www.")


def referrer_host(referrer: str | None, own_hosts: Sequence[str | None]) -> str | None:
    """Только домен внешнего сайта; переходы внутри сайта (свои домены) — не источник."""
    if not referrer:
        return None
    try:
        host = _bare_host(urlsplit(referrer).hostname or "")
    except ValueError:
        return None
    own = {_bare_host(value) for value in own_hosts if value}
    if not host or host in own or host in ("localhost", "127.0.0.1"):
        return None
    return host[:100]


def clean_query(query: str) -> str | None:
    """Нижний регистр, ё→е, одиночные пробелы. Похожее на email или телефон — не пишем."""
    value = _SPACES.sub(" ", query.lower().replace("ё", "е")).strip()[:100]
    if not value or _EMAIL.search(value) or len(_DIGITS.findall(value)) >= 7:
        return None
    return value


def _utm(value: str | None) -> str | None:
    """Метка кампании — как запрос: похожее на email или телефон не пишем."""
    return clean_query(value) if value else None


# --- Запись ---------------------------------------------------------------------


def today_utc() -> date:
    return datetime.now(UTC).date()


def event_time() -> datetime:
    """Текущий час (UTC): точнее время события не хранится."""
    return datetime.now(UTC).replace(minute=0, second=0, microsecond=0)


def salt_for(db: Session, day: date) -> bytes:
    """Соль дня. Новая соль сразу удаляет прежние: без них вчерашний хеш не вернуть
    к IP, даже если ночная задача не запускается."""
    created = db.execute(
        insert(AnalyticsSalt)
        .values(day=day, salt=os.urandom(32))
        .on_conflict_do_nothing(index_elements=["day"])
        .returning(AnalyticsSalt.day)
    ).first()
    if created is not None:
        db.execute(delete(AnalyticsSalt).where(AnalyticsSalt.day < day))
    salt = db.scalar(select(AnalyticsSalt.salt).where(AnalyticsSalt.day == day))
    assert salt is not None
    return salt


def visitor_hash(salt: bytes, ip: str, user_agent: str) -> str:
    digest = hashlib.sha256(salt + b"\0" + ip.encode() + b"\0" + user_agent.encode())
    return digest.hexdigest()[:32]


def build_event(
    event: EventIn,
    *,
    visitor: str,
    agent: Agent,
    country: str | None,
    own_hosts: Sequence[str | None],
    occurred_at: datetime,
) -> AnalyticsEvent | None:
    """Строка для записи; None — событие не пишется (например, страница админки)."""
    row = AnalyticsEvent(
        occurred_at=occurred_at,
        type=event.type,
        visitor_hash=visitor,
        locale=event.locale,
        device=agent.device,
        browser=agent.browser,
        os=agent.os,
        country=country,
        props={},
    )
    match event:
        case PageviewEvent():
            page = normalize_page(event.path)
            if page is None:
                return None
            row.path, row.page_type, row.entity_slug = page.path, page.page_type, page.slug
            row.referrer_host = referrer_host(event.referrer, own_hosts)
            row.utm_source = _utm(event.utm_source)
            row.utm_medium = _utm(event.utm_medium)
            row.utm_campaign = _utm(event.utm_campaign)
        case SearchEvent():
            query = clean_query(event.query)
            if query is None:
                return None
            row.props = {"query": query, "results": event.results}
        case FilterEvent():
            row.props = {"filters": sorted(set(event.filters))}
        case BarAddEvent():
            if "--" in event.ingredient:  # личный ингредиент
                return None
            row.entity_slug = event.ingredient
        case MatchEvent():
            row.props = {"ingredients": event.ingredients, "found": event.found}
        case AgeGateEvent():
            row.props = {"action": event.action}
        case SignupEvent() | LoginEvent():
            row.props = {"method": event.method}
    return row


AUTH_TYPES = ("signup", "login")


def _exists(db: Session, page_type: str | None, slug: str | None) -> bool:
    model = {"cocktail": Cocktail, "ingredient": Ingredient}.get(page_type or "")
    if model is None or slug is None:
        return True
    return db.scalar(select(model.id).where(model.slug == slug, is_public(model))) is not None


def record_event(
    db: Session,
    event: EventIn,
    *,
    ip: str,
    user_agent: str,
    agent: Agent,
    geo: CountryLookup,
    own_hosts: Sequence[str | None],
) -> None:
    """Записать событие (если оно что-то значит для статистики)."""
    occurred_at = event_time()
    if event.type in AUTH_TYPES:
        # Вход и регистрацию можно сопоставить с аккаунтом: случайный идентификатор
        # не ведёт к остальным событиям этого посетителя.
        visitor = secrets.token_hex(16)
    else:
        visitor = visitor_hash(salt_for(db, occurred_at.date()), ip, user_agent)
    row = build_event(
        event,
        visitor=visitor,
        agent=agent,
        country=geo.country(ip),
        own_hosts=own_hosts,
        occurred_at=occurred_at,
    )
    if row is not None and not _exists(db, row.page_type, row.entity_slug):
        # Опечатка или выдуманный адрес: в топ коктейлей и страниц не попадает.
        row.path, row.page_type, row.entity_slug = "/(not-found)", "not_found", None
    if row is not None:
        db.add(row)
    db.commit()


# --- Метрики --------------------------------------------------------------------

E = AnalyticsEvent
_event_day = cast(func.timezone("UTC", E.occurred_at), Date)


@dataclass(frozen=True)
class Metric:
    metric: str
    dimension: str
    value: Any  # SQL-выражение значения измерения
    where: tuple[Any, ...] = ()
    distinct: bool = False  # считать уникальных посетителей дня, а не события
    types: tuple[str, ...] | None = None  # None — все, кроме входов и регистраций


def _prop(name: str) -> Any:
    return E.props[name].astext


_NONE = literal("", String)
METRICS = (
    Metric("pageviews", "total", _NONE, types=("pageview",)),
    Metric("visitors", "total", _NONE, distinct=True),
    Metric("pageviews", "path", E.path, types=("pageview",)),
    Metric(
        "pageviews", "cocktail", E.entity_slug, (E.page_type == "cocktail",), types=("pageview",)
    ),
    Metric(
        "pageviews",
        "ingredient",
        E.entity_slug,
        (E.page_type == "ingredient",),
        types=("pageview",),
    ),
    Metric("visitors", "referrer", E.referrer_host, distinct=True, types=("pageview",)),
    Metric("visitors", "utm_source", E.utm_source, distinct=True, types=("pageview",)),
    Metric("visitors", "utm_medium", E.utm_medium, distinct=True, types=("pageview",)),
    Metric("visitors", "utm_campaign", E.utm_campaign, distinct=True, types=("pageview",)),
    Metric("visitors", "locale", E.locale, distinct=True, types=("pageview",)),
    Metric("visitors", "device", E.device, distinct=True),
    Metric("visitors", "browser", E.browser, distinct=True),
    Metric("visitors", "os", E.os, distinct=True),
    Metric("visitors", "country", E.country, distinct=True),
    Metric("searches", "query", _prop("query"), types=("search",)),
    Metric(
        "searches_empty",
        "query",
        _prop("query"),
        (_prop("results") == "0",),
        types=("search",),
    ),
    Metric("bar_add", "ingredient", E.entity_slug, types=("bar_add",)),
    Metric("matches", "total", _NONE, types=("match",)),
    Metric("matches_empty", "total", _NONE, (_prop("found") == "0",), types=("match",)),
    Metric("age_gate", "action", _prop("action"), distinct=True, types=("age_gate",)),
    Metric("signups", "method", _prop("method"), types=("signup",)),
    Metric("logins", "method", _prop("method"), types=("login",)),
)

DailyRow = tuple[date, str, str, str, int]


def compute_daily(
    db: Session, start: date, end: date, *, skip: set[date] | frozenset[date] = frozenset()
) -> list[DailyRow]:
    """Агрегаты по сырым событиям за дни [start, end], кроме `skip`."""
    since = datetime.combine(start, datetime.min.time(), UTC)
    until = datetime.combine(end + timedelta(days=1), datetime.min.time(), UTC)
    window = [E.occurred_at >= since, E.occurred_at < until]
    if skip:
        window.append(_event_day.not_in(sorted(skip)))
    rows: list[DailyRow] = []
    for metric in METRICS:
        counted = func.count(func.distinct(E.visitor_hash)) if metric.distinct else func.count()
        value = func.left(metric.value, 200)
        conditions = [*window, *metric.where, metric.value.is_not(None)]
        if metric.types:
            conditions.append(E.type.in_(metric.types))
        else:
            conditions.append(E.type.not_in(AUTH_TYPES))
        stmt = (
            select(_event_day, value, counted).where(and_(*conditions)).group_by(_event_day, value)
        )
        rows.extend(
            (day, metric.metric, metric.dimension, val, count)
            for day, val, count in db.execute(stmt)
        )
    # Фильтры каталога — по одному значению на элемент массива.
    name = func.jsonb_array_elements_text(E.props["filters"]).table_valued("value").alias("f")
    stmt = (
        select(_event_day, name.c.value, func.count())
        .select_from(E)
        .join(name, literal(True))
        .where(and_(*window, E.type == "filter"))
        .group_by(_event_day, name.c.value)
    )
    rows.extend((day, "filters", "name", val, count) for day, val, count in db.execute(stmt))
    return rows


def rolled_days(db: Session, start: date, end: date) -> set[date]:
    return set(
        db.scalars(
            select(AnalyticsDaily.day).where(
                AnalyticsDaily.metric == ROLLUP,
                AnalyticsDaily.day >= start,
                AnalyticsDaily.day <= end,
            )
        )
    )


# --- Ночная задача ----------------------------------------------------------------


@dataclass
class RollupReport:
    days: list[date]
    deleted_events: int
    deleted_salts: int
    cocktails_with_views: int

    def summary(self) -> str:
        days = ", ".join(day.isoformat() for day in self.days) or "none"
        return (
            f"rolled up days: {days}\n"
            f"deleted raw events: {self.deleted_events}\n"
            f"deleted salts: {self.deleted_salts}\n"
            f"cocktails with views in {POPULARITY_DAYS} days: {self.cocktails_with_views}"
        )


def rollup(db: Session, *, today: date | None = None) -> RollupReport:
    """Свернуть прошедшие дни, удалить старое, пересчитать просмотры коктейлей."""
    today = today or today_utc()
    midnight = datetime.combine(today, datetime.min.time(), UTC)
    # Только дни после последнего свёрнутого и до сегодня — по индексу occurred_at,
    # а не перебором всех событий за 180 дней.
    last = db.scalar(select(func.max(AnalyticsDaily.day)).where(AnalyticsDaily.metric == ROLLUP))
    window = [E.occurred_at < midnight]
    if last is not None:
        window.append(E.occurred_at >= datetime.combine(last, datetime.min.time(), UTC))
    found = set(db.scalars(select(_event_day).where(*window).distinct()))
    days: list[date] = []
    if found:
        done = rolled_days(db, min(found), max(found))
        for day in sorted(found - done):
            rows = compute_daily(db, day, day)
            values = [
                {"day": d, "metric": m, "dimension": dim, "value": v, "count": c}
                for d, m, dim, v, c in rows
            ]
            values.append({"day": day, "metric": ROLLUP, "dimension": "", "value": "", "count": 1})
            db.execute(insert(AnalyticsDaily).values(values).on_conflict_do_nothing())
            days.append(day)
        db.commit()

    cutoff = datetime.combine(today - timedelta(days=RAW_RETENTION_DAYS), datetime.min.time(), UTC)
    # Удаляются только свёрнутые дни: если задачу долго не запускали, ничего не пропадёт.
    rolled = select(AnalyticsDaily.day).where(AnalyticsDaily.metric == ROLLUP)
    deleted_events = db.execute(
        delete(E).where(E.occurred_at < cutoff, _event_day.in_(rolled))
    ).rowcount
    # Соль нужна только сегодня: без неё вчерашних посетителей уже не связать с IP.
    deleted_salts = db.execute(delete(AnalyticsSalt).where(AnalyticsSalt.day < today)).rowcount

    since = datetime.combine(today - timedelta(days=POPULARITY_DAYS), datetime.min.time(), UTC)
    # Уникальные посетители по дням, а не события: перезагрузки и поток поддельных
    # просмотров с одного адреса не выводят коктейль в «Популярные».
    visitor_day = func.concat(E.visitor_hash, ":", cast(_event_day, String))
    views = (
        select(E.entity_slug.label("slug"), func.count(func.distinct(visitor_day)).label("views"))
        .where(E.type == "pageview", E.page_type == "cocktail", E.occurred_at >= since)
        .group_by(E.entity_slug)
        .subquery()
    )
    db.execute(update(Cocktail).where(Cocktail.views_30d != 0).values(views_30d=0))
    with_views = db.execute(
        update(Cocktail)
        .where(Cocktail.slug == views.c.slug, Cocktail.owner_id.is_(None))
        .values(views_30d=views.c.views)
    ).rowcount
    db.commit()
    return RollupReport(days, deleted_events or 0, deleted_salts or 0, with_views or 0)


# --- Отчёт ----------------------------------------------------------------------


def _all_rows(db: Session, start: date, end: date) -> list[DailyRow]:
    done = rolled_days(db, start, end)
    stored = db.execute(
        select(
            AnalyticsDaily.day,
            AnalyticsDaily.metric,
            AnalyticsDaily.dimension,
            AnalyticsDaily.value,
            AnalyticsDaily.count,
        ).where(
            AnalyticsDaily.day >= start,
            AnalyticsDaily.day <= end,
            AnalyticsDaily.metric != ROLLUP,
        )
    ).all()
    return [*(tuple(row) for row in stored), *compute_daily(db, start, end, skip=done)]


def build_report(db: Session, start: date, end: date, *, top: int = TOP) -> AnalyticsReport:
    by_key: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    per_day: dict[date, dict[str, int]] = defaultdict(lambda: {"visitors": 0, "pageviews": 0})
    for day, metric, dimension, value, count in _all_rows(db, start, end):
        by_key[metric, dimension][value] += count
        if dimension == "total" and metric in ("visitors", "pageviews"):
            per_day[day][metric] += count

    def rows(metric: str, dimension: str, limit: int | None = top) -> list[Row]:
        counter = by_key[metric, dimension]
        ordered = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
        return [Row(value=value, count=count) for value, count in ordered[:limit]]

    def total(metric: str) -> int:
        return by_key[metric, "total"][""]

    visitors, pageviews = total("visitors"), total("pageviews")
    days = []
    day = start
    while day <= end:
        point = per_day.get(day, {"visitors": 0, "pageviews": 0})
        days.append(DayPoint(day=day, **point))
        day += timedelta(days=1)
    return AnalyticsReport(
        date_from=start,
        date_to=end,
        visitors=visitors,
        pageviews=pageviews,
        pages_per_visitor=round(pageviews / visitors, 2) if visitors else 0.0,
        days=days,
        pages=rows("pageviews", "path"),
        cocktails=rows("pageviews", "cocktail"),
        ingredients=rows("pageviews", "ingredient"),
        searches=rows("searches", "query"),
        empty_searches=rows("searches_empty", "query"),
        filters=rows("filters", "name", None),
        bar_ingredients=rows("bar_add", "ingredient"),
        matches=total("matches"),
        empty_matches=total("matches_empty"),
        referrers=rows("visitors", "referrer"),
        utm_sources=rows("visitors", "utm_source"),
        utm_mediums=rows("visitors", "utm_medium"),
        utm_campaigns=rows("visitors", "utm_campaign"),
        locales=rows("visitors", "locale", None),
        devices=rows("visitors", "device", None),
        browsers=rows("visitors", "browser", None),
        systems=rows("visitors", "os", None),
        countries=rows("visitors", "country"),
        age_gate=rows("age_gate", "action", None),
        signups=rows("signups", "method", None),
        logins=rows("logins", "method", None),
    )


SECTIONS = (
    "pages",
    "cocktails",
    "ingredients",
    "searches",
    "empty_searches",
    "filters",
    "bar_ingredients",
    "referrers",
    "utm_sources",
    "utm_mediums",
    "utm_campaigns",
    "locales",
    "devices",
    "browsers",
    "systems",
    "countries",
    "age_gate",
    "signups",
    "logins",
)


def report_csv(report: AnalyticsReport) -> str:
    """Отчёт одной таблицей: section, value, count (по дням — section=day)."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["section", "value", "count"])
    for name in ("visitors", "pageviews", "matches", "empty_matches"):
        writer.writerow(["total", name, getattr(report, name)])
    for point in report.days:
        writer.writerow(["visitors_by_day", point.day.isoformat(), point.visitors])
        writer.writerow(["pageviews_by_day", point.day.isoformat(), point.pageviews])
    for section in SECTIONS:
        for row in getattr(report, section):
            # Значения приходят от посетителей: формула в ячейке не должна исполниться.
            value = "'" + row.value if row.value[:1] in ("=", "+", "-", "@") else row.value
            writer.writerow([section, value, row.count])
    return out.getvalue()
