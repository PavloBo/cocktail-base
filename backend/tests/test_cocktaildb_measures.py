"""Разбор количеств TheCocktailDB на реальных строках из выгрузки."""

from decimal import Decimal

import pytest

from app.core.constants import UNITS
from app.importers.cocktaildb.measures import UNIT_WORDS, parse_measure


@pytest.mark.parametrize(
    ("raw", "amount", "unit"),
    [
        ("1 1/2 oz ", "45.0", "ml"),
        ("1/3 oz", "10.0", "ml"),
        ("3/4 oz", "22.5", "ml"),
        ("½ oz", "15.0", "ml"),
        ("1 ½ oz", "45.0", "ml"),
        ("1-1/2 oz", "45.0", "ml"),  # «полторы», а не диапазон
        ("2-3 cl", "20.0", "ml"),  # диапазон — нижняя граница
        ("4-6 cl", "40.0", "ml"),
        ("0,5 l", "500.0", "ml"),
        ("1 L", "1000.0", "ml"),
        ("2 dl", "200.0", "ml"),
        ("1 shot ", "45.0", "ml"),
        ("1 jigger", "45.0", "ml"),
        ("1/2 cup", "120.0", "ml"),
        ("1 can", "330.0", "ml"),
        ("75 ml", "75.0", "ml"),
        ("1 oz Bacardi ", "30.0", "ml"),  # лишние слова после единицы
        ("2 cups cold", "480.0", "ml"),
        ("ml/2fl oz", None, None),
        ("2 tblsp", "2.0", "tbsp"),
        ("1/2 tsp superfine", "0.5", "tsp"),
        ("3 parts", "3.0", "part"),
        ("2 dashes", "2.0", "dash"),
        ("Dash", "1", "dash"),
        ("splash", "1", "splash"),
        ("1-2 dash", "1.0", "dash"),
        ("1 slice", "1.0", "slice"),
        ("2 wedges", "2.0", "wedge"),
        ("3 cubes", "3.0", "cube"),
        ("1 large sprig", "1.0", "sprig"),
        ("4 fresh leaves", "4.0", "leaf"),
        ("1 piece", "1.0", "piece"),
        ("1", "1.0", "piece"),
        ("Juice of 1/2 ", "0.5", "piece"),
        ("Juice of 1", "1.0", "piece"),
        ("Twist of", "1", "twist"),
        ("1 orange peel", "1.0", "peel"),
        ("10 gr", "10.0", "g"),
        ("Top up with", None, "top"),
        ("Fill with", None, "top"),
        ("to fill", None, "top"),
        ("full glass", None, "top"),
        ("Add 10 oz", "300.0", "ml"),
    ],
)
def test_parse_measure(raw: str, amount: str | None, unit: str | None) -> None:
    measure = parse_measure(raw)
    assert measure.unit == unit
    assert measure.amount == (Decimal(amount) if amount is not None else None)
    assert measure.text == " ".join(raw.split())  # исходная запись сохраняется всегда


@pytest.mark.parametrize(
    "raw", ["to taste", "1 bottle", "2 inch strips", "crushed", "Chopped", "Juice of 1/0"]
)
def test_unparsed_measures_keep_text_only(raw: str) -> None:
    measure = parse_measure(raw)
    assert (measure.amount, measure.unit, measure.text) == (None, None, raw)


@pytest.mark.parametrize("raw", ["Garnish with", "garnish", "1 (optional)"])
def test_garnish_is_optional(raw: str) -> None:
    measure = parse_measure(raw)
    assert measure.is_optional is True
    assert measure.amount is None


@pytest.mark.parametrize("raw", [None, "", "   "])
def test_empty_measure(raw: str | None) -> None:
    assert parse_measure(raw).text is None


def test_unit_words_map_to_known_units() -> None:
    assert {unit for unit, _ in UNIT_WORDS.values()} <= set(UNITS)
