"""Машинные черновики RU/UK для публичного контента и отчёт о доле переводов.

Черновик создаётся только там, где перевода на язык нет совсем: существующие
переводы (проверенные и нет) не трогаются, даже если админ сохранил их, пока идёт
прогон: каждая пачка перечитывается из базы прямо перед отправкой, а вставка идёт
через `INSERT … ON CONFLICT DO NOTHING`. Черновик коктейля и ингредиента помечается
`is_reviewed = false` — его правят и отмечают в админке. У категорий и тегов отметки
проверки нет, поэтому по умолчанию они не переводятся (только явным `--entity`).
Каждая пачка фиксируется отдельно: обрыв (кончилась квота, упала сеть) не теряет
уже сохранённое, а повторный запуск продолжит с места.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from sqlalchemy import Select, exists, func, select
from sqlalchemy.dialects.postgresql import insert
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
# Категории и теги без явного --entity не переводятся: их черновик сразу окончательный.
DEFAULT_ENTITIES = ("cocktail", "ingredient")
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

StopReason = Literal["characters", "quota", "error"]


@dataclass
class DraftReport:
    created: Counter[str] = field(default_factory=Counter)  # "cocktail/ru" → число
    characters: int = 0  # текст сохранённых (или, при dry-run, посчитанных) записей
    sent: int = 0  # реально отправлено в DeepL, включая пачку, оборванную ошибкой
    skipped: int = 0  # перевод появился во время прогона (например, из админки)
    stopped: str | None = None
    stopped_by: StopReason | None = None
    dry_run: bool = False

    def stop(self, reason: StopReason, message: str) -> "DraftReport":
        self.stopped_by, self.stopped = reason, message
        return self

    def summary(self) -> str:
        verb = "would translate" if self.dry_run else "translated"
        lines = [f"{key:16} {verb} {count}" for key, count in sorted(self.created.items())]
        lines.append(f"characters: {self.characters}")
        if not self.dry_run:
            lines.append(f"sent to DeepL: {self.sent}")
        if self.skipped:
            lines.append(f"skipped (translated meanwhile): {self.skipped}")
        if self.stopped:
            lines.append(f"stopped: {self.stopped}")
        return "\n".join(lines)


def _translated(kind: Kind, locale: str) -> Any:
    translation = kind.translation
    return exists().where(
        getattr(translation, kind.key) == kind.model.id, translation.locale == locale
    )


def _pending(kind: Kind, locale: str) -> Select[Any]:
    """Публичные записи с английским текстом и без перевода на `locale`."""
    stmt = select(kind.model).where(~_translated(kind, locale), _translated(kind, "en"))
    if kind.owned:
        stmt = stmt.where(is_public(kind.model))
    return stmt


def _pending_query(kind: Kind, entity: str, locale: str, limit: int | None) -> Select[Any]:
    """id записей, ожидающих перевода, в порядке обработки."""
    stmt = _pending(kind, locale).with_only_columns(kind.model.id)
    # Сначала то, что чаще видят: популярные коктейли.
    if entity == "cocktail":
        stmt = stmt.order_by(Cocktail.popularity.desc(), Cocktail.id)
    else:
        stmt = stmt.order_by(kind.model.id)
    return stmt.limit(limit)


def _content(entity: str, source: Any) -> list[str]:
    texts = [source.description] if source.description else []
    if entity == "cocktail":
        texts.extend(source.instructions)
    return texts


def _size(texts: Sequence[str]) -> int:
    return sum(len(text) for text in texts)


def _fitting(sizes: Sequence[int], max_characters: int | None, used: int) -> int:
    """Сколько первых записей пачки влезает в остаток лимита."""
    if max_characters is None:
        return len(sizes)
    total = used
    for count, size in enumerate(sizes):
        total += size
        if total > max_characters:
            return count
    return len(sizes)


def _clip(value: str, column: Any) -> str:
    length = getattr(column.type, "length", None)
    return value[:length] if length else value


def _row(
    entity: str, kind: Kind, record: Any, locale: str, name: str, content: list[str]
) -> dict[str, Any]:
    source = record.translations["en"]
    table = kind.translation.__table__
    row: dict[str, Any] = {
        kind.key: record.id,
        "locale": locale,
        "name": _clip(name.strip() or source.name, table.c.name),
    }
    if kind.has_content:
        content = list(content)
        description = content.pop(0).strip() if source.description else ""
        row["description"] = description or None
        row["is_reviewed"] = False  # машинный черновик: проверяется в админке
    if entity == "cocktail":
        steps = [step.strip() for step in content]
        row["instructions"] = [step for step in steps if step]
    return row


def draft_translations(
    session: Session,
    translator: Translator | None,
    *,
    locales: Sequence[str] = DRAFT_LOCALES,
    entities: Sequence[str] = DEFAULT_ENTITIES,
    limit: int | None = None,
    max_characters: int | None = None,
    dry_run: bool = False,
) -> DraftReport:
    """Перевести недостающее. `dry_run` ничего не отправляет: считает записи и символы.

    `limit` — не больше стольких записей на сущность и язык; `max_characters` —
    остановиться до того, как отправленный текст превысит этот объём (пачка
    урезается до того, что влезает).
    """
    if translator is None and not dry_run:
        raise ValueError("a translator is required unless dry_run is set")
    report = DraftReport(dry_run=dry_run)
    for entity in entities:
        kind = KINDS[entity]
        for locale in locales:
            ids = list(session.scalars(_pending_query(kind, entity, locale, limit)))
            for start in range(0, len(ids), GROUP_SIZE):
                group_ids = ids[start : start + GROUP_SIZE]
                # Перечитать пачку: перевод мог появиться (админка) или запись — исчезнуть.
                group = list(
                    session.scalars(
                        _pending(kind, locale)
                        .where(kind.model.id.in_(group_ids))
                        .options(selectinload(kind.model.translations))
                        .order_by(kind.model.id)
                        .execution_options(populate_existing=True)
                    )
                )
                group.sort(key=lambda record: group_ids.index(record.id))
                report.skipped += len(group_ids) - len(group)
                names = [record.translations["en"].name for record in group]
                contents = [
                    _content(entity, record.translations["en"]) if kind.has_content else []
                    for record in group
                ]
                sizes = [
                    len(name) + _size(texts) for name, texts in zip(names, contents, strict=True)
                ]
                # Пачка урезается до того, что влезает в лимит символов.
                fits = _fitting(sizes, max_characters, report.characters)
                stop_after = fits < len(group)
                if fits == 0 and group:
                    return report.stop("characters", f"character limit {max_characters} reached")
                group, names, contents, sizes = (
                    group[:fits],
                    names[:fits],
                    contents[:fits],
                    sizes[:fits],
                )
                if not group:
                    continue
                if dry_run:
                    report.characters += sum(sizes)
                    report.created[f"{entity}/{locale}"] += len(group)
                else:
                    assert translator is not None
                    before = translator.characters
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
                        report.sent += translator.characters - before
                        session.rollback()
                        return report.stop("quota", "DeepL character quota exceeded")
                    except TranslationError as error:
                        report.sent += translator.characters - before
                        session.rollback()
                        return report.stop("error", str(error))
                    report.sent += translator.characters - before
                    rows = []
                    position = 0
                    for record, name, texts in zip(group, translated_names, contents, strict=True):
                        part = translated_flat[position : position + len(texts)]
                        position += len(texts)
                        rows.append(_row(entity, kind, record, locale, name, part))
                    table = kind.translation.__table__
                    inserted = session.execute(
                        insert(table)
                        .values(rows)
                        .on_conflict_do_nothing(index_elements=[kind.key, "locale"])
                        .returning(table.c[kind.key])
                    ).all()
                    session.commit()
                    saved = {row[0] for row in inserted}
                    report.skipped += len(rows) - len(saved)
                    report.characters += sum(
                        size
                        for record, size in zip(group, sizes, strict=True)
                        if record.id in saved
                    )
                    report.created[f"{entity}/{locale}"] += len(saved)
                if stop_after:
                    return report.stop("characters", f"character limit {max_characters} reached")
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
