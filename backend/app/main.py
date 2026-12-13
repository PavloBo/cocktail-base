from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    admin,
    analytics,
    auth,
    cocktails,
    health,
    ingredients,
    match,
    me,
    media,
    personal,
    recipes,
    reference,
    search,
)
from app.api.errors import register_error_handlers
from app.core.body_limit import BodyLimitMiddleware
from app.core.config import Settings, get_settings
from app.core.csrf import CsrfMiddleware
from app.core.geo import open_country_lookup
from app.core.rate_limit import RateLimiter
from app.core.request_log import RequestLogMiddleware, configure_logging
from app.core.response_headers import ResponseHeadersMiddleware
from app.db.session import create_db_engine, create_session_factory
from app.services.admin_jobs import ImportJob
from app.services.google import GoogleClient
from app.services.mail import MemoryMailer, SmtpMailer

CORS_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
CORS_HEADERS = ["Content-Type", "Accept-Language", "X-CSRF-Token", "X-Viewer"]


def create_app(settings: Settings | None = None) -> FastAPI:
    """Фабрика приложения. Запуск: uvicorn app.main:create_app --factory."""
    settings = settings or get_settings()
    if settings.environment != "test":
        configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Engine не подключается к БД при создании: соединение открывается
        # при первом запросе, поэтому приложение стартует и без базы.
        engine = create_db_engine(settings)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.state.settings = settings
    app.state.rate_limiter = RateLimiter()
    # В тестах письма не уходят по SMTP, а складываются в app.state.mailer.outbox.
    app.state.mailer = MemoryMailer() if settings.environment == "test" else SmtpMailer(settings)
    app.state.google_client = GoogleClient(settings)
    app.state.geo = open_country_lookup(settings.geoip_db_path)
    # Импорт из админки: в тестах — синхронно, чтобы проверить результат сразу.
    app.state.import_job = ImportJob(background=settings.environment != "test")
    register_error_handlers(app)
    # Порядок: последний добавленный — внешний. CORS снаружи, чтобы и отказы
    # CSRF/лимита тела приходили с CORS-заголовками.
    app.add_middleware(BodyLimitMiddleware)
    app.add_middleware(CsrfMiddleware)
    app.add_middleware(ResponseHeadersMiddleware)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=CORS_METHODS,
            allow_headers=CORS_HEADERS,
            expose_headers=["X-Request-ID"],
        )
    # Самый внешний: в журнал попадают и отказы CORS/CSRF/лимита тела.
    app.add_middleware(RequestLogMiddleware)

    api = APIRouter(prefix="/api/v1")
    routers = (health, cocktails, ingredients, reference, search, match, auth, me)
    routers += (personal, recipes, admin)
    for router in routers:
        api.include_router(router.router)
    api.include_router(analytics.router)
    api.include_router(analytics.admin_router)
    app.include_router(api)
    app.include_router(media.router)
    return app
