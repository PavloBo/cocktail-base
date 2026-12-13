"""Запуск импорта TheCocktailDB из админки и загрузка фото.

Импорт идёт минуты (сотни запросов к источнику), поэтому запускается в фоновом
потоке; админка опрашивает статус. Одновременно — только один импорт.
"""

import secrets
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.importers.cocktaildb.importer import import_cocktaildb
from app.importers.cocktaildb.source import Source
from app.schemas.admin import ImportStatus


class ImportRunning(Exception):
    pass


class ImportJob:
    """Состояние импорта в памяти процесса (один воркер API — один импорт)."""

    def __init__(self, *, background: bool = True) -> None:
        self.background = background
        self._lock = threading.Lock()
        self.state: str = "idle"
        self.started_at: datetime | None = None
        self.finished_at: datetime | None = None
        self.summary: str | None = None

    def status(self) -> ImportStatus:
        with self._lock:
            return ImportStatus(
                state=self.state,  # type: ignore[arg-type]
                started_at=self.started_at,
                finished_at=self.finished_at,
                summary=self.summary,
            )

    def start(
        self,
        open_session: Callable[[], AbstractContextManager[Session]],
        make_source: Callable[[], Source],
    ) -> ImportStatus:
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
                report = import_cocktaildb(session, make_source())
                session.commit()
            state, summary = "done", report.summary()
        except Exception as exc:  # noqa: BLE001 — отчёт об ошибке для админки
            state, summary = "failed", f"{type(exc).__name__}: {exc}"[:2000]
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
