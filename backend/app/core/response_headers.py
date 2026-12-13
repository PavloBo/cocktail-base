"""Общие заголовки ответов.

- `X-Content-Type-Options: nosniff` — браузер не угадывает тип (JSON и загруженные
  фото не исполнятся как HTML/скрипт).
- Язык ответа: зависимость `get_locale` кладёт его в `request.state.locale`, но
  заголовки, выставленные на `Response` в зависимости, теряются, если обработчик
  завершился ошибкой (404, 451). Здесь `Content-Language` и `Vary: Accept-Language`
  дописываются и таким ответам — иначе кеш мог бы отдать ошибку не на том языке.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class ResponseHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                locale = scope.get("state", {}).get("locale")
                if locale and "content-language" not in headers:
                    headers["Content-Language"] = locale
                if locale:
                    vary = [v.strip() for v in headers.get("vary", "").split(",") if v.strip()]
                    if "Accept-Language" not in vary:
                        headers["Vary"] = ", ".join([*vary, "Accept-Language"])
            await send(message)

        await self.app(scope, receive, send_with_headers)
