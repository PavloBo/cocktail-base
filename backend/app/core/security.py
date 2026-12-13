"""Пароли, подписанные токены и случайные секреты.

- Пароли — argon2id (argon2-cffi, параметры библиотеки по умолчанию).
- Токены (access, письма, состояние входа через Google) — JWT HS256 с полем `purpose`:
  токен одного назначения не подходит для другого.
- Refresh-токен — случайная строка; в базе хранится только его SHA-256.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()
# Хеш для сравнения, когда пользователя нет: время ответа не выдаёт, зарегистрирован ли email.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """Сверяет пароль; без хеша (вход только через Google) всё равно тратит то же время."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def password_fingerprint(password_hash: str | None) -> str:
    """Короткий отпечаток текущего пароля: ссылка сброса перестаёт работать после смены."""
    return hashlib.sha256((password_hash or "-").encode()).hexdigest()[:16]


def random_token() -> str:
    return secrets.token_urlsafe(32)


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def encode_token(secret: str, purpose: str, lifetime: timedelta, **claims: Any) -> str:
    now = datetime.now(UTC)
    payload = {"purpose": purpose, "iat": now, "exp": now + lifetime, **claims}
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def decode_token(secret: str, token: str, purpose: str) -> dict[str, Any] | None:
    """Проверенные поля токена или None (подпись, срок, назначение)."""
    try:
        payload = jwt.decode(
            token, secret, algorithms=[ALGORITHM], options={"require": ["exp", "purpose"]}
        )
    except jwt.PyJWTError:
        return None
    if payload.get("purpose") != purpose:
        return None
    return payload
