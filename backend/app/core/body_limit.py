"""Ограничение размера тела запроса.

API принимает только маленькие JSON (подбор по бару — до 100 slug, это ~3 КБ). Без
лимита анонимный клиент мог бы занимать воркер разбором мегабайтов: тело читается
в память целиком ещё до валидации. Лимит проверяется и по Content-Length, и по
фактически прочитанным байтам (chunked-тела без заголовка длины).
"""

from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 16 * 1024
# Админке нужны тела крупнее: коктейль на трёх языках с шагами (JSON) и фото.
# Фото читается уже после проверки роли, JSON админки — небольшой.
ADMIN_PREFIX = "/api/v1/admin/"
ADMIN_BODY_BYTES = 256 * 1024
UPLOAD_PATH = "/api/v1/admin/uploads"
UPLOAD_BODY_BYTES = 5 * 1024 * 1024


def body_limit(path: str, default: int) -> int:
    if path == UPLOAD_PATH:
        return UPLOAD_BODY_BYTES
    if path.startswith(ADMIN_PREFIX):
        return ADMIN_BODY_BYTES
    return default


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
        max_bytes = body_limit(scope.get("path", ""), self.max_bytes)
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
