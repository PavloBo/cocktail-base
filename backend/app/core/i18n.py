"""Выбор языка ответа и перевода контента."""

from collections.abc import Mapping
from typing import Protocol

from app.core.constants import DEFAULT_LOCALE, LOCALES


class HasLocale(Protocol):
    locale: str


def parse_accept_language(header: str | None) -> str | None:
    """Первый поддерживаемый язык из Accept-Language с учётом веса q.

    "uk-UA,uk;q=0.9,en;q=0.5" → "uk"; неподдерживаемые и q=0 пропускаются. Регион
    бывает и через подчёркивание ("uk_UA"); q больше 1 по стандарту не бывает —
    считается как 1, чтобы такой язык не перебивал остальные.
    """
    if not header:
        return None
    candidates: list[tuple[float, int, str]] = []
    for position, part in enumerate(header.split(",")):
        tag, _, params = part.strip().partition(";")
        weight = 1.0
        for param in params.split(";"):
            key, _, value = param.strip().partition("=")
            if key == "q":
                try:
                    weight = min(float(value), 1.0)
                except ValueError:
                    weight = 0.0
        language = tag.strip().lower().replace("_", "-").split("-")[0]
        if language in LOCALES and weight > 0:
            candidates.append((-weight, position, language))
    return min(candidates)[2] if candidates else None


def resolve_locale(lang: str | None, accept_language: str | None) -> str:
    """?lang= важнее Accept-Language; иначе язык по умолчанию."""
    if lang in LOCALES:
        return lang
    return parse_accept_language(accept_language) or DEFAULT_LOCALE


def pick_translation[T: HasLocale](
    translations: Mapping[str, T], locale: str
) -> tuple[T | None, bool]:
    """Перевод на нужный язык, иначе английский, иначе любой имеющийся.

    Возвращает (перевод, is_fallback). is_fallback=True, если язык не совпал.
    """
    if locale in translations:
        return translations[locale], False
    if DEFAULT_LOCALE in translations:
        return translations[DEFAULT_LOCALE], True
    for code in LOCALES:
        if code in translations:
            return translations[code], True
    return None, True


def pick_field[T: HasLocale](
    translations: Mapping[str, T], locale: str, field: str
) -> tuple[object | None, bool]:
    """Значение одного поля перевода с фолбэком по этому полю отдельно.

    Если в русском переводе есть название, но нет шагов, шаги берутся из английского
    (а не показывается пустой рецепт). Возвращает (значение, is_fallback).
    """
    for code in (locale, DEFAULT_LOCALE, *LOCALES):
        translation = translations.get(code)
        value = getattr(translation, field, None) if translation is not None else None
        if value:
            return value, code != locale
    return None, False


def pick_text(texts: Mapping[str, str] | None, locale: str) -> str | None:
    """То же для словарей вида {"ru": "...", "en": "..."} (например, Substitution.notes)."""
    if not texts:
        return None
    for code in (locale, DEFAULT_LOCALE, *LOCALES):
        if texts.get(code):
            return texts[code]
    return None
