"""Ошибки API с особым форматом ответа."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.request_log import request_id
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
    logger.error(
        "Unhandled error on %s %s",
        request.method,
        request.url.path,
        exc_info=exc,
        extra={"request_id": request_id(request.scope)},
    )
    # Этот обработчик Starlette вызывает снаружи всех middleware (ServerErrorMiddleware):
    # заголовки, которые они обычно добавляют, здесь ставятся сами.
    headers = {"X-Content-Type-Options": "nosniff"}
    rid = request_id(request.scope)
    if rid:
        headers["X-Request-ID"] = rid
    return JSONResponse(
        status_code=500, content={"detail": "Internal Server Error"}, headers=headers
    )


async def validation_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """422 без эха ввода: стандартный ответ FastAPI кладёт в detail весь полученный
    input, и большой мусорный запрос возвращался бы клиенту целиком."""
    assert isinstance(exc, RequestValidationError)
    errors = [
        {"type": error["type"], "loc": list(error["loc"]), "msg": error["msg"]}
        for error in exc.errors()[:20]
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AgeGateRequired, age_gate_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)
