"""Ошибки API с особым форматом ответа."""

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


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AgeGateRequired, age_gate_handler)
