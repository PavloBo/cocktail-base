from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.core.constants import LOCALES, ROLES, THEMES, UNITS_PREFERENCE, sql_in
from app.db.base import Base, CreatedAtMixin, TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(sql_in("role", ROLES), name="role"),
        CheckConstraint(sql_in("locale", LOCALES), name="locale"),
        CheckConstraint(sql_in("theme", THEMES), name="theme"),
        CheckConstraint(sql_in("units", UNITS_PREFERENCE), name="units"),
        # Код хранит email в нижнем регистре; ограничение не даёт обойти это прямым SQL.
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Хранится в нижнем регистре (см. normalize_email), поэтому уникальность
    # обычного индекса означает уникальность без учёта регистра.
    email: Mapped[str] = mapped_column(String(320), unique=True)
    # NULL — пользователь входит только через Google.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    display_name: Mapped[str | None] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(16), default="user", server_default="user")
    locale: Mapped[str] = mapped_column(String(2), default="ru", server_default="ru")
    theme: Mapped[str] = mapped_column(String(8), default="auto", server_default="auto")
    units: Mapped[str] = mapped_column(String(2), default="ml", server_default="ml")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    age_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    oauth_accounts: Mapped[list["OAuthAccount"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )

    @validates("email")
    def normalize_email(self, _key: str, value: str) -> str:
        return value.strip().lower()

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


class OAuthAccount(CreatedAtMixin, Base):
    __tablename__ = "oauth_accounts"
    __table_args__ = (
        UniqueConstraint("provider", "provider_user_id"),
        # Один аккаунт провайдера на пользователя.
        UniqueConstraint("user_id", "provider"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    provider_user_id: Mapped[str] = mapped_column(String(255))

    user: Mapped[User] = relationship(back_populates="oauth_accounts")


class AuthSession(CreatedAtMixin, Base):
    """Сессия входа: одна на устройство/браузер. Refresh-токен — «семейство.секрет»:
    семейство постоянно для сессии, секрет меняется при каждом обновлении, в базе —
    только хеш токена. Предъявили токен семейства, но не текущий — его украли,
    сессия удаляется. Выход и смена пароля удаляют сессии."""

    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family: Mapped[str] = mapped_column(String(64), unique=True)
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    # Хеш прежнего токена: его повтор сразу после ротации — гонка вкладок, не кража.
    previous_hash: Mapped[str | None] = mapped_column(String(64))
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()
