import pytest

from app.core.i18n import parse_accept_language, pick_text, pick_translation, resolve_locale
from app.models import CocktailTranslation


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, None),
        ("", None),
        ("ru", "ru"),
        ("uk-UA,uk;q=0.9,en;q=0.5", "uk"),
        ("de-DE,de;q=0.9,en;q=0.8", "en"),
        ("en;q=0.5,ru;q=0.8", "ru"),
        ("ru;q=0,en", "en"),
        ("RU-ru", "ru"),
        ("fr, de", None),
        ("ru;q=abc,uk", "uk"),
        ("*", None),
        ("uk_UA", "uk"),  # регион через подчёркивание
        ("en;q=2,uk;q=1", "en"),  # q > 1 — как 1, порядок решает
        ("uk;q=1,en;q=5", "uk"),
    ],
)
def test_parse_accept_language(header: str | None, expected: str | None) -> None:
    assert parse_accept_language(header) == expected


def test_resolve_locale_priority() -> None:
    assert resolve_locale("uk", "ru") == "uk"
    assert resolve_locale(None, "ru-RU") == "ru"
    assert resolve_locale(None, None) == "en"
    assert resolve_locale(None, "de") == "en"


def test_pick_translation_fallbacks() -> None:
    ru = CocktailTranslation(locale="ru", name="Мохито")
    en = CocktailTranslation(locale="en", name="Mojito")
    assert pick_translation({"ru": ru, "en": en}, "ru") == (ru, False)
    assert pick_translation({"ru": ru, "en": en}, "uk") == (en, True)
    assert pick_translation({"ru": ru}, "en") == (ru, True)
    assert pick_translation({}, "en") == (None, True)


def test_pick_text() -> None:
    notes = {"ru": "Мягче", "en": "Softer"}
    assert pick_text(notes, "ru") == "Мягче"
    assert pick_text(notes, "uk") == "Softer"
    assert pick_text({"uk": "М'якше"}, "ru") == "М'якше"
    assert pick_text({}, "ru") is None
    assert pick_text(None, "ru") is None
