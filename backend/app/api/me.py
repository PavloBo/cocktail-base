"""Профиль вошедшего пользователя (SPEC §6 Профиль). Бар и прочее личное — app.api.personal."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.rate_limit import limit
from app.core.security import hash_password, verify_password
from app.models import AuthSession
from app.schemas.auth import (
    ChangePasswordRequest,
    DeleteAccountRequest,
    Profile,
    ProfileUpdate,
)
from app.services import auth as sessions
from app.services.profile import profile

router = APIRouter(prefix="/me", tags=["me"])

# Первый пароль (аккаунт только с Google) — лишь вскоре после входа: иначе чужая
# сессия (оставленный открытым компьютер) закрепилась бы в аккаунте паролем.
FRESH_LOGIN = timedelta(minutes=10)


@router.get("", response_model=Profile, summary="Профиль")
def get_me(user: CurrentUser) -> Profile:
    return profile(user)


@router.patch("", response_model=Profile, summary="Изменить имя и настройки")
def update_me(body: ProfileUpdate, user: CurrentUser, db: DbSession) -> Profile:
    for field in body.model_fields_set:
        value = getattr(body, field)
        # display_name: null — убрать имя; остальные поля без значения не меняются.
        if value is None and field != "display_name":
            continue
        setattr(user, field, value)
    db.commit()
    return profile(user)


def _require_fresh_login(db: DbSession, session_id: int | None) -> None:
    """Без пароля подтвердить личность нечем — нужен недавний вход (403 reauth_required)."""
    session = db.get(AuthSession, session_id) if session_id is not None else None
    if session is None or datetime.now(UTC) - session.created_at > FRESH_LOGIN:
        raise HTTPException(status_code=403, detail="reauth_required")


@router.post("/password", response_model=Profile, summary="Сменить (или задать) пароль")
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    access_token: Annotated[str | None, Cookie(include_in_schema=False)] = None,
) -> Profile:
    limit(request, "password", key=str(user.id))
    session_id = sessions.access_session_id(settings, access_token)
    if user.password_hash is not None:
        if not verify_password(user.password_hash, body.current_password or ""):
            raise HTTPException(status_code=400, detail="wrong_password")
    else:
        _require_fresh_login(db, session_id)
    user.password_hash = hash_password(body.new_password)
    # Другие устройства выходят: пароль меняют и тогда, когда его украли.
    sessions.end_all_sessions(db, user, except_id=session_id)
    db.commit()
    return profile(user)


@router.post("/age-confirmation", response_model=Profile, summary="Подтвердить 18+")
def confirm_age(user: CurrentUser, db: DbSession) -> Profile:
    if user.age_confirmed_at is None:
        user.age_confirmed_at = datetime.now(UTC)
        db.commit()
    return profile(user)


@router.delete("", status_code=204, summary="Удалить аккаунт и все личные данные")
def delete_me(
    body: DeleteAccountRequest,
    request: Request,
    response: Response,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    access_token: Annotated[str | None, Cookie(include_in_schema=False)] = None,
) -> None:
    limit(request, "delete", key=str(user.id))
    if user.password_hash is not None:
        confirmed = verify_password(user.password_hash, body.password or "")
    else:
        # Email виден в профиле — сам по себе он ничего не доказывает (чужой
        # незаблокированный компьютер). Поэтому ещё и недавний вход, как для пароля.
        _require_fresh_login(db, sessions.access_session_id(settings, access_token))
        confirmed = body.email == user.email
    if not confirmed:
        raise HTTPException(status_code=400, detail="confirmation_failed")
    # Бар, избранное, оценки, список покупок, свои рецепты, сессии — каскадом в БД.
    db.delete(user)
    db.commit()
    sessions.clear_auth_cookies(response, settings)
