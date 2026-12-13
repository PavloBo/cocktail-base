"""Регистрация, вход, сессии, CSRF, лимит попыток, сброс пароля, Google (этап 7)."""

import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, unquote, urlparse

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import AuthSession, OAuthAccount, User
from app.services.google import GoogleError, GoogleProfile
from app.services.mail import Mail

API = "/api/v1"
PASSWORD = "correct horse battery"


def outbox(client: TestClient) -> list[Mail]:
    return client.app.state.mailer.outbox  # type: ignore[attr-defined]


def csrf(client: TestClient) -> dict[str, str]:
    """Заголовок CSRF; cookie ставит GET /auth/csrf."""
    token = client.get(API + "/auth/csrf").json()["csrf_token"]
    return {"X-CSRF-Token": token}


def post(client: TestClient, path: str, json: dict | None = None, **kwargs):  # type: ignore[no-untyped-def]
    return client.post(API + path, json=json, headers=csrf(client), **kwargs)


def token_from(mail: Mail) -> str:
    match = re.search(r"token=(\S+)", mail.body)
    assert match, mail.body
    return unquote(match.group(1))


def make_verified(db: Session, email: str = "anna@example.com", password: str = PASSWORD) -> User:
    user = User(
        email=email, password_hash=hash_password(password), email_verified_at=datetime.now(UTC)
    )
    db.add(user)
    db.flush()
    return user


def login(client: TestClient, email: str = "anna@example.com", password: str = PASSWORD):  # type: ignore[no-untyped-def]
    return post(client, "/auth/login", {"email": email, "password": password})


# --- Регистрация и подтверждение -------------------------------------------------


def test_register_verify_and_login(db_client: TestClient, db: Session) -> None:
    response = post(
        db_client,
        "/auth/register",
        {"email": " Anna@Example.com ", "password": PASSWORD, "locale": "ru"},
    )
    assert response.status_code == 202
    user = db.scalar(select(User).where(User.email == "anna@example.com"))
    assert user is not None and user.email_verified_at is None
    assert user.password_hash != PASSWORD
    mail = outbox(db_client)[-1]
    assert mail.to == "anna@example.com"
    assert "/ru/verify-email?token=" in mail.body

    # Без подтверждения не войти.
    assert login(db_client).json() == {"detail": "email_not_verified"}

    verified = post(db_client, "/auth/verify-email", {"token": token_from(mail)})
    assert verified.status_code == 200
    assert verified.json()["email_verified"] is True
    assert db_client.get(API + "/me").json()["email"] == "anna@example.com"
    state = db_client.get(API + "/auth/me").json()
    assert state["user"]["email"] == "anna@example.com"


def test_cookies_are_http_only_and_scoped(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    response = login(db_client)
    cookies = response.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith("access_token="))
    refresh = next(c for c in cookies if c.startswith("refresh_token="))
    assert "HttpOnly" in access and "Path=/api" in access and "SameSite=lax" in access
    assert "HttpOnly" in refresh and "Path=/api/v1/auth" in refresh
    assert "SameSite=strict" in refresh
    assert "token" not in response.text  # токены — только в cookie


def test_register_existing_email_does_not_leak(db_client: TestClient, db: Session) -> None:
    user = make_verified(db)
    old_hash = user.password_hash
    response = post(db_client, "/auth/register", {"email": user.email, "password": "other pass"})
    assert response.status_code == 202
    assert response.json() == {"detail": "accepted"}
    db.refresh(user)
    assert user.password_hash == old_hash
    assert "уже" in outbox(db_client)[-1].body or "already" in outbox(db_client)[-1].body


def test_register_again_before_verification_keeps_password(
    db_client: TestClient, db: Session
) -> None:
    post(db_client, "/auth/register", {"email": "bob@example.com", "password": PASSWORD})
    user = db.scalar(select(User).where(User.email == "bob@example.com"))
    first_hash = user.password_hash
    # Второй регистрирующийся (может быть кем угодно) пароль не подменяет.
    post(db_client, "/auth/register", {"email": "bob@example.com", "password": "attacker pw"})
    db.refresh(user)
    assert user.password_hash == first_hash
    # Владелец ящика получает ссылку «задайте пароль»: она и подтверждает адрес.
    mail = outbox(db_client)[-1]
    assert "/reset-password?token=" in mail.body
    profile = post(
        db_client, "/auth/reset-password", {"token": token_from(mail), "password": "owner pw!"}
    ).json()
    assert profile["email_verified"] is True
    db_client.cookies.clear()
    assert login(db_client, "bob@example.com", "attacker pw").status_code == 401
    assert login(db_client, "bob@example.com", "owner pw!").status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "password": PASSWORD},
        {"email": "a@b", "password": PASSWORD},
        {"email": "a@example.com", "password": "short"},
        {"email": "a@example.com", "password": "x" * 129},
        {"email": "a@example.com", "password": PASSWORD, "role": "admin"},
        {"email": "a@example.com", "password": PASSWORD, "locale": "de"},
        # Символы, которые в заголовке To дают нескольких получателей.
        {"email": "a,b@example.com", "password": PASSWORD},
        {"email": "a(b@example.com", "password": PASSWORD},
        {"email": "a<b>@example.com", "password": PASSWORD},
        {"email": 'a"b@example.com', "password": PASSWORD},
        {"email": "a;b@example.com", "password": PASSWORD},
        {"email": "a..b@example.com", "password": PASSWORD},
        {"email": "a@exa_mple.com", "password": PASSWORD},
    ],
)
def test_register_validation(db_client: TestClient, body: dict) -> None:
    assert post(db_client, "/auth/register", body).status_code == 422


def test_verify_rejects_bad_tokens(db_client: TestClient, db: Session) -> None:
    assert post(db_client, "/auth/verify-email", {"token": "x" * 40}).status_code == 400
    # Токен сброса пароля не подтверждает email.
    user = make_verified(db, "carl@example.com")
    post(db_client, "/auth/forgot-password", {"email": user.email})
    reset = token_from(outbox(db_client)[-1])
    assert post(db_client, "/auth/verify-email", {"token": reset}).status_code == 400


def test_verify_link_signs_in_only_once(db_client: TestClient) -> None:
    post(db_client, "/auth/register", {"email": "fay@example.com", "password": PASSWORD})
    token = token_from(outbox(db_client)[-1])
    assert post(db_client, "/auth/verify-email", {"token": token}).status_code == 200
    stranger = TestClient(db_client.app)
    again = post(stranger, "/auth/verify-email", {"token": token})
    assert again.status_code == 400
    assert again.json() == {"detail": "already_verified"}
    assert "refresh_token" not in stranger.cookies


def test_verify_link_dies_with_password_change(db_client: TestClient, db: Session) -> None:
    post(db_client, "/auth/register", {"email": "gus@example.com", "password": PASSWORD})
    token = token_from(outbox(db_client)[-1])
    user = db.scalar(select(User).where(User.email == "gus@example.com"))
    user.password_hash = hash_password("another password")
    db.flush()
    assert post(db_client, "/auth/verify-email", {"token": token}).json() == {
        "detail": "invalid_token"
    }


def test_verify_token_with_bad_subject(db_client: TestClient) -> None:
    from app.core.security import encode_token

    secret = db_client.app.state.settings.jwt_secret.get_secret_value()  # type: ignore[attr-defined]
    token = encode_token(secret, "verify-email", timedelta(hours=1), sub="not-a-number")
    assert post(db_client, "/auth/verify-email", {"token": token}).status_code == 400


def test_resend_verification(db_client: TestClient) -> None:
    post(db_client, "/auth/register", {"email": "dana@example.com", "password": PASSWORD})
    post(db_client, "/auth/resend-verification", {"email": "dana@example.com"})
    post(db_client, "/auth/resend-verification", {"email": "nobody@example.com"})
    assert [m.to for m in outbox(db_client)] == ["dana@example.com", "dana@example.com"]


# --- Вход, выход, обновление ----------------------------------------------------


def test_wrong_password_and_unknown_email_look_the_same(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    wrong = login(db_client, password="wrong password")
    unknown = login(db_client, email="ghost@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "invalid_credentials"}


def test_google_only_user_cannot_log_in_with_password(db_client: TestClient, db: Session) -> None:
    user = make_verified(db)
    user.password_hash = None
    db.flush()
    assert login(db_client).status_code == 401


def test_logout_ends_session_immediately(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    login(db_client)
    access = db_client.cookies.get("access_token")
    assert post(db_client, "/auth/logout").status_code == 204
    assert db.scalar(select(AuthSession)) is None
    # Старый access-токен (ещё не истёкший) больше не работает.
    db_client.cookies.set("access_token", access, path="/api")
    assert db_client.get(API + "/me").status_code == 401


def test_refresh_rotates_and_detects_reuse(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    login(db_client)
    first = db_client.cookies.get("refresh_token")
    assert post(db_client, "/auth/refresh").status_code == 204
    second = db_client.cookies.get("refresh_token")
    assert second and second != first
    assert db_client.get(API + "/me").status_code == 200

    # Прежний токен сразу после ротации — гонка вкладок: 409, cookie не стираются
    # (новые уже у браузера от другой вкладки), сессия жива.
    thief = TestClient(db_client.app)
    thief.cookies.set("refresh_token", first, path="/api/v1/auth")
    race = post(thief, "/auth/refresh")
    assert race.status_code == 409
    assert race.json() == {"detail": "refresh_race"}
    assert "set-cookie" not in race.headers
    assert db.scalar(select(AuthSession)) is not None
    assert post(db_client, "/auth/refresh").status_code == 204
    third = db_client.cookies.get("refresh_token")

    # Позже — признак кражи: сессия удаляется, и владелец тоже выходит.
    session = db.scalar(select(AuthSession))
    session.rotated_at = datetime.now(UTC) - timedelta(minutes=5)
    db.flush()
    thief.cookies.set("refresh_token", second, path="/api/v1/auth")
    assert post(thief, "/auth/refresh").status_code == 401
    assert db.scalar(select(AuthSession)) is None
    assert third
    assert post(db_client, "/auth/refresh").status_code == 401


def test_refresh_reuse_detected_after_many_rotations(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    login(db_client)
    stolen = db_client.cookies.get("refresh_token")
    for _ in range(3):
        assert post(db_client, "/auth/refresh").status_code == 204
    thief = TestClient(db_client.app)
    thief.cookies.set("refresh_token", stolen, path="/api/v1/auth")
    assert post(thief, "/auth/refresh").status_code == 401
    # Токен отстал на несколько ротаций — всё равно кража: сессии больше нет.
    assert db.scalar(select(AuthSession)) is None
    assert db_client.get(API + "/me").status_code == 401


def test_refresh_with_unknown_or_malformed_token(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    login(db_client)
    for bad in ["no-dot-here", "unknown-family.secret", ".x", "x."]:
        other = TestClient(db_client.app)
        other.cookies.set("refresh_token", bad, path="/api/v1/auth")
        assert post(other, "/auth/refresh").status_code == 401
    # Чужие попытки не трогают живую сессию.
    assert post(db_client, "/auth/refresh").status_code == 204


def test_new_login_removes_expired_sessions(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    login(db_client)
    db.scalar(select(AuthSession)).expires_at = datetime.now(UTC) - timedelta(days=1)
    db.flush()
    login(TestClient(db_client.app))
    assert len(db.scalars(select(AuthSession)).all()) == 1


def test_refresh_without_cookie_or_expired(db_client: TestClient, db: Session) -> None:
    assert post(db_client, "/auth/refresh").status_code == 401
    make_verified(db)
    login(db_client)
    db.scalar(select(AuthSession)).expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.flush()
    assert post(db_client, "/auth/refresh").status_code == 401
    assert db_client.get(API + "/me").status_code == 401


def test_session_state_suggests_refresh(db_client: TestClient, db: Session) -> None:
    state = db_client.get(API + "/auth/me").json()
    assert state["user"] is None and state["can_refresh"] is False
    make_verified(db)
    login(db_client)
    db_client.cookies.delete("access_token", path="/api")
    state = db_client.get(API + "/auth/me").json()
    assert state["user"] is None and state["can_refresh"] is True


def test_access_token_cannot_be_forged(db_client: TestClient, db: Session) -> None:
    import jwt

    user = make_verified(db)
    forged = jwt.encode(
        {"purpose": "access", "sub": str(user.id), "sid": 1, "exp": 9999999999},
        "not-the-secret-but-long-enough-for-hs256-x",
        algorithm="HS256",
    )
    db_client.cookies.set("access_token", forged, path="/api")
    assert db_client.get(API + "/me").status_code == 401


# --- CSRF и лимит ----------------------------------------------------------------


def test_csrf_required_for_changes(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    body = {"email": "anna@example.com", "password": PASSWORD}
    assert db_client.post(API + "/auth/login", json=body).json() == {"detail": "csrf_failed"}
    csrf(db_client)  # cookie есть, заголовка нет
    assert db_client.post(API + "/auth/login", json=body).status_code == 403
    wrong = {"X-CSRF-Token": "something-else"}
    assert db_client.post(API + "/auth/login", json=body, headers=wrong).status_code == 403
    assert login(db_client).status_code == 200
    assert db_client.patch(API + "/me", json={"theme": "dark"}).status_code == 403
    # Подбор только читает данные — ему CSRF не нужен.
    assert db_client.post(API + "/match", json={"ingredients": []}).status_code == 200


def test_login_rate_limit(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    statuses = [login(db_client, password=f"wrong {n}").status_code for n in range(6)]
    assert statuses == [401] * 5 + [429]
    blocked = login(db_client)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


def forget_ips(client: TestClient) -> None:
    """Как будто следующий запрос — с другого адреса: сбрасываем только счётчики IP."""
    limiter = client.app.state.rate_limiter  # type: ignore[attr-defined]
    for key in [k for k in limiter._hits if ":ip:" in k]:
        del limiter._hits[key]


def test_rate_limit_per_email_across_addresses(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    for _ in range(10):
        login(db_client, password="wrong password")
        forget_ips(db_client)
    blocked = login(db_client)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 60


def test_successful_logins_do_not_count_against_email(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    for _ in range(12):
        assert login(db_client).status_code == 200
        forget_ips(db_client)
    # Неудачи до успешного входа обнуляются им.
    for _ in range(9):
        login(db_client, password="wrong password")
        forget_ips(db_client)
    assert login(db_client).status_code == 200
    forget_ips(db_client)
    for _ in range(9):
        login(db_client, password="wrong password")
        forget_ips(db_client)
    assert login(db_client).status_code == 200


# --- Сброс пароля ----------------------------------------------------------------


def test_forgot_and_reset_password(db_client: TestClient, db: Session) -> None:
    user = make_verified(db)
    other_device = TestClient(db_client.app)
    login(other_device)
    assert post(db_client, "/auth/forgot-password", {"email": "ghost@example.com"}).status_code == (
        202
    )
    assert outbox(db_client) == []
    post(db_client, "/auth/forgot-password", {"email": user.email, "locale": "uk"})
    mail = outbox(db_client)[-1]
    assert "/uk/reset-password?token=" in mail.body
    token = token_from(mail)

    response = post(db_client, "/auth/reset-password", {"token": token, "password": "brand new pw"})
    assert response.status_code == 200
    assert db_client.get(API + "/me").status_code == 200
    # Остальные устройства вышли; ссылка одноразовая.
    assert other_device.get(API + "/me").status_code == 401
    again = post(db_client, "/auth/reset-password", {"token": token, "password": "another pw!"})
    assert again.status_code == 400
    db_client.cookies.clear()
    assert login(db_client, password="brand new pw").status_code == 200


def test_reset_verifies_email(db_client: TestClient, db: Session) -> None:
    post(db_client, "/auth/register", {"email": "eve@example.com", "password": PASSWORD})
    post(db_client, "/auth/forgot-password", {"email": "eve@example.com"})
    token = token_from(outbox(db_client)[-1])
    profile = post(db_client, "/auth/reset-password", {"token": token, "password": "new password"})
    assert profile.json()["email_verified"] is True


# --- Google ----------------------------------------------------------------------


class FakeGoogle:
    def __init__(self, profile: GoogleProfile | None) -> None:
        self.profile = profile
        self.calls: list[tuple[str, str]] = []

    def fetch_profile(self, code: str, verifier: str) -> GoogleProfile:
        self.calls.append((code, verifier))
        if self.profile is None:
            raise GoogleError
        return self.profile


@pytest.fixture
def google(db_client: TestClient) -> TestClient:
    settings = db_client.app.state.settings  # type: ignore[attr-defined]
    db_client.app.state.settings = settings.model_copy(  # type: ignore[attr-defined]
        update={"google_client_id": "client-id", "google_client_secret": SecretStr("secret")}
    )
    return db_client


def google_flow(
    client: TestClient, profile: GoogleProfile | None, *, next_path: str = "/ru/bar"
) -> str:
    client.app.state.google_client = FakeGoogle(profile)  # type: ignore[attr-defined]
    start = client.get(
        API + "/auth/google/login",
        params={"lang": "ru", "next": next_path},
        follow_redirects=False,
    )
    assert start.status_code == 302
    query = parse_qs(urlparse(start.headers["location"]).query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"] == ["http://localhost:5173/api/v1/auth/google/callback"]
    back = client.get(
        API + "/auth/google/callback",
        params={"code": "auth-code", "state": query["state"][0]},
        follow_redirects=False,
    )
    assert back.status_code == 302
    return back.headers["location"]


def profile_of(email: str = "gina@example.com", *, verified: bool = True) -> GoogleProfile:
    return GoogleProfile(subject="google-123", email=email, email_verified=verified, name="Gina")


def test_google_creates_verified_user(google: TestClient, db: Session) -> None:
    assert google_flow(google, profile_of()) == "http://localhost:5173/ru/bar"
    me = google.get(API + "/me").json()
    assert me["email"] == "gina@example.com"
    assert me["email_verified"] and not me["has_password"]
    assert me["providers"] == ["google"]
    # Второй вход — тот же пользователь.
    google.cookies.clear()
    google_flow(google, profile_of())
    assert len(db.scalars(select(User)).all()) == 1


def test_google_links_verified_account(google: TestClient, db: Session) -> None:
    user = make_verified(db, "gina@example.com")
    google_flow(google, profile_of())
    assert google.get(API + "/me").json()["id"] == user.id
    assert user.password_hash is not None  # пароль остаётся


def test_google_takes_over_unverified_account(google: TestClient, db: Session) -> None:
    # Кто-то зарегистрировал чужой адрес, не имея к нему доступа.
    squatter = User(email="gina@example.com", password_hash=hash_password("squatter pw"))
    db.add(squatter)
    db.flush()
    google_flow(google, profile_of())
    db.refresh(squatter)
    assert squatter.password_hash is None
    assert squatter.email_verified_at is not None
    google.cookies.clear()
    assert login(google, "gina@example.com", "squatter pw").status_code == 401


@pytest.mark.parametrize(
    "profile", [profile_of(verified=False), None], ids=["unverified-email", "google-error"]
)
def test_google_failures_redirect_to_login(
    google: TestClient, profile: GoogleProfile | None
) -> None:
    assert google_flow(google, profile) == "http://localhost:5173/ru/login?error=google"
    assert google.get(API + "/me").status_code == 401


def test_google_long_name_is_trimmed(google: TestClient, db: Session) -> None:
    profile = GoogleProfile(
        subject="google-9", email="long@example.com", email_verified=True, name="  N " * 150
    )
    assert google_flow(google, profile) == "http://localhost:5173/ru/bar"
    user = db.scalar(select(User).where(User.email == "long@example.com"))
    assert user is not None and user.display_name and len(user.display_name) <= 100
    assert not user.display_name.startswith(" ")


def test_google_requires_boolean_email_verified(google: TestClient, db: Session) -> None:
    profile = GoogleProfile(
        subject="google-7",
        email="str@example.com",
        email_verified="true",  # type: ignore[arg-type]
        name=None,
    )
    assert google_flow(google, profile).endswith("/login?error=google")
    assert db.scalar(select(User).where(User.email == "str@example.com")) is None


def test_google_callback_without_state_cookie(google: TestClient) -> None:
    google.app.state.google_client = FakeGoogle(profile_of())  # type: ignore[attr-defined]
    back = google.get(
        API + "/auth/google/callback",
        params={"code": "auth-code", "state": "whatever"},
        follow_redirects=False,
    )
    assert back.headers["location"] == "http://localhost:5173/en/login?error=google"
    assert google.app.state.google_client.calls == []  # type: ignore[attr-defined]


def test_google_state_mismatch_and_open_redirect(google: TestClient) -> None:
    google.app.state.google_client = FakeGoogle(profile_of())  # type: ignore[attr-defined]
    google.get(API + "/auth/google/login", follow_redirects=False)
    bad = google.get(
        API + "/auth/google/callback",
        params={"code": "c", "state": "forged"},
        follow_redirects=False,
    )
    assert bad.headers["location"].endswith("/login?error=google")
    assert google.app.state.google_client.calls == []  # type: ignore[attr-defined]
    assert google_flow(google, profile_of(), next_path="//evil.example/x") == (
        "http://localhost:5173/ru"
    )


def test_google_disabled_without_client(db_client: TestClient) -> None:
    assert db_client.get(API + "/auth/google/login", follow_redirects=False).status_code == 404


# --- База ------------------------------------------------------------------------


def test_email_must_be_lowercase_in_db(db: Session) -> None:
    with pytest.raises(IntegrityError):
        db.execute(text("INSERT INTO users (email) VALUES ('Upper@Example.com')"))


def test_one_google_account_per_user(db: Session) -> None:
    user = make_verified(db)
    db.add(OAuthAccount(user_id=user.id, provider="google", provider_user_id="a"))
    db.flush()
    db.add(OAuthAccount(user_id=user.id, provider="google", provider_user_id="b"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_csrf_cookie_must_match_exactly(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    body = {"email": "anna@example.com", "password": PASSWORD}
    csrf(db_client)
    empty = {"X-CSRF-Token": ""}
    assert db_client.post(API + "/auth/login", json=body, headers=empty).status_code == 403
    # Исключение — только для точного пути подбора.
    near = db_client.post(API + "/matching", json={}, headers={})
    assert near.json() == {"detail": "csrf_failed"}


def test_register_race_on_same_email(
    db_client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Второй из одновременных запросов не видит первого при проверке и падает на
    # уникальности email: ответ тот же, что и для занятого адреса, а не 500.
    make_verified(db)
    real_scalar = db.scalar
    first = iter([None])
    monkeypatch.setattr(db, "scalar", lambda *a, **k: next(first, None) or real_scalar(*a, **k))
    response = post(
        db_client, "/auth/register", {"email": "anna@example.com", "password": PASSWORD}
    )
    assert response.status_code == 202
    monkeypatch.undo()
    assert len(db.scalars(select(User)).all()) == 1


def test_login_replaces_session_left_in_browser(db_client: TestClient, db: Session) -> None:
    make_verified(db)
    make_verified(db, "bob@example.com")
    login(db_client)
    login(db_client, "bob@example.com")
    # Сессия Анны из этого браузера закрыта, а не висит до истечения.
    owners = db.scalars(select(AuthSession.user_id)).all()
    assert owners == [db.scalar(select(User.id).where(User.email == "bob@example.com"))]


def test_google_rate_limit_redirects_to_login(
    google: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import HTTPException

    from app.api import auth as auth_api

    real_limit = auth_api.limit
    google_calls = iter([False, True])  # вход в Google пропускаем, возврат — 429

    def too_many(request: object, scope: str, **kwargs: object) -> None:
        if scope == "google" and next(google_calls):
            raise HTTPException(status_code=429, detail="too_many_requests")
        real_limit(request, scope, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(auth_api, "limit", too_many)
    location = google_flow(google, profile_of())
    assert location == "http://localhost:5173/ru/login?error=too_many_requests"
