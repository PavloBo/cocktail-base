"""Запуск импорта TheCocktailDB из админки и загрузка фото.

Импорт идёт минуты (сотни запросов к источнику), поэтому запускается в фоновом
потоке; админка опрашивает статус. Одновременно — только один импорт: его держит
advisory-блокировка PostgreSQL на всю транзакцию импорта, так что и при нескольких
воркерах API (или запуске из консоли) второй не начнётся. Отчёт последнего запуска
хранится в памяти воркера, который его запускал; «идёт ли импорт» видят все.
Пока импорт идёт, правки контента в админке отклоняются (409 `import_running`):
импорт снимает слепок каталога в начале и пишет всё одной транзакцией в конце.
"""

import logging
import secrets
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.importers.cocktaildb.importer import import_cocktaildb
from app.importers.cocktaildb.source import Source
from app.schemas.admin import ImportStatus

logger = logging.getLogger(__name__)

# Ключ advisory-блокировки импорта (любое число, общее для всех процессов).
IMPORT_LOCK_KEY = 0x6472696E  # «drin»


class ImportRunning(Exception):
    pass


def import_locked(db: Session) -> bool:
    """Держит ли блокировку импорта другое соединение (импорт идёт где-то ещё)."""
    return bool(
        db.scalar(
            text(
                "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE locktype = 'advisory'"
                " AND classid = 0 AND objid = :key AND objsubid = 1 AND granted"
                " AND pid <> pg_backend_pid())"
            ),
            {"key": IMPORT_LOCK_KEY},
        )
    )


class ImportJob:
    """Состояние импорта в памяти процесса (один воркер API — один импорт)."""

    def __init__(self, *, background: bool = True) -> None:
        self.background = background
        self._lock = threading.Lock()
        self.state: str = "idle"
        self.started_at: datetime | None = None
        self.finished_at: datetime | None = None
        self.summary: str | None = None

    @property
    def running(self) -> bool:
        with self._lock:
            return self.state == "running"

    def status(self, db: Session | None = None) -> ImportStatus:
        with self._lock:
            status = ImportStatus(
                state=self.state,  # type: ignore[arg-type]
                started_at=self.started_at,
                finished_at=self.finished_at,
                summary=self.summary,
            )
        if status.state != "running" and db is not None and import_locked(db):
            # Импорт запущен другим воркером или из консоли: отчёта здесь нет.
            return ImportStatus(state="running", started_at=None, finished_at=None, summary=None)
        return status

    def start(
        self,
        open_session: Callable[[], AbstractContextManager[Session]],
        make_source: Callable[[], Source],
        db: Session | None = None,
    ) -> ImportStatus:
        if db is not None and import_locked(db):
            raise ImportRunning
        with self._lock:
            if self.state == "running":
                raise ImportRunning
            self.state = "running"
            self.started_at = datetime.now(UTC)
            self.finished_at = None
            self.summary = None
        if self.background:
            threading.Thread(
                target=self._run, args=(open_session, make_source), daemon=True
            ).start()
        else:
            self._run(open_session, make_source)
        return self.status()

    def _run(
        self,
        open_session: Callable[[], AbstractContextManager[Session]],
        make_source: Callable[[], Source],
    ) -> None:
        try:
            with open_session() as session:
                # Блокировка до конца транзакции: commit/rollback её снимает.
                if not session.scalar(select(func.pg_try_advisory_xact_lock(IMPORT_LOCK_KEY))):
                    raise ImportRunning
                report = import_cocktaildb(session, make_source())
                session.commit()
            state, summary = "done", report.summary()
        except ImportRunning:
            state, summary = "failed", "Another import is already running."
        except Exception as exc:  # noqa: BLE001 — отчёт об ошибке для админки
            # Подробности (SQL, параметры, адреса) — в журнал, админке — коротко.
            logger.exception("Admin import failed")
            message = str(exc).splitlines()[0] if str(exc) else ""
            state, summary = "failed", f"{type(exc).__name__}: {message}"[:300]
        with self._lock:
            self.state = state
            self.summary = summary
            self.finished_at = datetime.now(UTC)


# --- Фото -------------------------------------------------------------------

# Тип определяется по содержимому, а не по заголовку или имени: чужой HTML или
# SVG (скрипты) под видом картинки на нашем домене не сохранится.
SIGNATURES = (
    (b"\xff\xd8\xff", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
)


class BadImage(Exception):
    pass


def image_extension(data: bytes) -> str:
    for signature, extension in SIGNATURES:
        if data.startswith(signature):
            return extension
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    raise BadImage


def save_image(media_dir: Path, data: bytes) -> str:
    """Сохранить фото под случайным именем; вернуть адрес /media/<имя>."""
    if not data:
        raise BadImage
    extension = image_extension(data)
    media_dir.mkdir(parents=True, exist_ok=True)
    name = f"{secrets.token_hex(16)}.{extension}"
    (media_dir / name).write_bytes(data)
    return f"/media/{name}"
