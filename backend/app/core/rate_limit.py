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


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window: float) -> None:
        """Засчитывает попытку; при превышении — 429 с Retry-After."""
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
            hits.append(now)
            # Ключей не больше, чем недавних клиентов: пустые очереди убираем.
            if len(self._hits) > 10_000:
                for stale in [k for k, v in self._hits.items() if not v or v[-1] <= now - window]:
                    del self._hits[stale]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_ip(request: Request) -> str:
    # Без доверенного прокси — адрес соединения. X-Forwarded-For подделывается клиентом.
    return request.client.host if request.client else "unknown"


def limit(request: Request, scope: str, *, per_minute: int = 5, key: str | None = None) -> None:
    """Попытка `scope` с IP клиента (и, если задан, с ключом — например, email)."""
    limiter: RateLimiter = request.app.state.rate_limiter
    limiter.hit(f"{scope}:ip:{client_ip(request)}", per_minute, 60)
    if key:
        limiter.hit(f"{scope}:key:{key}", per_minute, 60)
