"""Машинные черновики RU/UK для публичного контента и отчёт о доле переводов.

Черновик создаётся только там, где перевода на язык нет совсем: существующие
переводы (проверенные и нет) не трогаются. Черновик коктейля и ингредиента
помечается `is_reviewed = false` — его правят и отмечают в админке. Записи идут
пачками; каждая пачка фиксируется отдельно, поэтому обрыв (кончилась квота,
упала сеть) не теряет уже переведённое, а повторный запуск продолжит с места.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy import Select, exists, func, select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Cocktail,
    CocktailTranslation,
    Ingredient,
    IngredientCategory,
    IngredientCategoryTranslation,
    IngredientTranslation,
    Tag,
    TagTranslation,
)
from app.models.visibility import is_public
from app.translation.deepl import QuotaExceeded, TranslationError

DRAFT_LOCALES = ("ru", "uk")
ENTITIES = ("cocktail", "ingredient", "category", "tag")
GROUP_SIZE = 25

# Контекст для DeepL: сам не переводится и не оплачивается, но помогает с короткими
# строками — название коктейля не должно переводиться дословно.
NAME_CONTEXT = {
    "cocktail": "The name of a cocktail on a bartending website. Well-known cocktail names "
    "keep their usual form; proper names are transliterated, not translated word for word.",
    "ingredient": "The name of a drink ingredient (spirit, liqueur, wine, juice, syrup, "
    "fruit or garnish) in a cocktail recipe.",
    "category": "A category of cocktail ingredients on a bartending website.",
    "tag": "A tag describing cocktails: flavor, occasion or style.",
}
CONTENT_CONTEXT = {
    "cocktail": "The description and preparation steps of a cocktail recipe.",
    "ingredient": "The description of a drink ingredient on a cocktail website.",
}


class Translator(Protocol):
    characters: int

    def translate(self, texts: Sequence[str], locale: str, *, context: str) -> list[str]: ...


@dataclass(frozen=True)
class Kind:
    model: Any
    translation: Any
    key: str  # внешний ключ в таблице переводов
    has_content: bool
    owned: bool  # есть owner_id (приватные записи пропускаются)


KINDS = {
    "cocktail": Kind(Cocktail, CocktailTranslation, "cocktail_id", True, True),
    "ingredient": Kind(Ingredient, IngredientTranslation, "ingredient_id", True, True),
    "category": Kind(
        IngredientCategory, IngredientCategoryTranslation, "category_id", False, False
    ),
    "tag": Kind(Tag, TagTranslation, "tag_id", False, False),
}


@dataclass
class DraftReport:
    created: Counter[str] = field(default_factory=Counter)  # "cocktail/ru" → число
    characters: int = 0
    stopped: str | None = None
    dry_run: bool = False

    def summary(self) -> str:
        verb = "would translate" if self.dry_run else "translated"
        lines = [f"{key:16} {verb} {count}" for key, count in sorted(self.created.items())]
        lines.append(f"characters: {self.characters}")
        if self.stopped:
            lines.append(f"stopped: {self.stopped}")
        return "\n".join(lines)


def _translated(kind: Kind, locale: str) -> Any:
    translation = kind.translation
    return exists().where(
        getattr(translation, kind.key) == kind.model.id, translation.locale == locale
    )


def _pending(kind: Kind, entity: str, locale: str) -> Select[Any]:
    """Публичные записи с английским текстом и без перевода на `locale`."""
    stmt = (
        select(kind.model)
        .where(~_translated(kind, locale), _translated(kind, "en"))
        .options(selectinload(kind.model.translations))
    )
    if kind.owned:
        stmt = stmt.where(is_public(kind.model))
    # Сначала то, что чаще видят: популярные коктейли.
    if entity == "cocktail":
        stmt = stmt.order_by(Cocktail.popularity.desc(), Cocktail.id)
    else:
        stmt = stmt.order_by(kind.model.id)
    return stmt


def _content(entity: str, source: Any) -> list[str]:
    texts = [source.description] if source.description else []
    if entity == "cocktail":
        texts.extend(source.instructions)
    return texts


def _clip(value: str, column: Any) -> str:
    length = getattr(column.type, "length", None)
    return value[:length] if length else value


def _add(entity: str, kind: Kind, record: Any, locale: str, name: str, content: list[str]) -> None:
    source = record.translations["en"]
    translation = kind.translation(locale=locale)
    translation.name = _clip(name.strip() or source.name, kind.translation.__table__.c.name)
    if kind.has_content:
        description = content.pop(0).strip() if source.description else None
        translation.description = description or None
        translation.is_reviewed = False  # машинный черновик: проверяется в админке
    if entity == "cocktail":
        steps = [step.strip() for step in content]
        translation.instructions = [step for step in steps if step]
    record.translations[locale] = translation


def draft_translations(
    session: Session,
    translator: Translator | None,
    *,
    locales: Sequence[str] = DRAFT_LOCALES,
    entities: Sequence[str] = ENTITIES,
    limit: int | None = None,
    max_characters: int | None = None,
    dry_run: bool = False,
) -> DraftReport:
    """Перевести недостающее. `dry_run` ничего не отправляет: считает записи и символы.

    `limit` — не больше стольких записей на сущность и язык; `max_characters` —
    остановиться до того, как отправленный текст превысит этот объём.
    """
    report = DraftReport(dry_run=dry_run)
    for entity in entities:
        kind = KINDS[entity]
        for locale in locales:
            records = list(session.scalars(_pending(kind, entity, locale).limit(limit)))
            for start in range(0, len(records), GROUP_SIZE):
                group = records[start : start + GROUP_SIZE]
                names = [record.translations["en"].name for record in group]
                contents = [
                    _content(entity, record.translations["en"]) if kind.has_content else []
                    for record in group
                ]
                size = sum(len(text) for text in names) + sum(
                    len(text) for texts in contents for text in texts
                )
                if max_characters is not None and report.characters + size > max_characters:
                    report.stopped = f"character limit {max_characters} reached"
                    return report
                if dry_run or translator is None:
                    report.characters += size
                    report.created[f"{entity}/{locale}"] += len(group)
                    continue
                try:
                    translated_names = translator.translate(
                        names, locale, context=NAME_CONTEXT[entity]
                    )
                    flat = [text for texts in contents for text in texts]
                    translated_flat = (
                        translator.translate(flat, locale, context=CONTENT_CONTEXT[entity])
                        if flat
                        else []
                    )
                except QuotaExceeded:
                    report.stopped = "DeepL character quota exceeded"
                    return report
                except TranslationError as error:
                    report.stopped = str(error)
                    return report
                position = 0
                for record, name, texts in zip(group, translated_names, contents, strict=True):
                    part = translated_flat[position : position + len(texts)]
                    position += len(texts)
                    _add(entity, kind, record, locale, name, list(part))
                session.commit()
                report.characters += size
                report.created[f"{entity}/{locale}"] += len(group)
    return report


# --- Отчёт ---------------------------------------------------------------------


@dataclass(frozen=True)
class CoverageRow:
    entity: str
    locale: str
    total: int
    translated: int
    reviewed: int | None  # у категорий и тегов отметки проверки нет

    @property
    def percent(self) -> float:
        return 100.0 * self.translated / self.total if self.total else 100.0


def coverage(session: Session, locales: Sequence[str] = DRAFT_LOCALES) -> list[CoverageRow]:
    """Доля публичных записей, у которых есть перевод (и проверенный перевод) на язык."""
    rows = []
    for entity, kind in KINDS.items():
        base = select(func.count()).select_from(kind.model)
        if kind.owned:
            base = base.where(is_public(kind.model))
        total = session.scalar(base) or 0
        for locale in locales:
            translated = session.scalar(base.where(_translated(kind, locale))) or 0
            reviewed = None
            if kind.has_content:
                translation = kind.translation
                reviewed_exists = exists().where(
                    getattr(translation, kind.key) == kind.model.id,
                    translation.locale == locale,
                    translation.is_reviewed.is_(True),
                )
                reviewed = session.scalar(base.where(reviewed_exists)) or 0
            rows.append(CoverageRow(entity, locale, total, translated, reviewed))
    return rows


def format_coverage(rows: Sequence[CoverageRow]) -> str:
    lines = [f"{'entity':12} {'locale':6} {'translated':>16} {'reviewed':>10}"]
    for row in rows:
        reviewed = "-" if row.reviewed is None else str(row.reviewed)
        translated = f"{row.translated}/{row.total} {row.percent:5.1f}%"
        lines.append(f"{row.entity:12} {row.locale:6} {translated:>16} {reviewed:>10}")
    return "\n".join(lines)
