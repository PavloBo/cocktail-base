"""Ошибки API с особым форматом ответа."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.services.catalog import AgeGateRequired

AGE_GATE_STATUS = 451  # Unavailable For Legal Reasons

AGE_GATE_RESPONSE = {
    AGE_GATE_STATUS: {
        "description": "Алкогольный контент: нужно подтверждение 18+ (include_alcoholic=true)",
        "content": {
            "application/json": {
                "example": {"detail": "Age confirmation required", "age_gate": True}
            }
        },
    },
    404: {"description": "Не найдено"},
}


async def age_gate_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=AGE_GATE_STATUS,
        content={"detail": "Age confirmation required", "age_gate": True},
    )


logger = logging.getLogger("app.errors")


async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Непредвиденная ошибка: в лог — подробности, клиенту — JSON без внутренностей."""
    logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AgeGateRequired, age_gate_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)
