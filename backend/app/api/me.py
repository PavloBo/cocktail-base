"""Профиль вошедшего пользователя (SPEC §6 Профиль, «Мой бар» — перенос гостевого)."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.core.constants import MAX_BAR_SIZE
from app.core.rate_limit import limit
from app.core.security import hash_password, verify_password
from app.models import AuthSession, Ingredient, UserBarItem
from app.models.visibility import visible_to
from app.schemas.auth import (
    BarMergeRequest,
    BarState,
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
        session = db.get(AuthSession, session_id) if session_id is not None else None
        if session is None or datetime.now(UTC) - session.created_at > FRESH_LOGIN:
            raise HTTPException(status_code=403, detail="reauth_required")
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
) -> None:
    limit(request, "delete", key=str(user.id))
    if user.password_hash is not None:
        confirmed = verify_password(user.password_hash, body.password or "")
    else:
        confirmed = body.email == user.email
    if not confirmed:
        raise HTTPException(status_code=400, detail="confirmation_failed")
    # Бар, избранное, оценки, список покупок, свои рецепты, сессии — каскадом в БД.
    db.delete(user)
    db.commit()
    sessions.clear_auth_cookies(response, settings)


def _bar_slugs(db: DbSession, user_id: int) -> list[str]:
    return list(
        db.scalars(
            select(Ingredient.slug)
            .join(UserBarItem, UserBarItem.ingredient_id == Ingredient.id)
            .where(UserBarItem.user_id == user_id)
            .order_by(UserBarItem.created_at, Ingredient.id)
        )
    )


@router.get("/bar", response_model=BarState, summary="Бар на сервере")
def get_bar(user: CurrentUser, db: DbSession) -> BarState:
    return BarState(ingredients=_bar_slugs(db, user.id))


@router.post("/bar/merge", response_model=BarState, summary="Добавить гостевой бар к серверному")
def merge_bar(body: BarMergeRequest, user: CurrentUser, db: DbSession) -> BarState:
    current = set(_bar_slugs(db, user.id))
    room = max(MAX_BAR_SIZE - len(current), 0)
    wanted = [slug for slug in dict.fromkeys(body.ingredients) if slug not in current]
    if wanted and room:
        found = {
            slug: ingredient_id
            for slug, ingredient_id in db.execute(
                select(Ingredient.slug, Ingredient.id).where(
                    Ingredient.slug.in_(wanted), visible_to(Ingredient, user.id)
                )
            )
        }
        # Место занимают только существующие и видимые ингредиенты.
        rows = [
            {"user_id": user.id, "ingredient_id": found[slug]} for slug in wanted if slug in found
        ][:room]
        if rows:
            db.execute(insert(UserBarItem).values(rows).on_conflict_do_nothing())
            db.commit()
    return BarState(ingredients=_bar_slugs(db, user.id))
