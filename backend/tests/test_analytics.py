"""Этап 12: статистика посещений (SPEC §4.10)."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.user_agent import parse_user_agent
from app.models import AnalyticsDaily, AnalyticsEvent, AnalyticsSalt
from app.services import analytics
from app.services.analytics import (
    build_report,
    clean_query,
    normalize_page,
    referrer_host,
    report_csv,
    rollup,
    salt_for,
    visitor_hash,
)
from tests.factories import make_cocktail, make_ingredient, make_user
from tests.test_admin import as_admin
from tests.test_auth import (
    API,
    google,  # noqa: F401 — фикстура
    google_flow,
    profile_of,
)
from tests.test_me import signed_in

CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)
TODAY = date(2026, 12, 10)


def send(client: TestClient, event: dict[str, Any], *, ua: str = CHROME, **headers: str):  # type: ignore[no-untyped-def]
    return client.post(API + "/events", json=event, headers={"User-Agent": ua, **headers})


def events(db: Session) -> list[AnalyticsEvent]:
    return list(db.scalars(select(AnalyticsEvent).order_by(AnalyticsEvent.id)))


def add(
    db: Session, day: date, type_: str = "pageview", visitor: str = "v1", **fields: Any
) -> None:
    moment = datetime.combine(day, datetime.min.time(), UTC) + timedelta(hours=12)
    db.add(AnalyticsEvent(occurred_at=moment, type=type_, visitor_hash=visitor, **fields))
    db.flush()


# --- Сбор -----------------------------------------------------------------------


def test_pageview_is_recorded_without_ip_or_user(db_client: TestClient, db: Session) -> None:
    make_cocktail(db, "mojito", [make_ingredient(db, "mint")])
    response = send(
        db_client,
        {
            "type": "pageview",
            "path": "/ru/cocktails/mojito?utm_source=x#top",
            "locale": "ru",
            "referrer": "https://www.Google.com/search?q=mojito",
            "utm_source": "Newsletter",
        },
        ua=IPHONE,
    )
    assert response.status_code == 202
    (row,) = events(db)
    assert (row.path, row.page_type, row.entity_slug) == ("/cocktails/mojito", "cocktail", "mojito")
    assert (row.referrer_host, row.utm_source, row.locale) == ("google.com", "newsletter", "ru")
    assert (row.device, row.browser, row.os) == ("mobile", "Safari", "iOS")
    assert len(row.visitor_hash) == 32
    # IP нигде не хранится (в тестах адрес клиента — «testclient»).
    values = [getattr(row, column.key) for column in AnalyticsEvent.__table__.columns]
    assert not any("testclient" in str(value) for value in values)
    assert "testclient" not in row.visitor_hash


def test_visitor_hash_changes_with_the_day(db: Session) -> None:
    first = salt_for(db, TODAY)
    assert salt_for(db, TODAY) == first  # одна соль на сутки
    second = salt_for(db, TODAY + timedelta(days=1))
    assert first != second
    # Новая соль сразу удаляет прежнюю — даже без ночной задачи.
    assert list(db.scalars(select(AnalyticsSalt.day))) == [TODAY + timedelta(days=1)]
    ip, ua = "203.0.113.7", CHROME
    assert visitor_hash(first, ip, ua) != visitor_hash(second, ip, ua)
    assert visitor_hash(first, ip, ua) == visitor_hash(first, ip, ua)
    assert ip not in visitor_hash(first, ip, ua)


@pytest.mark.parametrize(
    ("headers", "ua"),
    [
        ({"DNT": "1"}, CHROME),
        ({"Sec-GPC": "1"}, CHROME),
        ({}, "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"),
        ({}, "curl/8.5.0"),
        ({}, ""),
    ],
)
def test_do_not_track_and_bots_are_skipped(
    db_client: TestClient, db: Session, headers: dict[str, str], ua: str
) -> None:
    assert send(db_client, {"type": "pageview", "path": "/en"}, ua=ua, **headers).status_code == 202
    assert events(db) == []


def test_admins_are_not_counted_but_users_are(db_client: TestClient, db: Session) -> None:
    user = signed_in(db_client, db)
    send(db_client, {"type": "age_gate", "action": "shown"})
    user.role = "admin"
    db.flush()
    send(db_client, {"type": "pageview", "path": "/en"})
    rows = [row.type for row in events(db)]
    assert rows == ["login", "age_gate"]  # вход записал сервер
    # Событие не связано с пользователем.
    assert "user_id" not in AnalyticsEvent.__table__.columns


def test_admin_pages_are_not_recorded(db_client: TestClient, db: Session) -> None:
    send(db_client, {"type": "pageview", "path": "/ru/admin/cocktails"})
    assert events(db) == []


@pytest.mark.parametrize(
    "event",
    [
        {"type": "purchase"},
        {"type": "pageview", "path": "/en", "user_id": 1},
        {"type": "pageview", "path": "no-slash"},
        {"type": "search", "query": "x" * 101, "results": 1},
        {"type": "filter", "filters": ["price"]},
        {"type": "bar_add", "ingredient": "Bad Slug"},
        {"type": "age_gate", "action": "maybe"},
        {"type": "login", "method": "password"},
        {"type": "signup", "method": "email"},  # регистрации пишет только сервер
        {"type": "match", "ingredients": -1, "found": 0},
    ],
)
def test_unknown_types_and_fields_are_rejected(
    db_client: TestClient, db: Session, event: dict[str, Any]
) -> None:
    assert send(db_client, event).status_code == 422
    assert events(db) == []


def test_events_are_rate_limited(db_client: TestClient, db: Session) -> None:
    for index in range(120):
        event = {"type": "search", "query": f"q{index}", "results": 1}
        assert send(db_client, event).status_code == 202
    assert send(db_client, {"type": "pageview", "path": "/en"}).status_code == 429
    assert len(events(db)) == 120


def test_one_page_is_counted_at_most_ten_times_an_hour(db_client: TestClient, db: Session) -> None:
    for _ in range(15):
        assert send(db_client, {"type": "pageview", "path": "/en/about"}).status_code == 202
    send(db_client, {"type": "pageview", "path": "/en/bar"})
    assert [row.path for row in events(db)].count("/about") == 10
    assert events(db)[-1].path == "/bar"


def test_events_need_no_csrf_token(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)  # есть сессия, но нет заголовка X-CSRF-Token — как у sendBeacon
    assert send(db_client, {"type": "age_gate", "action": "shown"}).status_code == 202
    assert [row.type for row in events(db)] == ["login", "age_gate"]


def test_private_data_is_not_stored(db_client: TestClient, db: Session) -> None:
    send(db_client, {"type": "search", "query": "anna@example.com", "results": 0})
    send(db_client, {"type": "search", "query": "+380 67 123 45 67", "results": 0})
    send(db_client, {"type": "bar_add", "ingredient": "secret--anna"})
    send(db_client, {"type": "pageview", "path": "/en/cocktails/drink--anna"})
    send(db_client, {"type": "search", "query": "  Ёрш   Коктейль ", "results": 3})
    rows = events(db)
    assert [(row.type, row.path) for row in rows] == [
        ("pageview", "/cocktails/(private)"),
        ("search", None),
    ]
    assert rows[1].props == {"query": "ерш коктейль", "results": 3}


# --- Нормализация ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("/ru", ("/", "home", None)),
        ("/en/cocktails?tag=sour", ("/cocktails", "catalog", None)),
        ("/uk/ingredients/lime", ("/ingredients/lime", "ingredient", "lime")),
        ("/en/my-recipes/42/edit", ("/my-recipes/:id/edit", "my_recipes", None)),
        ("/en/verify-email?token=secret", ("/verify-email", "verify_email", None)),
        ("/en/whatever/anna@example.com", ("/(not-found)", "not_found", None)),
        ("/en/cocktails/Bad_Slug", ("/(not-found)", "not_found", None)),
    ],
)
def test_normalize_page(raw: str, expected: tuple[str, str, str | None]) -> None:
    page = normalize_page(raw)
    assert page is not None
    assert (page.path, page.page_type, page.slug) == expected


def test_referrer_host_and_queries() -> None:
    own = ("drink.example", "backend:8000")
    assert referrer_host("https://news.example.org/a?b=c", own) == "news.example.org"
    # Свой домен берётся из frontend_url: за прокси Host может быть адресом бэкенда.
    assert referrer_host("https://www.drink.example/en/bar", own) is None
    assert referrer_host("not a url", (None,)) is None
    assert clean_query("  МОХИТО ") == "мохито"
    assert clean_query("call 0671234567") is None


@pytest.mark.parametrize(
    ("ua", "expected"),
    [
        (CHROME, ("desktop", "Chrome", "Windows", False)),
        (IPHONE, ("mobile", "Safari", "iOS", False)),
        (
            "Mozilla/5.0 (Linux; Android 14; SM-X710) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0 Safari/537.36",
            ("tablet", "Chrome", "Android", False),
        ),
        (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0 Safari/537.36 Edg/131.0",
            ("desktop", "Edge", "Windows", False),
        ),
        (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.0; rv:133.0) Gecko/20100101 Firefox/133.0",
            ("desktop", "Firefox", "macOS", False),
        ),
        (
            "Mozilla/5.0 (X11; Linux x86_64) HeadlessChrome/131.0",
            ("desktop", "Other", "Other", True),
        ),
    ],
)
def test_user_agent(ua: str, expected: tuple[str, str, str, bool]) -> None:
    agent = parse_user_agent(ua)
    assert (agent.device, agent.browser, agent.os, agent.is_bot) == expected


# --- Агрегаты, очистка, популярность ----------------------------------------------


def sample(db: Session) -> None:
    for day, visitor in ((TODAY - timedelta(days=2), "a"), (TODAY - timedelta(days=1), "b")):
        add(
            db,
            day,
            visitor=visitor,
            path="/cocktails/mojito",
            page_type="cocktail",
            entity_slug="mojito",
            device="mobile",
            browser="Safari",
            os="iOS",
            locale="ru",
            referrer_host="google.com",
        )
        add(db, day, visitor=visitor, path="/", page_type="home", device="mobile")
        add(db, day, "search", visitor, props={"query": "негрони", "results": 0})
        add(db, day, "search", visitor, props={"query": "мохито", "results": 4})
        add(db, day, "filter", visitor, props={"filters": ["tag", "strength"]})
        add(db, day, "match", visitor, props={"ingredients": 3, "found": 0})
        add(db, day, "bar_add", visitor, entity_slug="lime")
        add(db, day, "age_gate", visitor, props={"action": "shown"})
        add(db, day, "age_gate", visitor, props={"action": "shown"})
        add(db, day, "age_gate", visitor, props={"action": "confirmed"})
    add(db, TODAY, visitor="c", path="/about", page_type="about", device="desktop")
    add(db, TODAY, "login", "c", props={"method": "google"})


def test_report_counts(db: Session) -> None:
    sample(db)
    report = build_report(db, TODAY - timedelta(days=2), TODAY)
    assert (report.visitors, report.pageviews) == (3, 5)
    assert report.pages_per_visitor == pytest.approx(5 / 3, abs=0.01)
    assert [(p.visitors, p.pageviews) for p in report.days] == [(1, 2), (1, 2), (1, 1)]
    assert report.cocktails[0].model_dump() == {"value": "mojito", "count": 2}
    assert {row.value: row.count for row in report.empty_searches} == {"негрони": 2}
    assert {row.value: row.count for row in report.filters} == {"tag": 2, "strength": 2}
    assert (report.matches, report.empty_matches) == (2, 2)
    # Воронка гейта — уникальные посетители: повторный показ не считается дважды.
    assert {row.value: row.count for row in report.age_gate} == {"shown": 2, "confirmed": 2}
    assert {row.value: row.count for row in report.devices} == {"mobile": 2, "desktop": 1}
    assert {row.value: row.count for row in report.logins} == {"google": 1}
    assert report.referrers[0].value == "google.com"


def test_rollup_matches_raw_events(db: Session) -> None:
    sample(db)
    start = TODAY - timedelta(days=2)
    before = build_report(db, start, TODAY)
    result = rollup(db, today=TODAY)
    assert result.days == [start, TODAY - timedelta(days=1)]
    assert rollup(db, today=TODAY).days == []  # повторный запуск ничего не дублирует
    assert build_report(db, start, TODAY) == before
    marks = db.scalar(select(func.count()).where(AnalyticsDaily.metric == analytics.ROLLUP))
    assert marks == 2


def test_rollup_deletes_old_events_and_salts(db: Session) -> None:
    old = TODAY - timedelta(days=analytics.RAW_RETENTION_DAYS + 1)
    add(db, old, visitor="old", path="/", page_type="home")
    add(db, TODAY - timedelta(days=1), visitor="new", path="/", page_type="home")
    salt_for(db, TODAY - timedelta(days=1))
    salt_for(db, TODAY)

    rollup(db, today=TODAY)

    assert [row.visitor_hash for row in events(db)] == ["new"]
    assert list(db.scalars(select(AnalyticsSalt.day))) == [TODAY]
    # Удалённые сырые события остались в агрегатах.
    assert build_report(db, old, old).pageviews == 1


def test_rollup_updates_cocktail_views_and_popular_order(
    db: Session, db_client: TestClient
) -> None:
    lime = make_ingredient(db, "lime")
    rarely = make_cocktail(db, "rarely-seen", [lime])
    often = make_cocktail(db, "often-seen", [lime])
    rarely.popularity, often.popularity = 100, 1
    rarely.views_30d = 50  # устаревшее значение обнуляется
    for visitor in "abc":
        add(
            db,
            TODAY - timedelta(days=3),
            visitor=visitor,
            path="/cocktails/often-seen",
            page_type="cocktail",
            entity_slug="often-seen",
        )
    add(
        db,
        TODAY - timedelta(days=40),
        visitor="z",
        path="/cocktails/rarely-seen",
        page_type="cocktail",
        entity_slug="rarely-seen",
    )

    rollup(db, today=TODAY)
    db.expire_all()
    assert (often.views_30d, rarely.views_30d) == (3, 0)
    slugs = [
        item["slug"] for item in db_client.get(API + "/cocktails?sort=popular").json()["items"]
    ]
    assert slugs.index("often-seen") < slugs.index("rarely-seen")


# --- Отчёт в админке ------------------------------------------------------------


def test_admin_report_and_csv(db_client: TestClient, db: Session) -> None:
    as_admin(db_client, db)
    add(db, TODAY, "search", "a", props={"query": "=cmd()", "results": 0})
    add(db, TODAY, visitor="a", path="/", page_type="home")
    query = f"?from={TODAY}&to={TODAY}"

    report = db_client.get(API + "/admin/analytics" + query)
    assert report.status_code == 200
    assert report.json()["pageviews"] == 1
    assert report.headers["cache-control"] == "private, no-store"

    export = db_client.get(API + "/admin/analytics/export.csv" + query)
    assert export.status_code == 200
    assert export.headers["content-type"].startswith("text/csv")
    text = export.content.decode("utf-8-sig")
    assert "total,pageviews,1" in text
    # Значение от посетителя не становится формулой в Excel.
    assert "empty_searches,'=cmd(),1" in text

    assert db_client.get(API + f"/admin/analytics?from={TODAY}&to=2020-01-01").status_code == 422


def test_report_csv_has_every_section(db: Session) -> None:
    sample(db)
    text = report_csv(build_report(db, TODAY - timedelta(days=2), TODAY))
    for section in ("pages", "cocktails", "searches", "devices", "age_gate", "visitors_by_day"):
        assert f"\n{section}," in text


# --- Регистрации и входы (пишет сервер) -------------------------------------------


def test_signup_and_login_are_counted_by_the_server(db_client: TestClient, db: Session) -> None:
    from tests.test_auth import PASSWORD, csrf, make_verified

    headers = {"User-Agent": CHROME, **csrf(db_client)}
    body = {"email": "new@example.com", "password": "long enough password", "locale": "en"}
    assert db_client.post(API + "/auth/register", json=body, headers=headers).status_code == 202
    make_verified(db, "old@example.com")
    login = {"email": "old@example.com", "password": PASSWORD}
    db_client.post(API + "/auth/login", json=login, headers=headers)
    assert [(row.type, row.props) for row in events(db)] == [
        ("signup", {"method": "email"}),
        ("login", {"method": "email"}),
    ]


# --- Исправления по ревью ---------------------------------------------------------


def test_events_keep_only_the_hour(db_client: TestClient, db: Session) -> None:
    """Время события нельзя сопоставить с записями аккаунта до секунды."""
    send(db_client, {"type": "age_gate", "action": "shown"})
    (row,) = events(db)
    assert (row.occurred_at.minute, row.occurred_at.second, row.occurred_at.microsecond) == (
        0,
        0,
        0,
    )


def test_auth_events_do_not_lead_to_the_visitor(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)  # пишет событие входа
    db_client.cookies.clear()
    send(db_client, {"type": "age_gate", "action": "shown"})
    login, gate = events(db)
    assert login.type == "login" and gate.type == "age_gate"
    assert login.visitor_hash != gate.visitor_hash
    # Вход не добавляет посетителя: в отчёте один посетитель (гейт), а не два.
    report = build_report(db, login.occurred_at.date(), login.occurred_at.date())
    assert report.visitors == 1
    assert {row.value: row.count for row in report.logins} == {"email": 1}


def test_unknown_cocktail_pages_are_not_ranked(db_client: TestClient, db: Session) -> None:
    owner = signed_in(db_client, db, "owner@example.com")
    make_cocktail(db, "mine--owner", [make_ingredient(db, "ice")], owner=owner)
    db_client.cookies.clear()
    make_ingredient(db, "lime")
    send(db_client, {"type": "pageview", "path": "/en/cocktails/no-such-drink"})
    send(db_client, {"type": "pageview", "path": "/en/ingredients/lime"})
    rows = [
        (row.path, row.page_type, row.entity_slug) for row in events(db) if row.type == "pageview"
    ]
    assert rows == [
        ("/(not-found)", "not_found", None),
        ("/ingredients/lime", "ingredient", "lime"),
    ]


def test_utm_with_personal_data_is_dropped(db_client: TestClient, db: Session) -> None:
    send(db_client, {"type": "pageview", "path": "/en", "utm_campaign": "anna@example.com"})
    (row,) = events(db)
    assert row.utm_campaign is None


def test_views_count_visitors_per_day_not_reloads(db: Session) -> None:
    lime = make_ingredient(db, "lime")
    cocktail = make_cocktail(db, "daiquiri", [lime])
    private = make_cocktail(db, "daiquiri--anna", [lime], owner=make_user(db))
    for _ in range(50):  # один посетитель обновляет страницу
        add(
            db,
            TODAY - timedelta(days=1),
            visitor="a",
            path="/cocktails/daiquiri",
            page_type="cocktail",
            entity_slug="daiquiri",
        )
    add(
        db,
        TODAY - timedelta(days=2),
        visitor="a",
        path="/cocktails/daiquiri",
        page_type="cocktail",
        entity_slug="daiquiri",
    )
    add(
        db,
        TODAY - timedelta(days=1),
        visitor="b",
        path="/cocktails/daiquiri--anna",
        page_type="cocktail",
        entity_slug="daiquiri--anna",
    )
    rollup(db, today=TODAY)
    db.expire_all()
    assert cocktail.views_30d == 2  # тот же хеш в другой день — другой посетитель
    assert private.views_30d == 0


def test_rollup_only_scans_days_after_the_last_rolled_one(db: Session) -> None:
    add(db, TODAY - timedelta(days=3), visitor="a", path="/", page_type="home")
    assert rollup(db, today=TODAY - timedelta(days=1)).days == [TODAY - timedelta(days=3)]
    add(db, TODAY - timedelta(days=1), visitor="b", path="/", page_type="home")
    assert rollup(db, today=TODAY).days == [TODAY - timedelta(days=1)]


def test_utc_day_boundary(db: Session) -> None:
    late = datetime.combine(TODAY, datetime.max.time(), UTC).replace(
        minute=0, second=0, microsecond=0
    )
    db.add(
        AnalyticsEvent(
            occurred_at=late, type="pageview", visitor_hash="x", path="/", page_type="home"
        )
    )
    db.flush()
    assert build_report(db, TODAY, TODAY).pageviews == 1
    assert build_report(db, TODAY + timedelta(days=1), TODAY + timedelta(days=1)).pageviews == 0


def test_failed_statistics_do_not_break_login(
    db_client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("database hiccup")

    monkeypatch.setattr(analytics, "record_event", broken)
    user = signed_in(db_client, db)
    assert db_client.get(API + "/me").json()["email"] == user.email


def test_google_sign_in_counts_signup_then_login(
    google: TestClient,  # noqa: F811
    db: Session,
) -> None:
    google_flow(google, profile_of())
    google.cookies.clear()
    google_flow(google, profile_of())
    assert [(row.type, row.props) for row in events(db)] == [
        ("signup", {"method": "google"}),
        ("login", {"method": "google"}),
    ]
