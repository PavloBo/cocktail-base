"""Ограничение размера тела запроса.

API принимает только маленькие JSON (подбор по бару — до 100 slug, это ~3 КБ). Без
лимита анонимный клиент мог бы занимать воркер разбором мегабайтов: тело читается
в память целиком ещё до валидации. Лимит проверяется и по Content-Length, и по
фактически прочитанным байтам (chunked-тела без заголовка длины).
"""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 16 * 1024
# Админке нужны тела крупнее: коктейль на трёх языках с шагами (JSON) и фото.
# FastAPI разбирает JSON до зависимостей (то есть до проверки роли), поэтому
# увеличенный лимит — только запросам с cookie сессии: гость его не получит.
# Подделать cookie можно, но тогда это просто чуть больший лимит без доступа.
ADMIN_PREFIX = "/api/v1/admin/"
ADMIN_BODY_BYTES = 256 * 1024
UPLOAD_PATH = "/api/v1/admin/uploads"
UPLOAD_BODY_BYTES = 5 * 1024 * 1024
SESSION_COOKIE = "access_token"


def _has_cookie(scope: Scope, name: str) -> bool:
    prefix = f"{name}="
    for header, value in scope.get("headers", []):
        if header == b"cookie" and any(
            part.strip().startswith(prefix) for part in value.decode("latin-1").split(";")
        ):
            return True
    return False


def body_limit(scope: Scope, default: int) -> int:
    path = scope.get("path", "")
    if not path.startswith(ADMIN_PREFIX) or not _has_cookie(scope, SESSION_COOKIE):
        return default
    return UPLOAD_BODY_BYTES if path == UPLOAD_PATH else ADMIN_BODY_BYTES


class BodyTooLarge(Exception):
    pass


async def _reject(send: Send) -> None:
    body = b'{"detail":"Request body too large"}'
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        max_bytes = body_limit(scope, self.max_bytes)
        for name, value in scope.get("headers", []):
            if name == b"content-length":
                try:
                    too_large = int(value) > max_bytes
                except ValueError:
                    too_large = True
                if too_large:
                    await _reject(send)
                    return

        received = 0
        started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > max_bytes:
                    raise BodyTooLarge
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except BodyTooLarge:
            if not started:
                await _reject(send)
