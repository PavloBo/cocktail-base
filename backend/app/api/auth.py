"""Регистрация и вход (SPEC §6 Auth, §12).

Ответы не выдают, зарегистрирован ли email: регистрация и «забыли пароль» всегда
отвечают 202, письмо уходит фоновой задачей. Вход без подтверждённого email
невозможен — подтверждение по ссылке из письма сразу и входит.
"""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Cookie, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.analytics import count_auth
from app.api.deps import AppSettings, DbSession, OptionalUser
from app.core.csrf import CSRF_COOKIE
from app.core.rate_limit import FailureLimit, limit
from app.core.security import (
    decode_token,
    encode_token,
    hash_password,
    needs_rehash,
    password_fingerprint,
    random_token,
    verify_password,
)
from app.models import OAuthAccount, User
from app.schemas.auth import (
    CsrfToken,
    EmailRequest,
    LoginRequest,
    Profile,
    RegisterRequest,
    ResetPasswordRequest,
    SessionState,
    TokenRequest,
)
from app.services import auth as sessions
from app.services.google import GoogleError, authorize_url
from app.services.mail import Mailer, compose
from app.services.profile import profile

router = APIRouter(prefix="/auth", tags=["auth"])

VERIFY_LIFETIME = timedelta(hours=24)
RESET_LIFETIME = timedelta(hours=1)
GOOGLE_STATE_LIFETIME = timedelta(minutes=10)
GOOGLE_COOKIE = "google_oauth"
GOOGLE_COOKIE_PATH = "/api/v1/auth/google"
ACCEPTED = {"detail": "accepted"}
# Неудачные входы на один email (с любых адресов); успех счётчик обнуляет.
LOGIN_FAILURES = 10
LOGIN_FAILURE_WINDOW = 15 * 60


def _secret(settings: AppSettings) -> str:
    return settings.jwt_secret.get_secret_value()


def _mailer(request: Request) -> Mailer:
    return request.app.state.mailer


def _csrf(request: Request, response: Response, settings: AppSettings) -> str:
    """Текущий CSRF-токен; если cookie нет — выдаёт новую."""
    token = request.cookies.get(CSRF_COOKIE)
    if not token or len(token) > 100:
        token = secrets.token_urlsafe(32)
        response.set_cookie(
            CSRF_COOKIE, token, path="/", secure=settings.secure_cookies, samesite="lax"
        )
    return token


def _replace_session(request: Request, db: DbSession, settings: AppSettings) -> None:
    """Сессия, что уже была в этом браузере (может быть, другого пользователя), закрывается.

    Новые cookie перезапишут её, и без этого она осталась бы в базе до истечения —
    без refresh-токена, но видимой как активная.
    """
    sessions.end_session(
        db,
        settings,
        request.cookies.get(sessions.ACCESS_COOKIE),
        request.cookies.get(sessions.REFRESH_COOKIE),
    )


def _login(
    request: Request, response: Response, db: DbSession, settings: AppSettings, user: User
) -> Profile:
    _replace_session(request, db, settings)
    tokens = sessions.start_session(db, settings, user)
    db.commit()
    sessions.set_auth_cookies(response, settings, tokens)
    return profile(user)


def _token_user(db: DbSession, payload: dict[str, Any] | None) -> User | None:
    try:
        return db.get(User, int(payload["sub"])) if payload else None
    except (KeyError, TypeError, ValueError):
        return None


def _login_failures(request: Request, email: str) -> FailureLimit:
    return FailureLimit(request, "login", email, LOGIN_FAILURES, LOGIN_FAILURE_WINDOW)


def _verify_link(settings: AppSettings, user: User) -> str:
    # Отпечаток пароля: после смены или сброса пароля непогашенная ссылка не входит.
    token = encode_token(
        _secret(settings),
        "verify-email",
        VERIFY_LIFETIME,
        sub=str(user.id),
        email=user.email,
        pwd=password_fingerprint(user.password_hash),
    )
    return f"{settings.frontend_url}/{user.locale}/verify-email?token={quote(token)}"


def _reset_link(settings: AppSettings, user: User, locale: str) -> str:
    token = encode_token(
        _secret(settings),
        "reset-password",
        RESET_LIFETIME,
        sub=str(user.id),
        pwd=password_fingerprint(user.password_hash),
    )
    return f"{settings.frontend_url}/{locale}/reset-password?token={quote(token)}"


@router.get("/csrf", response_model=CsrfToken, summary="CSRF-токен (ставит cookie)")
def csrf(request: Request, response: Response, settings: AppSettings) -> CsrfToken:
    return CsrfToken(csrf_token=_csrf(request, response, settings))


@router.get("/me", response_model=SessionState, summary="Кто вошёл (без 401 для гостя)")
def session_state(
    request: Request,
    response: Response,
    settings: AppSettings,
    user: OptionalUser,
    refresh_token: Annotated[str | None, Cookie(include_in_schema=False)] = None,
) -> SessionState:
    return SessionState(
        user=profile(user) if user else None,
        can_refresh=user is None and bool(refresh_token),
        csrf_token=_csrf(request, response, settings),
        google=settings.google_enabled,
    )


@router.post("/register", status_code=202, summary="Регистрация: письмо со ссылкой подтверждения")
def register(
    body: RegisterRequest,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    background: BackgroundTasks,
) -> dict[str, str]:
    limit(request, "register", key=body.email)
    # Хеш считается всегда: по времени ответа не понять, был ли email.
    password_hash = hash_password(body.password)
    existing = db.scalar(select(User).where(User.email == body.email))
    mailer = _mailer(request)
    if existing is not None:
        if existing.email_verified_at is None:
            # Аккаунт не подтверждён. Пароль не меняем: иначе второй «регистрирующийся»
            # (кто угодно, зная адрес) подменял бы пароль первого. Владельцу ящика —
            # ссылка «задайте пароль и войдите»: она же подтверждает адрес.
            link = _reset_link(settings, existing, body.locale)
            background.add_task(mailer.send, compose("finish", body.locale, existing.email, link))
        else:
            link = f"{settings.frontend_url}/{body.locale}/login"
            background.add_task(mailer.send, compose("exists", body.locale, existing.email, link))
        return ACCEPTED
    user = User(
        email=body.email,
        password_hash=password_hash,
        display_name=body.display_name,
        locale=body.locale,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # Одновременная регистрация того же адреса: второй запрос получает тот же
        # ответ, что и для занятого адреса (письмо уже ушло первому).
        db.rollback()
        return ACCEPTED
    background.add_task(
        mailer.send, compose("verify", body.locale, user.email, _verify_link(settings, user))
    )
    count_auth(request, db, user, "signup", "email")
    return ACCEPTED


@router.post("/resend-verification", status_code=202, summary="Письмо подтверждения ещё раз")
def resend_verification(
    body: EmailRequest,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    background: BackgroundTasks,
) -> dict[str, str]:
    limit(request, "resend", key=body.email)
    user = db.scalar(select(User).where(User.email == body.email))
    if user is not None and user.email_verified_at is None:
        link = _verify_link(settings, user)
        background.add_task(_mailer(request).send, compose("verify", body.locale, user.email, link))
    return ACCEPTED


@router.post("/verify-email", response_model=Profile, summary="Подтвердить email и войти")
def verify_email(
    body: TokenRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
) -> Profile:
    limit(request, "verify", per_minute=10)
    payload = decode_token(_secret(settings), body.token, "verify-email")
    user = _token_user(db, payload)
    # Email сменился после отправки письма — ссылка подтверждала старый адрес;
    # пароль сменился — ссылку могли переслать или подсмотреть, она больше не входит.
    if (
        user is None
        or payload is None
        or user.email != payload.get("email")
        or payload.get("pwd") != password_fingerprint(user.password_hash)
    ):
        raise HTTPException(status_code=400, detail="invalid_token")
    # Ссылка входит только один раз — при подтверждении; дальше вход по паролю.
    if user.email_verified_at is not None:
        raise HTTPException(status_code=400, detail="already_verified")
    user.email_verified_at = datetime.now(UTC)
    return _login(request, response, db, settings, user)


@router.post("/login", response_model=Profile, summary="Вход по email и паролю")
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
) -> Profile:
    limit(request, "login")
    failures = _login_failures(request, body.email)
    failures.check()
    user = db.scalar(select(User).where(User.email == body.email))
    if not verify_password(user.password_hash if user else None, body.password):
        failures.failed()
        raise HTTPException(status_code=401, detail="invalid_credentials")
    assert user is not None and user.password_hash is not None
    failures.succeeded()
    if user.email_verified_at is None:
        raise HTTPException(status_code=403, detail="email_not_verified")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    profile_out = _login(request, response, db, settings, user)
    count_auth(request, db, user, "login", "email")
    return profile_out


@router.post(
    "/refresh", status_code=204, response_model=None, summary="Обновить сессию (новые cookie)"
)
def refresh(
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    refresh_token: Annotated[str | None, Cookie(include_in_schema=False)] = None,
) -> Response | None:
    limit(request, "refresh", per_minute=30)
    try:
        if not refresh_token:
            raise sessions.RefreshFailed
        _, tokens = sessions.rotate_session(db, settings, refresh_token)
    except sessions.RefreshRace:
        # Другая вкладка только что обновила сессию: её cookie уже у браузера, не стираем.
        return JSONResponse(status_code=409, content={"detail": "refresh_race"})
    except sessions.RefreshFailed:
        # Негодный refresh-токен — убираем cookie, чтобы клиент не пробовал снова.
        failed = JSONResponse(status_code=401, content={"detail": "not_authenticated"})
        sessions.clear_auth_cookies(failed, settings)
        return failed
    db.commit()
    sessions.set_auth_cookies(response, settings, tokens)
    return None


@router.post("/logout", status_code=204, summary="Выход на этом устройстве")
def logout(
    response: Response,
    db: DbSession,
    settings: AppSettings,
    access_token: Annotated[str | None, Cookie(include_in_schema=False)] = None,
    refresh_token: Annotated[str | None, Cookie(include_in_schema=False)] = None,
) -> None:
    sessions.end_session(db, settings, access_token, refresh_token)
    db.commit()
    sessions.clear_auth_cookies(response, settings)


@router.post("/forgot-password", status_code=202, summary="Письмо со ссылкой сброса пароля")
def forgot_password(
    body: EmailRequest,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    background: BackgroundTasks,
) -> dict[str, str]:
    limit(request, "forgot", key=body.email)
    user = db.scalar(select(User).where(User.email == body.email))
    if user is not None:
        link = _reset_link(settings, user, body.locale)
        background.add_task(_mailer(request).send, compose("reset", body.locale, user.email, link))
    return ACCEPTED


@router.post("/reset-password", response_model=Profile, summary="Новый пароль по ссылке и вход")
def reset_password(
    body: ResetPasswordRequest,
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
) -> Profile:
    limit(request, "reset")
    payload = decode_token(_secret(settings), body.token, "reset-password")
    user = _token_user(db, payload)
    # Пароль уже сменили (или эта ссылка уже использована) — отпечаток не совпадёт.
    if (
        user is None
        or payload is None
        or payload.get("pwd") != password_fingerprint(user.password_hash)
    ):
        raise HTTPException(status_code=400, detail="invalid_token")
    user.password_hash = hash_password(body.password)
    # Ссылка пришла на этот email — значит, адрес подтверждён.
    if user.email_verified_at is None:
        user.email_verified_at = datetime.now(UTC)
    sessions.end_all_sessions(db, user)
    _login_failures(request, user.email).succeeded()
    return _login(request, response, db, settings, user)


# --- Google ---------------------------------------------------------------------


def _drop_google_state(response: Response, settings: AppSettings) -> None:
    response.delete_cookie(
        GOOGLE_COOKIE,
        path=GOOGLE_COOKIE_PATH,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )


def _display_name(name: str | None) -> str | None:
    """Имя из Google — в пределах колонки (100 символов), без лишних пробелов."""
    return " ".join((name or "").split())[:100].strip() or None


def _safe_next(next_path: str | None, locale: str) -> str:
    """Только путь на этом же сайте: иначе открытый редирект."""
    if next_path and next_path.startswith("/") and not next_path.startswith(("//", "/\\")):
        return next_path
    return f"/{locale}"


@router.get("/google/login", summary="Начать вход через Google (редирект)")
def google_login(
    request: Request,
    settings: AppSettings,
    lang: Annotated[str, Query(pattern="^(ru|uk|en)$")] = "en",
    next: Annotated[str | None, Query(max_length=500)] = None,
) -> RedirectResponse:
    if not settings.google_enabled:
        raise HTTPException(status_code=404, detail="google_disabled")
    limit(request, "google", per_minute=20)
    state = random_token()
    verifier = random_token() + random_token()
    response = RedirectResponse(authorize_url(settings, state, verifier), status_code=302)
    # Состояние входа — в подписанной короткоживущей cookie: без серверного хранилища.
    response.set_cookie(
        GOOGLE_COOKIE,
        encode_token(
            _secret(settings),
            "google-state",
            GOOGLE_STATE_LIFETIME,
            state=state,
            verifier=verifier,
            next=_safe_next(next, lang),
            lang=lang,
        ),
        max_age=int(GOOGLE_STATE_LIFETIME.total_seconds()),
        path=GOOGLE_COOKIE_PATH,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )
    return response


@router.get("/google/callback", summary="Возврат из Google", include_in_schema=False)
def google_callback(
    request: Request,
    db: DbSession,
    settings: AppSettings,
    code: Annotated[str | None, Query(max_length=2048)] = None,
    state: Annotated[str | None, Query(max_length=200)] = None,
    google_oauth: Annotated[str | None, Cookie(include_in_schema=False)] = None,
) -> RedirectResponse:
    if not settings.google_enabled:
        raise HTTPException(status_code=404, detail="google_disabled")
    saved = decode_token(_secret(settings), google_oauth, "google-state") if google_oauth else None
    lang = saved["lang"] if saved else "en"

    def fail(error: str = "google") -> RedirectResponse:
        response = RedirectResponse(f"{settings.frontend_url}/{lang}/login?error={error}", 302)
        _drop_google_state(response, settings)
        return response

    if not saved or not code or not state or not secrets.compare_digest(state, saved["state"]):
        return fail()
    try:
        limit(request, "google", per_minute=20)
    except HTTPException:
        # Это переход браузера из Google: вместо голого JSON — страница входа.
        return fail("too_many_requests")
    try:
        google = request.app.state.google_client.fetch_profile(code, saved["verifier"])
    except GoogleError:
        return fail()
    if google.email_verified is not True:
        return fail()

    account = db.scalar(
        select(OAuthAccount).where(
            OAuthAccount.provider == "google", OAuthAccount.provider_user_id == google.subject
        )
    )
    created = False
    if account is not None:
        user = account.user
    else:
        user = db.scalar(select(User).where(User.email == google.email))
        if user is None:
            created = True
            user = User(email=google.email, display_name=_display_name(google.name), locale=lang)
            db.add(user)
        elif user.email_verified_at is None:
            # Аккаунт с этим email не подтверждён — его мог создать кто угодно, зная
            # адрес. Владелец адреса — тот, кто вошёл через Google: чужой пароль и
            # сессии сбрасываем, чтобы создатель не остался в аккаунте.
            user.password_hash = None
            sessions.end_all_sessions(db, user)
        elif any(a.provider == "google" for a in user.oauth_accounts):
            # К аккаунту уже привязан другой Google-аккаунт.
            return fail()
        user.email_verified_at = user.email_verified_at or datetime.now(UTC)
        try:
            db.flush()
            db.add(
                OAuthAccount(user_id=user.id, provider="google", provider_user_id=google.subject)
            )
            db.flush()
        except IntegrityError:
            # Два одновременных возврата из Google для одного адреса: второй — неудача,
            # первый уже вошёл.
            db.rollback()
            return fail()
    response = RedirectResponse(f"{settings.frontend_url}{saved['next']}", status_code=302)
    _drop_google_state(response, settings)
    _replace_session(request, db, settings)
    tokens = sessions.start_session(db, settings, user)
    db.commit()
    sessions.set_auth_cookies(response, settings, tokens)
    count_auth(request, db, user, "signup" if created else "login", "google")
    return response
