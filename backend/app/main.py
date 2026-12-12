from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health
from app.core.config import Settings, get_settings

CORS_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
CORS_HEADERS = ["Content-Type", "Accept-Language", "X-CSRF-Token"]


def create_app(settings: Settings | None = None) -> FastAPI:
    """Фабрика приложения. Запуск: uvicorn app.main:create_app --factory."""
    settings = settings or get_settings()
    app = FastAPI(title=settings.app_name)
    app.state.settings = settings

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=CORS_METHODS,
            allow_headers=CORS_HEADERS,
        )

    api = APIRouter(prefix="/api/v1")
    api.include_router(health.router)
    app.include_router(api)
    return app
