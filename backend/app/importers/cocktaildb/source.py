"""Загрузка данных TheCocktailDB с кешем на диске.

Бесплатный ключ «1» отдаёт коктейли поиском по первой букве (search.php?f=), а список
ингредиентов урезан до 100, поэтому ингредиенты запрашиваются по имени (search.php?i=).
Ответы кешируются в файлы: повторный импорт работает без сети (--offline).
"""

import hashlib
import json
import os
import string
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Protocol

IMAGE_HOST = "www.thecocktaildb.com"
API_ROOT = f"https://{IMAGE_HOST}/api/json/v1/1/"
IMAGE_ROOT = f"https://{IMAGE_HOST}/images/ingredients/"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # самый большой ответ (буква «s») ~100 КБ
USER_AGENT = "cocktail-base-importer/1.0"

Drink = dict[str, Any]
IngredientInfo = dict[str, Any]


class Source(Protocol):
    def drinks(self) -> list[Drink]: ...

    def ingredient(self, name: str) -> IngredientInfo | None: ...


class OfflineMiss(RuntimeError):
    """Режим --offline, а ответа нет в кеше."""


class SourceError(RuntimeError):
    """Источник ответил чем-то, что нельзя использовать."""


class _HttpsOnlyRedirects(urllib.request.HTTPRedirectHandler):
    """Редирект допускается только на https (без понижения до http)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        if urllib.parse.urlsplit(newurl).scheme != "https":
            raise SourceError(f"Refusing redirect to {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_HttpsOnlyRedirects)


class CocktailDBClient:
    def __init__(self, cache_dir: Path | None, *, offline: bool = False, delay: float = 0.1):
        self.cache_dir = cache_dir
        self.offline = offline
        self.delay = delay
        self.requests = 0

    def _cache_path(self, path: str) -> Path | None:
        if self.cache_dir is None:
            return None
        digest = hashlib.sha256(path.encode("utf-8")).hexdigest()[:24]
        return self.cache_dir / f"{digest}.json"

    def _read_cache(self, cache: Path | None) -> dict[str, Any] | None:
        if cache is None or not cache.exists():
            return None
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cache.unlink(missing_ok=True)  # оборванная запись — считаем, что кеша нет
            return None
        return data if isinstance(data, dict) else None

    def _write_cache(self, cache: Path, data: dict[str, Any]) -> None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, cache)  # атомарно: файл кеша либо целый, либо его нет

    def get(self, path: str) -> dict[str, Any]:
        cache = self._cache_path(path)
        cached = self._read_cache(cache)
        if cached is not None:
            return cached
        if self.offline:
            raise OfflineMiss(f"Not cached: {path}")
        request = urllib.request.Request(API_ROOT + path, headers={"User-Agent": USER_AGENT})
        with _opener.open(request, timeout=30) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
        self.requests += 1
        time.sleep(self.delay)  # вежливость к бесплатному API
        if len(body) > MAX_RESPONSE_BYTES:
            raise SourceError(f"Response too large: {path}")
        if not body.strip():
            return {}  # пустой ответ не кешируем: в следующий раз спросим снова
        try:
            data = json.loads(body.decode("utf-8"))
        except ValueError as error:
            raise SourceError(f"Not JSON: {path}") from error
        if not isinstance(data, dict):
            raise SourceError(f"Unexpected JSON: {path}")
        if cache is not None:
            self._write_cache(cache, data)
        return data

    def drinks(self) -> list[Drink]:
        found: dict[str, Drink] = {}
        for char in string.ascii_lowercase + string.digits:
            drinks = self.get(f"search.php?f={char}").get("drinks") or []
            for drink in drinks if isinstance(drinks, list) else []:
                if isinstance(drink, dict) and str(drink.get("idDrink", "")).isdigit():
                    found[str(drink["idDrink"])] = drink
        return sorted(found.values(), key=lambda d: int(d["idDrink"]))

    def ingredient(self, name: str) -> IngredientInfo | None:
        # Имя нормализуется: «7-Up» и «7-up» — один запрос и один файл кеша.
        key = " ".join(name.split()).lower()
        items = self.get("search.php?i=" + urllib.parse.quote(key)).get("ingredients") or []
        first = items[0] if isinstance(items, list) and items else None
        return first if isinstance(first, dict) else None


def ingredient_image_url(name: str) -> str:
    return f"{IMAGE_ROOT}{urllib.parse.quote(name)}-Medium.png"
