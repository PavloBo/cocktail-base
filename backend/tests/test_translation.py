"""Этап 11: машинные черновики RU/UK и отчёт о доле переводов."""

import json
from argparse import ArgumentTypeError, Namespace
from collections.abc import Sequence

import httpx2 as httpx
import pytest
from sqlalchemy import insert, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.cli import positive_int, run_translate
from app.models import (
    CocktailTranslation,
    IngredientCategory,
    IngredientCategoryTranslation,
    IngredientTranslation,
)
from app.services.admin_jobs import IMPORT_LOCK_KEY
from app.translation import drafts
from app.translation.deepl import (
    FREE_URL,
    MAX_TEXTS,
    PRO_URL,
    DeepLTranslator,
    QuotaExceeded,
    TranslationError,
    base_url,
    batches,
    pause,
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
    ginger = make_ingredient(db, "ginger-x")
    make_ingredient(db, "honey-x")
    # Первый вызов (русские названия) проходит, второй — уже нет.
    translator = FakeTranslator(fail_after=1)
    report = draft_translations(db, translator, entities=["ingredient"], locales=["ru", "uk"])
    assert (report.stopped, report.stopped_by) == ("DeepL character quota exceeded", "quota")
    # Группа без описаний — один вызов, и она сохранена; украинская уже не началась.
    assert report.created["ingredient/ru"] >= 2
    assert report.created["ingredient/uk"] == 0
    assert (
        db.scalar(
            select(IngredientTranslation.name).where(
                IngredientTranslation.ingredient_id == ginger.id,
                IngredientTranslation.locale == "ru",
            )
        )
        == "[ru] Ginger-X"
    )
    assert "uk" not in ginger.translations


def test_max_characters_stops_before_sending(db: Session) -> None:
    make_ingredient(db, "rum-x")
    translator = FakeTranslator()
    report = draft_translations(db, translator, entities=["ingredient"], max_characters=1)
    assert translator.calls == []
    assert (report.stopped, report.stopped_by) == ("character limit 1 reached", "characters")


def test_max_characters_trims_the_group(db: Session) -> None:
    first = make_ingredient(db, "aaaa-x")
    second = make_ingredient(db, "bbbb-x")
    first.translations["en"].description = "x" * 20
    db.flush()
    pending = list(
        db.scalars(drafts._pending_query(drafts.KINDS["ingredient"], "ingredient", "ru", None))
    )
    # Лимит пропускает только первые записи, а не останавливает прогон целиком.
    before = pending[: pending.index(second.id)]
    budget = sum(
        len(db.get(type(first), id_).translations["en"].name)
        + len(db.get(type(first), id_).translations["en"].description or "")
        for id_ in before
    )
    report = draft_translations(
        db, FakeTranslator(), entities=["ingredient"], locales=["ru"], max_characters=budget
    )
    assert report.stopped_by == "characters"
    assert report.created["ingredient/ru"] == len(before)
    assert report.characters == budget
    assert "ru" in first.translations and "ru" not in second.translations


def test_limit_caps_records(db: Session) -> None:
    for slug in ("aa-x", "bb-x", "cc-x"):
        make_ingredient(db, slug)
    report = draft_translations(db, FakeTranslator(), entities=["ingredient"], limit=2)
    assert report.created == {"ingredient/ru": 2, "ingredient/uk": 2}


def test_translated_name_is_clipped_and_never_empty(db: Session) -> None:

    class Odd(FakeTranslator):
        def translate(self, texts: Sequence[str], locale: str, *, context: str) -> list[str]:
            super().translate(texts, locale, context=context)
            return ["" if locale == "ru" else "Я" * 500 for _ in texts]

    ingredient = make_ingredient(db, "long-x")
    draft_translations(db, Odd(), entities=["ingredient"])
    names = dict(
        db.execute(
            select(IngredientTranslation.locale, IngredientTranslation.name).where(
                IngredientTranslation.ingredient_id == ingredient.id
            )
        ).all()
    )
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
    assert pauses == [5, 2]  # 429 ждёт дольше, чем 5xx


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


def test_cli_translate_needs_key(db: Session, capsys: pytest.CaptureFixture[str]) -> None:
    from app.cli import run_translate

    args = Namespace(dry_run=False, locale=None, entity=None, limit=None, max_characters=None)
    assert run_translate(db, "", args) == 1
    assert "DEEPL_API_KEY" in capsys.readouterr().err


# --- Гонки с админкой и прочие случаи ---------------------------------------------


def test_translation_saved_in_admin_meanwhile_is_kept(db: Session) -> None:
    """Перевод, сохранённый, пока DeepL отвечает, не перезаписывается и не роняет прогон."""
    lime = make_ingredient(db, "race-lime")
    mint = make_ingredient(db, "race-mint")

    class Admin(FakeTranslator):
        def translate(self, texts: Sequence[str], locale: str, *, context: str) -> list[str]:
            if not self.calls:
                db.execute(
                    insert(IngredientTranslation).values(
                        ingredient_id=lime.id, locale=locale, name="Админ", is_reviewed=True
                    )
                )
            return super().translate(texts, locale, context=context)

    report = draft_translations(db, Admin(), entities=["ingredient"], locales=["ru"])
    db.expire_all()
    assert (lime.translations["ru"].name, lime.translations["ru"].is_reviewed) == ("Админ", True)
    assert mint.translations["ru"].name == "[ru] Race-Mint"
    assert report.skipped == 1
    assert report.stopped is None


def test_group_is_reread_before_sending(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """Перевод, появившийся между пачками, не отправляется в DeepL повторно."""
    monkeypatch.setattr(drafts, "GROUP_SIZE", 1)
    ids = [make_ingredient(db, slug).id for slug in ("reread-a", "reread-b")]

    class Admin(FakeTranslator):
        def translate(self, texts: Sequence[str], locale: str, *, context: str) -> list[str]:
            result = super().translate(texts, locale, context=context)
            if len(self.calls) == 1:
                # Пока переводится первая пачка, админ сохранил перевод для второй.
                db.execute(
                    insert(IngredientTranslation).values(
                        ingredient_id=ids[1], locale="ru", name="Админ"
                    )
                )
            return result

    translator = Admin()
    report = draft_translations(db, translator, entities=["ingredient"], locales=["ru"])
    assert "Reread-A" in sent(translator)
    assert "Reread-B" not in sent(translator)
    assert report.skipped == 1
    names = set(
        db.scalars(
            select(IngredientTranslation.name).where(
                IngredientTranslation.ingredient_id.in_(ids), IngredientTranslation.locale == "ru"
            )
        )
    )
    assert "Админ" in names


def test_cocktail_without_description_keeps_steps(db: Session) -> None:
    cocktail = make_cocktail(db, "steps-only", [make_ingredient(db, "steps-ice")])
    cocktail.translations["en"].instructions = ["Stir.", "Serve."]
    db.flush()
    draft_translations(db, FakeTranslator(), entities=["cocktail"], locales=["uk"])
    db.expire_all()
    uk = cocktail.translations["uk"]
    assert uk.description is None
    assert uk.instructions == ["[uk] Stir.", "[uk] Serve."]


def test_categories_only_on_request(db: Session) -> None:
    category = IngredientCategory(slug="mt-category")
    category.translations["en"] = IngredientCategoryTranslation(locale="en", name="Fizz")
    db.add(category)
    db.flush()

    translator = FakeTranslator()
    draft_translations(db, translator, locales=["ru"])
    assert "Fizz" not in sent(translator)

    draft_translations(db, translator, entities=["category"], locales=["ru"])
    db.expire_all()
    assert category.translations["ru"].name == "[ru] Fizz"
    assert any("category" in context for _, _, context in translator.calls)


def test_translator_required_unless_dry_run(db: Session) -> None:
    with pytest.raises(ValueError):
        draft_translations(db, None)


# --- CLI ------------------------------------------------------------------------


def translate_args(**overrides: object) -> Namespace:
    values: dict[str, object] = {
        "dry_run": True,
        "locale": ["ru"],
        "entity": ["ingredient"],
        "limit": None,
        "max_characters": None,
    }
    values.update(overrides)
    return Namespace(**values)


def test_cli_dry_run_prints_report(db: Session, capsys: pytest.CaptureFixture[str]) -> None:
    make_ingredient(db, "cli-x")
    assert run_translate(db, "", translate_args()) == 0
    out = capsys.readouterr().out
    assert "ingredient/ru    would translate" in out
    assert "translated" in out and "reviewed" in out


def test_cli_refuses_while_import_runs(
    db: Session, migrated_engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    with migrated_engine.connect() as other:
        other.execute(text("SELECT pg_advisory_lock(:key)"), {"key": IMPORT_LOCK_KEY})
        try:
            assert run_translate(db, "key:fx", translate_args(dry_run=False)) == 1
        finally:
            other.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": IMPORT_LOCK_KEY})
    assert "import is running" in capsys.readouterr().err


def test_cli_exit_codes(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    make_ingredient(db, "exit-x")

    def fake(fail: bool) -> type:
        class Fake(FakeTranslator):
            def __init__(self, key: str) -> None:
                super().__init__(fail_after=0 if fail else None)

            def close(self) -> None:
                pass

        return Fake

    monkeypatch.setattr("app.cli.DeepLTranslator", fake(fail=True))
    assert run_translate(db, "key", translate_args(dry_run=False)) == 1
    monkeypatch.setattr("app.cli.DeepLTranslator", fake(fail=False))
    assert run_translate(db, "key", translate_args(dry_run=False, max_characters=1)) == 0


def test_positive_int() -> None:
    assert positive_int("5") == 5
    for bad in ("0", "-1", "x"):
        with pytest.raises(ArgumentTypeError):
            positive_int(bad)


# --- Клиент: повторы и ошибки -----------------------------------------------------


def ok(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    return httpx.Response(200, json={"translations": [{"text": t.upper()} for t in body["text"]]})


def test_client_gives_up_after_retries() -> None:
    client, pauses = make_client(httpx.MockTransport(lambda request: httpx.Response(503)))
    with pytest.raises(TranslationError, match="503"):
        client.translate(["x"], "ru", context="")
    assert pauses == [1, 2, 4, 8]


def test_pause_respects_retry_after_and_is_longer_for_429() -> None:
    assert pause(httpx.Response(429, headers={"Retry-After": "7"}), 0) == 7
    assert pause(httpx.Response(429, headers={"Retry-After": "999"}), 0) == 60
    assert pause(httpx.Response(429), 1) == 10
    assert pause(httpx.Response(502), 1) == 2


def test_client_network_error_and_bad_json() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    client, pauses = make_client(httpx.MockTransport(down))
    with pytest.raises(TranslationError, match="unreachable"):
        client.translate(["x"], "ru", context="")
    assert len(pauses) == 4

    for response in (
        httpx.Response(200, content=b"not json"),
        httpx.Response(200, json={"translations": [{"text": None}]}),
    ):
        client, _ = make_client(httpx.MockTransport(lambda request, r=response: r))
        with pytest.raises(TranslationError, match="Unexpected"):
            client.translate(["x"], "ru", context="")


def test_client_splits_requests_and_keeps_order() -> None:
    requests: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(len(json.loads(request.content)["text"]))
        return ok(request)

    client, _ = make_client(httpx.MockTransport(handler))
    texts = [f"t{i}" for i in range(MAX_TEXTS + 3)]
    assert client.translate(texts, "ru", context="") == [text.upper() for text in texts]
    assert requests == [MAX_TEXTS, 3]
