"""Этап 11: машинные черновики RU/UK и отчёт о доле переводов."""

import json
from collections.abc import Sequence

import httpx2 as httpx
import pytest
from sqlalchemy.orm import Session

from app.models import CocktailTranslation, IngredientTranslation
from app.translation.deepl import (
    FREE_URL,
    MAX_TEXTS,
    PRO_URL,
    DeepLTranslator,
    QuotaExceeded,
    TranslationError,
    base_url,
    batches,
)
from app.translation.drafts import coverage, draft_translations, format_coverage
from tests.factories import make_cocktail, make_ingredient, make_user


class FakeTranslator:
    """Помечает текст языком; может «кончиться» после N вызовов."""

    def __init__(self, fail_after: int | None = None) -> None:
        self.calls: list[tuple[list[str], str, str]] = []
        self.characters = 0
        self.fail_after = fail_after

    def translate(self, texts: Sequence[str], locale: str, *, context: str) -> list[str]:
        if self.fail_after is not None and len(self.calls) >= self.fail_after:
            raise QuotaExceeded("quota")
        self.calls.append((list(texts), locale, context))
        return [f"[{locale}] {text}" for text in texts]


def sent(translator: FakeTranslator) -> list[str]:
    return [text for texts, _, _ in translator.calls for text in texts]


# --- Черновики ------------------------------------------------------------------


def test_drafts_fill_missing_translations_only(db: Session) -> None:
    lime = make_ingredient(db, "lime-x")
    lime.translations["en"].description = "A citrus fruit."
    cocktail = make_cocktail(db, "daiquiri-x", [lime])
    cocktail.translations["en"].description = "Classic."
    cocktail.translations["en"].instructions = ["Shake.", "Strain."]
    # Готовый русский перевод не трогается, черновик появится только на украинском.
    cocktail.translations["ru"] = CocktailTranslation(
        locale="ru", name="Дайкири", instructions=["Взбить."], is_reviewed=True
    )
    db.flush()

    translator = FakeTranslator()
    report = draft_translations(db, translator, entities=["cocktail", "ingredient"])

    assert cocktail.translations["ru"].name == "Дайкири"
    uk = cocktail.translations["uk"]
    assert uk.name == "[uk] Daiquiri-X"
    assert uk.description == "[uk] Classic."
    assert uk.instructions == ["[uk] Shake.", "[uk] Strain."]
    assert uk.is_reviewed is False
    ru = lime.translations["ru"]
    assert (ru.name, ru.description, ru.is_reviewed) == (
        "[ru] Lime-X",
        "[ru] A citrus fruit.",
        False,
    )
    assert report.created["cocktail/uk"] >= 1
    assert "Дайкири" not in sent(translator)
    # Названия и текст идут с разным контекстом: название не переводится дословно.
    contexts = {context for _, _, context in translator.calls}
    assert any("name of a cocktail" in context for context in contexts)

    # Повторный запуск не переводит уже переведённое.
    again = FakeTranslator()
    draft_translations(db, again, entities=["cocktail", "ingredient"])
    assert "Daiquiri-X" not in sent(again)
    assert "Lime-X" not in sent(again)


def test_private_records_are_not_sent(db: Session) -> None:
    owner = make_user(db)
    secret = make_ingredient(db, "secret--syrup", owner=owner)
    make_cocktail(db, "my--secret", [secret], owner=owner)

    translator = FakeTranslator()
    draft_translations(db, translator, entities=["cocktail", "ingredient"])

    assert "Secret--Syrup" not in sent(translator)
    assert "My--Secret" not in sent(translator)
    assert "ru" not in secret.translations


def test_dry_run_counts_without_sending(db: Session) -> None:
    make_ingredient(db, "mint-x")
    report = draft_translations(db, None, entities=["ingredient"], locales=["ru"], dry_run=True)
    assert report.created["ingredient/ru"] >= 1
    assert report.characters >= len("Mint-X")
    assert "would translate" in report.summary()


def test_quota_stops_and_keeps_finished_groups(db: Session) -> None:
    make_ingredient(db, "ginger-x")
    make_ingredient(db, "honey-x")
    # Первый вызов (русские названия) проходит, второй — уже нет.
    translator = FakeTranslator(fail_after=1)
    report = draft_translations(db, translator, entities=["ingredient"], locales=["ru", "uk"])
    assert report.stopped == "DeepL character quota exceeded"
    # Группа без описаний — один вызов, и она сохранена; украинская уже не началась.
    assert report.created["ingredient/ru"] >= 2
    assert report.created["ingredient/uk"] == 0


def test_max_characters_stops_before_sending(db: Session) -> None:
    make_ingredient(db, "rum-x")
    translator = FakeTranslator()
    report = draft_translations(db, translator, entities=["ingredient"], max_characters=1)
    assert translator.calls == []
    assert report.stopped == "character limit 1 reached"


def test_limit_caps_records(db: Session) -> None:
    for slug in ("aa-x", "bb-x", "cc-x"):
        make_ingredient(db, slug)
    report = draft_translations(db, FakeTranslator(), entities=["ingredient"], limit=2)
    assert report.created == {"ingredient/ru": 2, "ingredient/uk": 2}


def test_translated_name_is_clipped_and_never_empty(db: Session) -> None:
    make_ingredient(db, "long-x")

    class Odd(FakeTranslator):
        def translate(self, texts: Sequence[str], locale: str, *, context: str) -> list[str]:
            super().translate(texts, locale, context=context)
            return ["" if locale == "ru" else "Я" * 500 for _ in texts]

    draft_translations(db, Odd(), entities=["ingredient"])
    names = {
        row.locale: row.name
        for row in db.query(IngredientTranslation).filter(
            IngredientTranslation.name.in_(["Long-X", "Я" * 150])
        )
    }
    assert names.get("ru") == "Long-X"  # пустой ответ → остаётся английское название
    assert names.get("uk") == "Я" * 150


# --- Отчёт ----------------------------------------------------------------------


def test_coverage_counts_translated_and_reviewed(db: Session) -> None:
    before = {(row.entity, row.locale): row for row in coverage(db)}
    ingredient = make_ingredient(db, "basil-x")
    ingredient.translations["ru"] = IngredientTranslation(
        locale="ru", name="Базилик", is_reviewed=True
    )
    make_ingredient(db, "sage-x")
    make_ingredient(db, "private--x", owner=make_user(db))
    db.flush()

    after = {(row.entity, row.locale): row for row in coverage(db)}
    ru, old_ru = after["ingredient", "ru"], before["ingredient", "ru"]
    assert ru.total - old_ru.total == 2  # приватный не считается
    assert ru.translated - old_ru.translated == 1
    assert ru.reviewed is not None and old_ru.reviewed is not None
    assert ru.reviewed - old_ru.reviewed == 1
    assert after["tag", "ru"].reviewed is None
    text = format_coverage(list(after.values()))
    assert "ingredient" in text and "%" in text


# --- Клиент DeepL ---------------------------------------------------------------


def make_client(
    handler: httpx.MockTransport, key: str = "key:fx"
) -> tuple[DeepLTranslator, list[float]]:
    pauses: list[float] = []
    return DeepLTranslator(key, transport=handler, sleep=pauses.append), pauses


def test_free_and_pro_keys_use_their_hosts() -> None:
    assert base_url("abc:fx") == FREE_URL
    assert base_url("abc") == PRO_URL
    with pytest.raises(TranslationError):
        DeepLTranslator("")


def test_batches_respect_count_and_size() -> None:
    assert [len(batch) for batch in batches(["a"] * (MAX_TEXTS + 1))] == [MAX_TEXTS, 1]
    big = "x" * 60_000
    assert batches([big, big, "a"]) == [[0], [1, 2]]


def test_client_sends_request_and_keeps_order() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = json.loads(request.content)
        return httpx.Response(
            200, json={"translations": [{"text": text.upper()} for text in body["text"]]}
        )

    client, _ = make_client(httpx.MockTransport(handler))
    assert client.translate(["one", "two"], "uk", context="ctx") == ["ONE", "TWO"]
    request = seen[0]
    assert str(request.url) == f"{FREE_URL}/v2/translate"
    assert request.headers["Authorization"] == "DeepL-Auth-Key key:fx"
    body = json.loads(request.content)
    assert (body["source_lang"], body["target_lang"], body["context"]) == ("EN", "UK", "ctx")
    assert client.characters == 6


def test_client_retries_rate_limit_then_succeeds() -> None:
    answers = iter([429, 503, 200])

    def handler(request: httpx.Request) -> httpx.Response:
        status = next(answers)
        if status != 200:
            return httpx.Response(status)
        return httpx.Response(200, json={"translations": [{"text": "ок"}]})

    client, pauses = make_client(httpx.MockTransport(handler))
    assert client.translate(["ok"], "ru", context="") == ["ок"]
    assert pauses == [1, 2]


def test_client_stops_on_quota_and_bad_key() -> None:
    client, pauses = make_client(httpx.MockTransport(lambda request: httpx.Response(456)))
    with pytest.raises(QuotaExceeded):
        client.translate(["x"], "ru", context="")
    assert pauses == []

    client, _ = make_client(httpx.MockTransport(lambda request: httpx.Response(403)))
    with pytest.raises(TranslationError, match="403"):
        client.translate(["x"], "ru", context="")


def test_client_rejects_mismatched_response() -> None:
    client, _ = make_client(
        httpx.MockTransport(lambda request: httpx.Response(200, json={"translations": []}))
    )
    with pytest.raises(TranslationError, match="different number"):
        client.translate(["x"], "ru", context="")


def test_cli_translate_needs_key(capsys: pytest.CaptureFixture[str]) -> None:
    from argparse import Namespace

    from app.cli import run_translate

    args = Namespace(dry_run=False, locale=None, entity=None, limit=None, max_characters=None)
    assert run_translate(None, "", args) == 1  # type: ignore[arg-type]
    assert "DEEPL_API_KEY" in capsys.readouterr().err
