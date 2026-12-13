"""Сессии входа и cookie.

- access — JWT на 15 минут (`sub`, `sid`), cookie `access_token`, путь `/api`;
- refresh — «семейство.секрет» на 30 дней, cookie `refresh_token`, путь `/api/v1/auth`
  (уходит только на эндпоинты входа), `SameSite=Strict`; в базе — только хеш.

Каждое обновление выдаёт новый секрет того же семейства. Предъявили токен семейства,
но не текущий: если это прежний и ротация была только что (две вкладки обновились
одновременно) — `RefreshRace`, cookie не трогаем (новые уже у браузера); иначе это
признак кражи, и сессия удаляется целиком — сколько бы ротаций ни прошло.
"""

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import decode_token, encode_token, random_token, sha256
from app.models import AuthSession, User

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
ACCESS_PATH = "/api"
REFRESH_PATH = "/api/v1/auth"
# Сколько после ротации прежний refresh-токен считается гонкой вкладок, а не кражей.
ROTATION_GRACE = timedelta(seconds=30)


@dataclass(frozen=True)
class Tokens:
    access: str
    refresh: str


def _now() -> datetime:
    return datetime.now(UTC)


def _access_token(settings: Settings, session: AuthSession) -> str:
    return encode_token(
        settings.jwt_secret.get_secret_value(),
        "access",
        timedelta(minutes=settings.access_token_minutes),
        sub=str(session.user_id),
        sid=session.id,
    )


def start_session(db: Session, settings: Settings, user: User) -> Tokens:
    # Заодно убираем истёкшие сессии пользователя: брошенные устройства не копятся.
    db.execute(
        delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at <= _now())
    )
    family = random_token()
    refresh = f"{family}.{random_token()}"
    session = AuthSession(
        user_id=user.id,
        family=family,
        refresh_hash=sha256(refresh),
        expires_at=_now() + timedelta(days=settings.refresh_token_days),
    )
    db.add(session)
    db.flush()
    return Tokens(access=_access_token(settings, session), refresh=refresh)


class RefreshFailed(Exception):
    pass


class RefreshRace(Exception):
    """Тот же токен только что обновили (другая вкладка): сессия жива, cookie не трогать."""


def _family(refresh: str | None) -> str | None:
    family, dot, secret = (refresh or "").partition(".")
    return family if dot and family and secret else None


def rotate_session(db: Session, settings: Settings, refresh: str) -> tuple[User, Tokens]:
    family = _family(refresh)
    # Блокировка строки: два одновременных обновления одним токеном идут по очереди.
    session = (
        db.scalar(select(AuthSession).where(AuthSession.family == family).with_for_update())
        if family
        else None
    )
    if session is None:
        raise RefreshFailed
    token_hash = sha256(refresh)
    if not hmac.compare_digest(session.refresh_hash, token_hash):
        if (
            session.previous_hash == token_hash
            and session.rotated_at
            and _now() - session.rotated_at < ROTATION_GRACE
        ):
            raise RefreshRace
        # Старый токен этой сессии — его украли (или текущий украден и уже обновлён).
        db.delete(session)
        db.commit()
        raise RefreshFailed
    if session.expires_at <= _now():
        db.delete(session)
        db.commit()
        raise RefreshFailed
    new_refresh = f"{family}.{random_token()}"
    session.previous_hash = token_hash
    session.refresh_hash = sha256(new_refresh)
    session.rotated_at = _now()
    db.flush()
    return session.user, Tokens(access=_access_token(settings, session), refresh=new_refresh)


def session_user(db: Session, settings: Settings, access: str | None) -> User | None:
    """Пользователь по access-токену; сессия должна существовать (выход действует сразу)."""
    if not access:
        return None
    payload = decode_token(settings.jwt_secret.get_secret_value(), access, "access")
    if payload is None:
        return None
    try:
        user_id = int(payload.get("sub", 0))
    except (TypeError, ValueError):
        return None
    row = db.execute(
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(
            AuthSession.id == payload.get("sid"),
            User.id == user_id,
            AuthSession.expires_at > _now(),
        )
    ).scalar_one_or_none()
    return row


def access_session_id(settings: Settings, access: str | None) -> int | None:
    if not access:
        return None
    payload = decode_token(settings.jwt_secret.get_secret_value(), access, "access")
    sid = payload.get("sid") if payload else None
    return sid if isinstance(sid, int) else None


def end_session(db: Session, settings: Settings, access: str | None, refresh: str | None) -> None:
    family = _family(refresh)
    if family:
        db.execute(delete(AuthSession).where(AuthSession.family == family))
    sid = access_session_id(settings, access)
    if sid is not None:
        db.execute(delete(AuthSession).where(AuthSession.id == sid))


def end_all_sessions(db: Session, user: User, *, except_id: int | None = None) -> None:
    stmt = delete(AuthSession).where(AuthSession.user_id == user.id)
    if except_id is not None:
        stmt = stmt.where(AuthSession.id != except_id)
    db.execute(stmt)


def set_auth_cookies(response: Response, settings: Settings, tokens: Tokens) -> None:
    secure = settings.secure_cookies
    response.set_cookie(
        ACCESS_COOKIE,
        tokens.access,
        max_age=settings.access_token_minutes * 60,
        path=ACCESS_PATH,
        httponly=True,
        secure=secure,
        samesite="lax",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh,
        max_age=settings.refresh_token_days * 86400,
        path=REFRESH_PATH,
        httponly=True,
        secure=secure,
        samesite="strict",
    )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    secure = settings.secure_cookies
    # Атрибуты те же, что при установке: иначе браузер может не сопоставить cookie.
    response.delete_cookie(
        ACCESS_COOKIE, path=ACCESS_PATH, httponly=True, secure=secure, samesite="lax"
    )
    response.delete_cookie(
        REFRESH_COOKIE, path=REFRESH_PATH, httponly=True, secure=secure, samesite="strict"
    )
