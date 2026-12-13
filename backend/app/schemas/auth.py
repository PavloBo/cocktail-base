import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.core.constants import LOCALES, SLUG_PATTERN, THEMES, UNITS_PREFERENCE

PASSWORD_MIN = 8
PASSWORD_MAX = 128


# Локальная часть — dot-atom (RFC 5322) без кавычек и комментариев: запятые, скобки,
# «<>», «;» и кавычки в заголовке To превращали бы один адрес в несколько получателей.
_LOCAL = re.compile(r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*")
# Домен — метки из букв (в том числе не латинских), цифр и дефисов, хотя бы одна точка.
_LABEL = r"[^\W_](?:[\w-]*[^\W_])?"
_DOMAIN = re.compile(rf"{_LABEL}(?:\.{_LABEL})+")


def _email(value: str) -> str:
    value = value.strip().lower()
    local, _, domain = value.partition("@")
    # Проверка формы, без попытки угадать «настоящесть» адреса: это решит письмо.
    if (
        len(local) > 64
        or not _LOCAL.fullmatch(local)
        or not _DOMAIN.fullmatch(domain)
        or "_" in domain
    ):
        raise ValueError("invalid email")
    return value


Email = Annotated[str, StringConstraints(max_length=254), AfterValidator(_email)]
Password = Annotated[str, StringConstraints(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)]
# Пароль при входе проверяется сверкой с хешем — его длину не ограничиваем снизу,
# только сверху (argon2 считает долго на огромных строках).
AnyPassword = Annotated[str, StringConstraints(min_length=1, max_length=PASSWORD_MAX)]
Token = Annotated[str, StringConstraints(min_length=10, max_length=2048)]


def no_control_chars(value: str, *, allow: str = "") -> str:
    """Без управляющих символов: NUL PostgreSQL в text не принимает (было бы 500),
    остальные в имени или заметке — мусор. ``allow`` — разрешённые (перевод строки)."""
    if any((ord(char) < 32 or ord(char) == 127) and char not in allow for char in value):
        raise ValueError("Control characters are not allowed")
    return value


DisplayName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
    AfterValidator(no_control_chars),
]
LocaleCode = Literal[LOCALES]  # type: ignore[valid-type]
Theme = Literal[THEMES]  # type: ignore[valid-type]
Units = Literal[UNITS_PREFERENCE]  # type: ignore[valid-type]
Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN, max_length=100)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(StrictModel):
    email: Email
    password: Password
    display_name: DisplayName | None = None
    locale: LocaleCode = "en"


class LoginRequest(StrictModel):
    email: Email
    password: AnyPassword


class EmailRequest(StrictModel):
    email: Email
    locale: LocaleCode = "en"


class TokenRequest(StrictModel):
    token: Token


class ResetPasswordRequest(StrictModel):
    token: Token
    password: Password


class ChangePasswordRequest(StrictModel):
    # Не нужен, если пароля ещё нет (вход только через Google): тогда он задаётся.
    current_password: AnyPassword | None = None
    new_password: Password


class DeleteAccountRequest(StrictModel):
    # Пароль — если он есть; иначе email аккаунта как подтверждение.
    password: AnyPassword | None = None
    email: Email | None = None


class ProfileUpdate(StrictModel):
    display_name: DisplayName | None = Field(default=None)
    locale: LocaleCode | None = None
    theme: Theme | None = None
    units: Units | None = None


class Profile(BaseModel):
    id: int
    email: str
    display_name: str | None
    role: str
    locale: str
    theme: str
    units: str
    email_verified: bool
    age_confirmed: bool
    has_password: bool
    providers: list[str]
    created_at: datetime


class SessionState(BaseModel):
    user: Profile | None
    # Access-токена нет или он истёк, но есть refresh-cookie: клиенту стоит
    # вызвать POST /auth/refresh (сам он httpOnly-cookie не видит).
    can_refresh: bool = False
    csrf_token: str
    # Настроен ли вход через Google (показывать ли кнопку).
    google: bool = False


class CsrfToken(BaseModel):
    csrf_token: str
