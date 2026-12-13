"""Статистика: приём событий (`POST /events`) и отчёт для админки (SPEC §4.10)."""

import logging
from datetime import date, timedelta
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Body, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import AdminUser, DbSession, OptionalUser
from app.core.rate_limit import client_ip, limiter_of
from app.core.user_agent import parse_user_agent
from app.models import User
from app.schemas.analytics import (
    AnalyticsReport,
    EventIn,
    LoginEvent,
    PageviewEvent,
    PublicEventIn,
    SignupEvent,
)
from app.services import analytics

router = APIRouter(tags=["analytics"])
admin_router = APIRouter(prefix="/admin/analytics", tags=["admin"])

EVENTS_PER_MINUTE = 120
VIEWS_PER_PAGE = 10
MAX_PERIOD_DAYS = 3 * 366
logger = logging.getLogger(__name__)


def count_event(
    request: Request, db: Session, user: User | None, event: EventIn, *, rate_limit: bool = True
) -> None:
    """Записать событие, если его можно считать: без DNT/GPC, ботов и администраторов."""
    headers = request.headers
    if headers.get("dnt") == "1" or headers.get("sec-gpc") == "1":
        return
    user_agent = headers.get("user-agent", "")[:512]
    agent = parse_user_agent(user_agent)
    # Админа с истёкшей access-cookie (refresh-cookie сюда не доходит) отсекает
    # фронтенд: он знает роль из сессии и не шлёт события администратора.
    if agent.is_bot or (user is not None and user.role == "admin"):
        return
    ip = client_ip(request)
    if rate_limit:
        limiter = limiter_of(request)
        # Частота — по IP до записи (иначе поток событий успел бы записаться).
        limiter.hit(f"events:ip:{ip}", EVENTS_PER_MINUTE, 60)
        if isinstance(event, PageviewEvent):
            # Одна страница с одного адреса — не чаще VIEWS_PER_PAGE в час: лишнее
            # молча не пишется (накрутка просмотров коктейля).
            try:
                limiter.hit(f"events:view:{ip}:{event.path[:200]}", VIEWS_PER_PAGE, 3600)
            except HTTPException:
                return
    settings = request.app.state.settings
    analytics.record_event(
        db,
        event,
        ip=ip,
        user_agent=user_agent,
        agent=agent,
        geo=request.app.state.geo,
        own_hosts=(urlsplit(settings.frontend_url).hostname, headers.get("host")),
    )


def count_auth(request: Request, db: Session, user: User, kind: str, method: str) -> None:
    """Регистрация или вход (их видит только сервер — например, возврат из Google).

    Статистика не должна мешать входу: ошибка записи только попадает в журнал.
    """
    event = (SignupEvent if kind == "signup" else LoginEvent)(type=kind, method=method)  # type: ignore[arg-type]
    try:
        count_event(request, db, user, event, rate_limit=False)
    except Exception:
        db.rollback()
        logger.exception("Could not record a %s event", kind)


@router.post(
    "/events",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    summary="Событие статистики (без cookie и без хранения IP)",
)
def post_event(
    request: Request, db: DbSession, user: OptionalUser, event: Annotated[PublicEventIn, Body()]
) -> Response:
    # Незаписанное (DNT/GPC, боты, админы) получает тот же ответ: клиенту незачем
    # знать, записано ли событие.
    count_event(request, db, user, event)
    return Response(status_code=status.HTTP_202_ACCEPTED)


def period(
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> tuple[date, date]:
    end = date_to or analytics.today_utc()
    start = date_from or end - timedelta(days=29)
    if start > end or (end - start).days >= MAX_PERIOD_DAYS:
        raise HTTPException(status_code=422, detail="invalid_period")
    return start, end


@admin_router.get("", response_model=AnalyticsReport, summary="Отчёт за период (дни по UTC)")
def get_report(
    db: DbSession,
    _: AdminUser,
    response: Response,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> AnalyticsReport:
    response.headers["Cache-Control"] = "private, no-store"
    return analytics.build_report(db, *period(date_from, date_to))


@admin_router.get("/export.csv", summary="Отчёт за период в CSV")
def export_csv(
    db: DbSession,
    _: AdminUser,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> Response:
    start, end = period(date_from, date_to)
    body = analytics.report_csv(analytics.build_report(db, start, end, top=1000))
    return Response(
        content="﻿" + body,  # BOM: Excel открывает UTF-8 с кириллицей
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="analytics-{start}-{end}.csv"',
            "Cache-Control": "private, no-store",
        },
    )
