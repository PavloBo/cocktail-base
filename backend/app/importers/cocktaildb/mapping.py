"""Сопоставление данных TheCocktailDB с нашим каталогом.

Таблицы составлены по реальной выгрузке (441 коктейль, 300 ингредиентов, декабрь 2026).
Неизвестные значения не ломают импорт: бокал → other, тип ингредиента → категория
по ключевым словам или other.
"""

import re
import unicodedata
from decimal import Decimal

Names = dict[str, str]


def tr(ru: str, uk: str, en: str) -> Names:
    return {"ru": ru, "uk": uk, "en": en}


def normalize_name(name: str) -> str:
    """Ключ ингредиента: нижний регистр, одиночные пробелы («Lemon  Juice» = «lemon juice»)."""
    return " ".join(name.split()).lower()


def slugify(value: str) -> str:
    ascii_value = (
        unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii").lower()
    )
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_value).strip("-")
    return slug[:90] or "item"


# --- Ингредиенты ----------------------------------------------------------------

# Имя в TheCocktailDB → slug ингредиента из сида (чтобы не плодить дубли).
SYNONYMS: dict[str, str] = {
    "light rum": "white-rum",
    "white rum": "white-rum",
    "tequila": "tequila-blanco",
    "gin": "gin",
    "vodka": "vodka",
    "bourbon": "bourbon",
    "campari": "campari",
    "sweet vermouth": "sweet-vermouth",
    "triple sec": "triple-sec",
    "angostura bitters": "angostura-bitters",
    "soda water": "soda-water",
    "carbonated water": "soda-water",
    "club soda": "soda-water",
    "tonic water": "tonic-water",
    "ginger beer": "ginger-beer",
    "ginger ale": "ginger-ale",
    "coca-cola": "cola",
    "lemonade": "lemonade",
    "iced tea": "iced-tea",
    "lime juice": "lime-juice",
    "fresh lime juice": "lime-juice",
    "lemon juice": "lemon-juice",
    "fresh lemon juice": "lemon-juice",
    "orange juice": "orange-juice",
    "sugar syrup": "simple-syrup",
    "simple syrup": "simple-syrup",
    "grenadine": "grenadine",
    "mint": "mint",
    "lime": "lime",
    "lemon": "lemon",
    "orange": "orange",
    "maraschino cherry": "maraschino-cherry",
    "ice": "ice",
    "water": "water",
    "sugar": "sugar",
    "salt": "salt",
}

# Всегда есть дома: не учитываются как «недостающие» при подборе. Только безалкогольные.
BASIC = {"ice", "water", "sugar", "salt"}

# В источнике помечены как безалкогольные, хотя это не так (важно для гейта 18+).
# Значение — крепость, %.
ALCOHOLIC_OVERRIDES: dict[str, Decimal] = {
    "everclear": Decimal("95"),
    "benedictine": Decimal("40"),
    "lillet": Decimal("17"),
    "anis": Decimal("40"),  # анисовый ликёр; в источнике тип пуст и «No»
    "anisette": Decimal("25"),
    "dark creme de cacao": Decimal("25"),
    "firewater": Decimal("50"),
    "hot damn": Decimal("30"),
    "angostura bitters": Decimal("44.7"),
    "bitters": Decimal("44.7"),
    "orange bitters": Decimal("28"),
    "peychaud bitters": Decimal("35"),
}

# Категории, в которых безалкогольного не бывает: страховка для гейта 18+
# («при сомнении — алкогольный», SPEC §7), если источник ошибся с флагом.
ALWAYS_ALCOHOLIC_CATEGORIES = {"spirits", "liqueurs", "bitters", "wine-beer"}

# Типы, которые сами по себе означают алкоголь (на случай пустого strAlcohol).
ALCOHOLIC_TYPES = {
    "liqueur",
    "liquer",
    "rum",
    "vodka",
    "whiskey",
    "whisky",
    "liquor",
    "brandy",
    "wine",
    "spirit",
    "fortified wine",
    "beer",
    "bitter",
    "bitters",
    "aperitif",
    "sambuca",
    "cider",
    "gin",
    "schnapps",
    "stout",
}

# Категории, которых нет в сиде, — импорт создаёт их сам.
EXTRA_CATEGORIES: dict[str, tuple[int, Names]] = {
    "wine-beer": (25, tr("Вино и пиво", "Вино та пиво", "Wine & beer")),
    "dairy": (55, tr("Молочное и яйца", "Молочне та яйця", "Dairy & eggs")),
    "other": (90, tr("Прочее", "Інше", "Other")),
}

TYPE_CATEGORIES: dict[str, str] = {
    **dict.fromkeys(
        ["rum", "vodka", "whiskey", "whisky", "liquor", "brandy", "spirit", "gin"], "spirits"
    ),
    **dict.fromkeys(
        ["liqueur", "liquer", "aperitif", "sambuca", "schnapps", "cordial"], "liqueurs"
    ),
    **dict.fromkeys(["bitter", "bitters"], "bitters"),
    **dict.fromkeys(
        ["soft drink", "soda", "mineral", "mix", "mixer", "cola", "beverage", "water"], "mixers"
    ),
    **dict.fromkeys(["juice", "fruit juice"], "juices"),
    **dict.fromkeys(["syrup", "sweet"], "syrups"),
    **dict.fromkeys(["fruit", "flower", "herb", "garnish"], "garnish"),
    **dict.fromkeys(["cream", "milk"], "dairy"),
    **dict.fromkeys(["wine", "fortified wine", "beer", "cider", "stout"], "wine-beer"),
    **dict.fromkeys(["coffee", "tea", "sauce", "spice"], "other"),
}

# Если тип не указан (67 из 300) — по ключевым словам названия, по порядку.
NAME_CATEGORIES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"bitters"), "bitters"),
    (re.compile(r"juice|nectar"), "juices"),
    (re.compile(r"syrup|cordial|honey|kool-aid|jello"), "syrups"),
    (re.compile(r"cream|milk|egg|butter|yoghurt|yogurt"), "dairy"),
    (
        re.compile(r"cr[eè]me de|liqueur|anis|benedictine|lillet|hot damn|firewater|apfelkorn"),
        "liqueurs",
    ),
    (re.compile(r"everclear|rum|vodka|whisk|tequila|brandy"), "spirits"),
    (re.compile(r"soda|tonic|lemon\b.*bitter|bitter lemon|limeade|cola|tea"), "mixers"),
    (
        re.compile(
            r"apple|banana|berr|cherr|cucumber|kiwi|mango|olive|lemon peel|mint|orange|lime"
        ),
        "garnish",
    ),
]


def ingredient_category(name_key: str, source_type: str | None, is_basic: bool) -> str:
    if is_basic:
        return "basics"
    if source_type and source_type.strip().lower() in TYPE_CATEGORIES:
        return TYPE_CATEGORIES[source_type.strip().lower()]
    for pattern, category in NAME_CATEGORIES:
        if pattern.search(name_key):
            return category
    return "other"


def ingredient_is_alcoholic(
    name_key: str, source_alcohol: str | None, source_type: str | None
) -> bool:
    if name_key in ALCOHOLIC_OVERRIDES:
        return True
    if (source_alcohol or "").strip().lower() == "yes":
        return True
    return (source_type or "").strip().lower() in ALCOHOLIC_TYPES


def parse_abv(value: str | None) -> Decimal | None:
    match = re.search(r"\d+(?:[.,]\d+)?", value or "")
    if match is None:
        return None
    abv = Decimal(match.group().replace(",", "."))
    return abv if 0 <= abv <= 100 else None


# --- Коктейли --------------------------------------------------------------------

GLASS_MAP: dict[str, str] = {
    "cocktail glass": "martini",
    "martini glass": "martini",
    "nick and nora glass": "coupe",
    "coupe glass": "coupe",
    "whiskey sour glass": "coupe",
    "cordial glass": "coupe",
    "pousse cafe glass": "shot",
    "highball glass": "highball",
    "collins glass": "collins",
    "old-fashioned glass": "rocks",
    "whiskey glass": "rocks",
    "shot glass": "shot",
    "champagne flute": "flute",
    "margarita glass": "margarita",
    "margarita/coupette glass": "margarita",
    "hurricane glass": "hurricane",
    "wine glass": "wine",
    "white wine glass": "wine",
    "balloon glass": "wine",
    "brandy snifter": "wine",
    "coffee mug": "mug",
    "irish coffee cup": "mug",
    "copper mug": "copper-mug",
    "beer mug": "pint",
    "beer glass": "pint",
    "beer pilsner": "pint",
    "pint glass": "pint",
    "mason jar": "other",
    "jar": "other",
    "punch bowl": "other",
    "pitcher": "other",
    "parfait glass": "other",
}


def map_glass(value: str | None) -> tuple[str | None, bool]:
    """(наш бокал, известен ли он). Неизвестный → other, чтобы не потерять коктейль."""
    if not value or not value.strip():
        return None, True
    key = " ".join(value.split()).lower()
    if key in GLASS_MAP:
        return GLASS_MAP[key], True
    return "other", False


# Порядок важен: «muddle ... shake» — это shake.
METHOD_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bblend"), "blend"),
    (re.compile(r"\bshak(e|er|en|ing)"), "shake"),
    (re.compile(r"\blayer|\bfloat"), "layer"),
    (re.compile(r"\bmuddl"), "muddle"),
    (re.compile(r"\bstir"), "stir"),
]


def infer_method(instructions: str | None) -> str:
    text = (instructions or "").lower()
    for pattern, method in METHOD_PATTERNS:
        if pattern.search(text):
            return method
    return "build"


def infer_difficulty(method: str, line_count: int) -> int:
    if method in ("layer", "blend") or line_count >= 7:
        return 3
    if method in ("build", "stir") and line_count <= 3:
        return 1
    return 2


SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(])")


def split_steps(instructions: str | None) -> list[str]:
    """Абзац инструкций → шаги по предложениям."""
    text = " ".join((instructions or "").split())
    return [step.strip() for step in SENTENCE_RE.split(text) if step.strip()]


# Теги: создаются при импорте, если их нет в сиде.
EXTRA_TAGS: dict[str, tuple[str, Names]] = {
    "iba": ("style", tr("IBA", "IBA", "IBA")),
    "shot": ("style", tr("Шот", "Шот", "Shot")),
    "coffee": ("style", tr("С кофе или чаем", "З кавою або чаєм", "Coffee & tea")),
    "hot": ("occasion", tr("Согревающий", "Зігрівальний", "Warming")),
}

# Значения strTags (через запятую, в нижнем регистре) → наш тег.
SOURCE_TAGS: dict[str, str] = {
    "classic": "classic",
    "sour": "sour",
    "sweet": "sweet",
    "bitter": "bitter",
    "strong": "strong",
    "summer": "summer",
    "summertime": "summer",
    "party": "party",
    "fresh": "refreshing",
    "refreshing": "refreshing",
    "hot": "hot",
    "christmas": "hot",
    "iba": "iba",
    "contemporaryclassic": "classic",
}

CATEGORY_TAGS: dict[str, str] = {
    "shot": "shot",
    "punch / party drink": "party",
    "coffee / tea": "coffee",
}

CLASSIC_IBA = {"unforgettables", "contemporary classics"}


def drink_tags(category: str | None, iba: str | None, source_tags: str | None) -> list[str]:
    tags: list[str] = []
    if category and category.strip().lower() in CATEGORY_TAGS:
        tags.append(CATEGORY_TAGS[category.strip().lower()])
    if iba and iba.strip():
        tags.append("iba")
        if iba.strip().lower() in CLASSIC_IBA:
            tags.append("classic")
    for raw in (source_tags or "").split(","):
        key = re.sub(r"\s+", "", raw.strip().lower())
        if key in SOURCE_TAGS:
            tags.append(SOURCE_TAGS[key])
    return list(dict.fromkeys(tags))


# Примерная крепость ингредиента, если источник её не указал (для оценки крепости коктейля).
DEFAULT_ABV_BY_CATEGORY: dict[str, Decimal] = {
    "spirits": Decimal("40"),
    "liqueurs": Decimal("25"),
    "bitters": Decimal("40"),
    "wine-beer": Decimal("10"),
}

# Сколько воды добавляет лёд при приготовлении (доля от объёма).
# build/muddle — в бокале со льдом тает меньше, но тает.
DILUTION = {
    "shake": Decimal("1.25"),
    "stir": Decimal("1.2"),
    "blend": Decimal("1.4"),
    "build": Decimal("1.1"),
    "muddle": Decimal("1.15"),
}
# Безалкогольная жидкость без указанного объёма («Orange juice», «Coca-Cola to fill»).
LIQUID_CATEGORIES = {"mixers", "juices", "dairy"}

# «Долить доверху» и «часть» — для оценки крепости.
TOP_ML = Decimal("90")
PART_ML = Decimal("30")
