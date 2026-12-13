"""Ограничение частоты запросов (SPEC §12: auth — 5 попыток в минуту).

Счётчики в памяти процесса, скользящее окно. Для одного процесса uvicorn этого
достаточно; при нескольких воркерах или серверах нужен общий счётчик (Redis) —
это задача деплоя (этап 13).
"""

import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

# Самое длинное окно среди лимитов: старше него записи уже ничего не значат.
MAX_WINDOW = 3600.0


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window: float, *, record: bool = True) -> None:
        """Засчитывает попытку (`record=False` — только проверка); при превышении — 429."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - window:
                hits.popleft()
            if len(hits) >= limit:
                retry_after = math.ceil(hits[0] + window - now)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="too_many_requests",
                    headers={"Retry-After": str(max(retry_after, 1))},
                )
            if record:
                hits.append(now)
            elif not hits:
                del self._hits[key]
            # Ключей не больше, чем недавних клиентов: пустые очереди убираем.
            if len(self._hits) > 10_000:
                old = now - MAX_WINDOW
                for stale in [k for k, v in self._hits.items() if not v or v[-1] <= old]:
                    del self._hits[stale]

    def record(self, key: str) -> None:
        with self._lock:
            self._hits[key].append(time.monotonic())

    def forget(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_ip(request: Request) -> str:
    """Адрес клиента: адрес соединения или, за доверенным прокси, из X-Forwarded-For.

    X-Forwarded-For читается справа налево: правые записи добавили наши прокси,
    первая недоверенная — клиент. Левее неё всё мог подделать сам клиент.
    """
    peer = request.client.host if request.client else "unknown"
    trusted = request.app.state.settings.trusted_proxies
    if peer not in trusted:
        return peer
    hops = [hop.strip() for hop in request.headers.get("x-forwarded-for", "").split(",")]
    for hop in reversed(hops):
        if hop and hop not in trusted:
            return hop[:64]
    return peer


def limiter_of(request: Request) -> RateLimiter:
    return request.app.state.rate_limiter


def limit(request: Request, scope: str, *, per_minute: int = 5, key: str | None = None) -> None:
    """Попытка `scope` с IP клиента (и, если задан, с ключом — например, email)."""
    limiter = limiter_of(request)
    limiter.hit(f"{scope}:ip:{client_ip(request)}", per_minute, 60)
    if key:
        limiter.hit(f"{scope}:key:{key}", per_minute, 60)


class FailureLimit:
    """Неудачные попытки по ключу (email), с любых адресов.

    Считаются только неудачи и обнуляются успехом: иначе посторонний, перебирая
    пароли к чужому email, не давал бы владельцу войти и с верным паролем.
    """

    def __init__(self, request: Request, scope: str, key: str, limit: int, window: float) -> None:
        self.limiter = limiter_of(request)
        self.key = f"{scope}:fail:{key}"
        self.limit = limit
        self.window = window

    def check(self) -> None:
        self.limiter.hit(self.key, self.limit, self.window, record=False)

    def failed(self) -> None:
        self.limiter.record(self.key)

    def succeeded(self) -> None:
        self.limiter.forget(self.key)
