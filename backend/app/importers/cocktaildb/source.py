"""Загрузка данных TheCocktailDB с кешем на диске.

Бесплатный ключ «1» отдаёт коктейли поиском по первой букве (search.php?f=), а список
ингредиентов урезан до 100, поэтому ингредиенты запрашиваются по имени (search.php?i=).
Ответы кешируются в файлы: повторный импорт работает без сети (--offline).
"""

import hashlib
import json
import string
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Protocol

API_ROOT = "https://www.thecocktaildb.com/api/json/v1/1/"
IMAGE_ROOT = "https://www.thecocktaildb.com/images/ingredients/"
USER_AGENT = "cocktail-base-importer/1.0"

Drink = dict[str, Any]
IngredientInfo = dict[str, Any]


class Source(Protocol):
    def drinks(self) -> list[Drink]: ...

    def ingredient(self, name: str) -> IngredientInfo | None: ...


class OfflineMiss(RuntimeError):
    """Режим --offline, а ответа нет в кеше."""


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

    def get(self, path: str) -> dict[str, Any]:
        cache = self._cache_path(path)
        if cache is not None and cache.exists():
            return json.loads(cache.read_text(encoding="utf-8"))
        if self.offline:
            raise OfflineMiss(f"Not cached: {path}")
        request = urllib.request.Request(API_ROOT + path, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 (фиксированный https-адрес)
            body = response.read().decode("utf-8")
        data = json.loads(body) if body.strip() else {}
        self.requests += 1
        if cache is not None:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        time.sleep(self.delay)  # вежливость к бесплатному API
        return data

    def drinks(self) -> list[Drink]:
        found: dict[str, Drink] = {}
        for char in string.ascii_lowercase + string.digits:
            for drink in self.get(f"search.php?f={char}").get("drinks") or []:
                found[drink["idDrink"]] = drink
        return sorted(found.values(), key=lambda d: int(d["idDrink"]))

    def ingredient(self, name: str) -> IngredientInfo | None:
        items = self.get("search.php?i=" + urllib.parse.quote(name)).get("ingredients") or []
        return items[0] if items else None


def ingredient_image_url(name: str) -> str:
    return f"{IMAGE_ROOT}{urllib.parse.quote(name)}-Medium.png"
