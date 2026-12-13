"""Slug приватных записей: `<из названия>--u<id владельца>` (SPEC §12).

Часть после «--» есть только у приватных записей (CHECK в БД), поэтому они не
пересекаются с публичными и с чужими. Кириллица транслитерируется: иначе русское
название дало бы пустой slug.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import PRIVATE_SLUG_SEPARATOR
from app.importers.cocktaildb.mapping import slugify
from app.models import Cocktail, Ingredient

TRANSLIT = str.maketrans(
    {
        "а": "a", "б": "b", "в": "v", "г": "g", "ґ": "g", "д": "d", "е": "e", "є": "ye",
        "ё": "yo", "ж": "zh", "з": "z", "и": "i", "і": "i", "ї": "yi", "й": "y", "к": "k",
        "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
        "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
        "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    }
)  # fmt: skip

BASE_MAX_LENGTH = 60


def private_slug(
    db: Session, model: type[Cocktail] | type[Ingredient], name: str, owner_id: int
) -> str:
    """Свободный slug для новой приватной записи. Вызывать под lock_user: два
    одновременных создания с одним названием иначе выбрали бы один и тот же."""
    base = slugify(name.lower().translate(TRANSLIT))[:BASE_MAX_LENGTH].strip("-") or "item"
    suffix = f"{PRIVATE_SLUG_SEPARATOR}u{owner_id}"
    taken = set(db.scalars(select(model.slug).where(model.slug.like(f"{base}%{suffix}"))))
    candidate, number = base, 1
    while f"{candidate}{suffix}" in taken:
        number += 1
        candidate = f"{base}-{number}"
    return f"{candidate}{suffix}"
