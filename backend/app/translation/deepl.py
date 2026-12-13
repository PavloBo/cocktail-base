"""Клиент DeepL API (https://developers.deepl.com/docs/api-reference/translate).

Ключ бесплатного тарифа кончается на `:fx` и работает только с api-free.deepl.com,
платный — с api.deepl.com. Тексты уходят пачками: в одном запросе до 50 строк и
не больше ~100 КБ (лимит API — 128 КиБ). 429 и 5xx повторяются с паузой (для 429 —
дольше, с учётом `Retry-After`); 456
(кончилась месячная квота) — сразу `QuotaExceeded`: повторять бессмысленно.
"""

import json
import time
from collections.abc import Callable, Sequence

import httpx2 as httpx

FREE_URL = "https://api-free.deepl.com"
PRO_URL = "https://api.deepl.com"
MAX_TEXTS = 50
MAX_BYTES = 100 * 1024
RETRIES = 4
MAX_PAUSE = 60

# Коды языков DeepL: исходный — EN, целевые — RU и UK.
TARGETS = {"ru": "RU", "uk": "UK"}


class TranslationError(Exception):
    pass


class QuotaExceeded(TranslationError):
    """Месячный лимит символов исчерпан (HTTP 456)."""


def base_url(api_key: str) -> str:
    return FREE_URL if api_key.endswith(":fx") else PRO_URL


def batches(texts: Sequence[str]) -> list[list[int]]:
    """Индексы текстов, разложенные по запросам с учётом лимитов DeepL."""
    result: list[list[int]] = []
    current: list[int] = []
    size = 0
    for index, text in enumerate(texts):
        length = len(json.dumps(text, ensure_ascii=False).encode())
        if current and (len(current) >= MAX_TEXTS or size + length > MAX_BYTES):
            result.append(current)
            current, size = [], 0
        current.append(index)
        size += length
    if current:
        result.append(current)
    return result


def pause(response: httpx.Response, attempt: int) -> float:
    """Пауза перед повтором: `Retry-After`, если он есть; для 429 — дольше, чем для 5xx."""
    header = response.headers.get("Retry-After", "")
    if header.isdigit():
        return min(int(header), MAX_PAUSE)
    base = 5 if response.status_code == 429 else 1
    return min(base * 2**attempt, MAX_PAUSE)


class DeepLTranslator:
    def __init__(
        self,
        api_key: str,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_key:
            raise TranslationError("DEEPL_API_KEY is not set")
        self._client = httpx.Client(
            base_url=base_url(api_key),
            headers={"Authorization": f"DeepL-Auth-Key {api_key}"},
            timeout=60,
            transport=transport,
        )
        self._sleep = sleep
        # Сколько символов отправлено (DeepL считает исходный текст; context бесплатен).
        self.characters = 0

    def close(self) -> None:
        self._client.close()

    def translate(self, texts: Sequence[str], locale: str, *, context: str) -> list[str]:
        """Перевести с английского на `locale` (ru/uk), сохраняя порядок."""
        result = [""] * len(texts)
        for indexes in batches(texts):
            chunk = [texts[i] for i in indexes]
            for i, translated in zip(indexes, self._request(chunk, locale, context), strict=True):
                result[i] = translated
            self.characters += sum(len(text) for text in chunk)
        return result

    def _request(self, texts: list[str], locale: str, context: str) -> list[str]:
        body = {
            "text": texts,
            "source_lang": "EN",
            "target_lang": TARGETS[locale],
            "context": context,
            "preserve_formatting": True,
        }
        for attempt in range(RETRIES + 1):
            try:
                response = self._client.post("/v2/translate", json=body)
            except httpx.HTTPError as error:
                if attempt == RETRIES:
                    raise TranslationError(f"DeepL is unreachable: {error}") from error
                self._sleep(2**attempt)
                continue
            if response.status_code == 456:
                raise QuotaExceeded("DeepL character quota exceeded")
            if response.status_code == 429 or response.status_code >= 500:
                if attempt == RETRIES:
                    raise TranslationError(f"DeepL error {response.status_code}")
                self._sleep(pause(response, attempt))
                continue
            if response.status_code != 200:
                raise TranslationError(f"DeepL error {response.status_code}")
            try:
                translations = [item["text"] for item in response.json()["translations"]]
            except (KeyError, TypeError, ValueError) as error:
                raise TranslationError("Unexpected DeepL response") from error
            if not all(isinstance(text, str) for text in translations):
                raise TranslationError("Unexpected DeepL response")
            if len(translations) != len(texts):
                raise TranslationError("DeepL returned a different number of texts")
            return translations
        raise TranslationError("unreachable")  # pragma: no cover
