"""CSRF: double-submit token (SPEC §12).

Фронтенд получает токен в cookie `csrf_token` (читаемой из JS, `GET /auth/csrf`)
и повторяет его в заголовке `X-CSRF-Token` у каждого изменяющего запроса. Чужой
сайт cookie прочитать не может, поэтому подделать заголовок не сможет. Это второй
рубеж: cookie сессии и так `SameSite=Lax`.

Без проверки — только запросы, которые ничего не меняют (`POST /match` — подбор:
POST лишь из-за размера тела). Вошедшему подбор показывает и его рецепты, но чужой
сайт ответ прочитать не может (CORS), а cookie с него и так не уходят (SameSite).
`POST /events` — анонимная статистика через sendBeacon, который не умеет слать
заголовки; подделанное событие ничего не меняет у пользователя, частота ограничена.
"""

import hmac

from starlette.types import ASGIApp, Receive, Scope, Send

CSRF_COOKIE = "csrf_token"
CSRF_HEADER = b"x-csrf-token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
EXEMPT_PATHS = {"/api/v1/match", "/api/v1/events"}


def _cookie(scope: Scope, name: str) -> str | None:
    for header, value in scope.get("headers", []):
        if header != b"cookie":
            continue
        for part in value.decode("latin-1").split(";"):
            key, _, raw = part.strip().partition("=")
            if key == name:
                return raw
    return None


class CsrfMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] in SAFE_METHODS
            or not scope["path"].startswith("/api/")
            or scope["path"] in EXEMPT_PATHS
        ):
            await self.app(scope, receive, send)
            return
        cookie = _cookie(scope, CSRF_COOKIE)
        header = next(
            (value.decode("latin-1") for name, value in scope["headers"] if name == CSRF_HEADER),
            None,
        )
        if cookie and header and hmac.compare_digest(cookie, header):
            await self.app(scope, receive, send)
            return
        body = b'{"detail":"csrf_failed"}'
        await send(
            {
                "type": "http.response.start",
                "status": 403,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
