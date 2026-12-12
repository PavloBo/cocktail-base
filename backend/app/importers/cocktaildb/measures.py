"""Разбор количеств TheCocktailDB («1 1/2 oz», «Juice of 1/2», «2-3 cl», «Top up with»).

Объём переводится в мл (1 oz = 30 мл — барный стандарт, чтобы при обратном пересчёте
получались круглые унции), остальное — в единицы из UNITS. Исходная запись всегда
сохраняется в amount_text, поэтому неразобранное не теряется.
"""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

UNICODE_FRACTIONS = {"½": " 1/2", "¼": " 1/4", "¾": " 3/4", "⅓": " 1/3", "⅔": " 2/3", "⅛": " 1/8"}

# слово → (единица, множитель к количеству)
UNIT_WORDS: dict[str, tuple[str, Fraction]] = {}


def _add(unit: str, factor: int | Fraction, *words: str) -> None:
    for word in words:
        UNIT_WORDS[word] = (unit, Fraction(factor))


_add("ml", 1, "ml", "milliliter", "milliliters", "millilitre", "millilitres")
_add("ml", 30, "oz", "ounce", "ounces")
_add("ml", 10, "cl", "centiliter", "centilitre")
_add("ml", 100, "dl", "deciliter", "decilitre")
_add("ml", 1000, "l", "liter", "liters", "litre", "litres")
_add("ml", 45, "shot", "shots", "jigger", "jiggers")
_add("ml", 25, "measure", "measures")
_add("ml", 240, "cup", "cups")
_add("ml", 473, "pint", "pints")
_add("ml", 946, "qt", "quart", "quarts")
_add("ml", 3785, "gal", "gallon", "gallons")
_add("ml", 750, "fifth")
_add("ml", 330, "can", "cans")
_add("g", 1, "g", "gr", "gram", "grams")
_add("tsp", 1, "tsp", "teaspoon", "teaspoons")
_add("tbsp", 1, "tbsp", "tblsp", "tablespoon", "tablespoons")
_add("dash", 1, "dash", "dashes")
_add("drop", 1, "drop", "drops")
_add("splash", 1, "splash", "splashes")
_add("pinch", 1, "pinch", "pinches")
_add("part", 1, "part", "parts")
_add("slice", 1, "slice", "slices")
_add("wedge", 1, "wedge", "wedges")
_add("twist", 1, "twist", "twists")
_add("peel", 1, "peel", "peels", "zest")
_add("cube", 1, "cube", "cubes")
_add("sprig", 1, "sprig", "sprigs")
_add("leaf", 1, "leaf", "leaves")
_add("scoop", 1, "scoop", "scoops")
_add("piece", 1, "piece", "pieces", "whole", "chunk", "chunks", "stick", "sticks", "pod", "pods")

# Единицы, которые без числа означают «одна штука»: «Dash», «Splash».
COUNTABLE_ALONE = {"dash", "splash", "pinch", "drop", "twist", "slice", "wedge", "sprig"}

TOP_PHRASES = ("top up", "top", "fill to top", "fill", "full glass", "to fill")
TOP_WORD_RE = re.compile(r"\b(fill|top up|top with)\b")
GARNISH_WORDS = ("garnish", "optional")

# Порядок важен: «1 1/2» и «1/2» должны совпасть раньше, чем просто «1».
NUMBER = r"\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?"
AMOUNT_RE = re.compile(
    rf"^(?P<first>{NUMBER})(?:\s*(?:-|–|to|or)\s*(?P<second>{NUMBER}))?\s*(?P<rest>.*)$"
)
WORD_RE = re.compile(r"[a-z]+")


@dataclass(frozen=True)
class Measure:
    amount: Decimal | None
    unit: str | None
    text: str | None
    is_optional: bool = False


def parse_number(value: str) -> Fraction:
    """«1 1/2» → 3/2, «0,5» → 1/2, «3/4» → 3/4."""
    total = Fraction(0)
    for part in value.replace(",", ".").split():
        total += Fraction(part)
    return total


def to_decimal(value: Fraction) -> Decimal:
    return (Decimal(value.numerator) / Decimal(value.denominator)).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )


def find_unit(rest: str) -> tuple[str, Fraction] | None:
    for word in WORD_RE.findall(rest):
        if word in UNIT_WORDS:
            return UNIT_WORDS[word]
    return None


def parse_measure(raw: str | None) -> Measure:
    text = " ".join((raw or "").split()) or None
    if text is None:
        return Measure(None, None, None)
    low = text.lower()
    for fraction, replacement in UNICODE_FRACTIONS.items():
        low = low.replace(fraction, replacement)
    low = " ".join(low.split())

    if any(word in low for word in GARNISH_WORDS):
        return Measure(None, None, text, is_optional=True)
    starts_with_top = any(low == p or low.startswith(p + " ") for p in TOP_PHRASES)
    if starts_with_top or (TOP_WORD_RE.search(low) and not re.search(r"\d", low)):
        return Measure(None, "top", text)

    # «Juice of 1/2», «Twist of» — количество относится к самому фрукту.
    if low.startswith("juice of"):
        match = AMOUNT_RE.match(low.removeprefix("juice of").strip())
        try:
            amount = parse_number(match["first"]) if match else Fraction(1)
        except (ValueError, ZeroDivisionError):
            return Measure(None, None, text)
        return Measure(to_decimal(amount) or None, "piece" if amount else None, text)
    if low.startswith("twist of"):
        return Measure(Decimal(1), "twist", text)

    low = low.removeprefix("add ")  # «Add 10 oz»
    match = AMOUNT_RE.match(low)
    if match is None:
        unit = find_unit(low)
        if unit and unit[0] in COUNTABLE_ALONE and len(WORD_RE.findall(low)) <= 2:
            return Measure(Decimal(1), unit[0], text)
        return Measure(None, None, text)

    try:
        amount = parse_number(match["first"])  # у диапазона «1-2» берём нижнюю границу
        if match["second"]:
            second = parse_number(match["second"])
            # «1-1/2 oz» — не диапазон, а «полторы»: вторая часть меньше первой.
            if second < amount and second < 1:
                amount += second
    except (ValueError, ZeroDivisionError):
        return Measure(None, None, text)
    rest = match["rest"]
    unit = find_unit(rest)
    if unit is None:
        # «1» лимон — штука; «2 inch strips» — неизвестно, оставляем только текст.
        if not WORD_RE.search(rest):
            return (
                Measure(to_decimal(amount), "piece", text)
                if amount > 0
                else Measure(None, None, text)
            )
        return Measure(None, None, text)
    name, factor = unit
    value = amount * factor
    if value <= 0:
        return Measure(None, None, text)
    return Measure(to_decimal(value), name, text)
