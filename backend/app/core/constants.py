"""Допустимые значения справочных полей (используются в моделях и CHECK-ограничениях)."""

LOCALES = ("ru", "uk", "en")
DEFAULT_LOCALE = "en"  # фолбэк для непереведённого контента

ROLES = ("user", "admin")
THEMES = ("auto", "light", "dark")
UNITS_PREFERENCE = ("ml", "oz")

# Способ приготовления коктейля
METHODS = ("build", "shake", "stir", "muddle", "blend", "layer")
# Тип бокала (закрытый список; значения из TheCocktailDB сопоставляются при импорте, этап 3)
GLASSES = (
    "rocks",
    "highball",
    "collins",
    "coupe",
    "martini",
    "margarita",
    "hurricane",
    "wine",
    "flute",
    "shot",
    "mug",
    "copper-mug",
    "tiki",
    "pint",
    "other",
)
# Единица количества в рецепте (закрытый список). Объём всегда хранится в мл;
# остальное — штучные и «кухонные» единицы. top — «долить доверху» (amount = NULL).
UNITS = (
    "ml",
    "g",
    "tsp",
    "tbsp",
    "dash",
    "drop",
    "splash",
    "pinch",
    "part",
    "piece",
    "slice",
    "wedge",
    "twist",
    "peel",
    "cube",
    "sprig",
    "leaf",
    "scoop",
    "top",
)
# Сложность приготовления: 1 — просто, 3 — сложно
DIFFICULTY_RANGE = (1, 3)

TAG_KINDS = ("flavor", "occasion", "style")


def sql_in(column: str, values: tuple[str, ...]) -> str:
    """SQL-выражение для CHECK: column IN ('a', 'b')."""
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"
