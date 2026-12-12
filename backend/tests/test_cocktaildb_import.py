"""Импорт TheCocktailDB на сохранённых фикстурах (без сети).

Фикстуры — реальные ответы API (Cuba Libre, Whiskey Sour, Mojito, Pina Colada, Melya,
Long Island Tea) и два искусственных случая с id 9990x.
"""

import json
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import GLASSES, UNITS
from app.importers.cocktaildb.importer import import_cocktaildb
from app.importers.cocktaildb.mapping import map_glass, slugify, split_steps
from app.importers.cocktaildb.source import CocktailDBClient, OfflineMiss
from app.models import Cocktail, CocktailIngredient, Ingredient
from app.seed import seed
from tests.factories import make_ingredient, make_user

FIXTURES = Path(__file__).parent / "fixtures" / "cocktaildb"


class FixtureSource:
    def __init__(self) -> None:
        self._drinks = json.loads((FIXTURES / "drinks.json").read_text(encoding="utf-8"))
        self._ingredients = json.loads((FIXTURES / "ingredients.json").read_text(encoding="utf-8"))
        self.lookups: list[str] = []

    def drinks(self) -> list[dict[str, Any]]:
        return self._drinks

    def ingredient(self, name: str) -> dict[str, Any] | None:
        self.lookups.append(name)
        return self._ingredients.get(" ".join(name.split()).lower())


def cocktail(db: Session, slug: str) -> Cocktail:
    result = db.scalar(select(Cocktail).where(Cocktail.slug == slug, Cocktail.owner_id.is_(None)))
    assert result is not None, slug
    db.refresh(result)
    return result


def ingredient(db: Session, slug: str) -> Ingredient:
    result = db.scalar(
        select(Ingredient).where(Ingredient.slug == slug, Ingredient.owner_id.is_(None))
    )
    assert result is not None, slug
    return result


def counts(db: Session) -> tuple[int, int, int]:
    return tuple(  # type: ignore[return-value]
        db.scalar(select(func.count()).select_from(model)) or 0
        for model in (Cocktail, Ingredient, CocktailIngredient)
    )


# --- Создание и идемпотентность ----------------------------------------------------


def test_import_into_empty_catalog(db: Session) -> None:
    report = import_cocktaildb(db, FixtureSource())
    assert report.created["cocktail"] == 8
    assert report.created["ingredient"] == 21
    assert report.created["category"] == 11  # 8 из сида + wine-beer, dairy, other
    assert report.created["tag"] == 12
    assert cocktail(db, "cuba-libre").translations["en"].name == "Cuba Libre"


def test_second_run_changes_nothing(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    before = counts(db)
    report = import_cocktaildb(db, FixtureSource())
    assert counts(db) == before
    assert report.unchanged["cocktail"] == 8
    assert not report.created


def test_imported_rows_are_not_overwritten(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    cuba = cocktail(db, "cuba-libre")
    cuba.glass = "rocks"  # правка админки
    db.flush()
    import_cocktaildb(db, FixtureSource())
    assert cocktail(db, "cuba-libre").glass == "rocks"


# --- Связь с сидом -------------------------------------------------------------------


def test_seed_rows_are_linked_not_duplicated(db: Session) -> None:
    seed(db)
    db.flush()
    seeded_mojito = cocktail(db, "mojito")
    seeded_lines = [(link.ingredient.slug, link.amount) for link in seeded_mojito.ingredients]

    report = import_cocktaildb(db, FixtureSource())
    assert report.linked["cocktail"] == 1
    mojito = cocktail(db, "mojito")
    assert mojito.external_id == "11000"
    assert mojito.translations["ru"].name == "Мохито"  # курируемое содержимое сохранено
    assert [(link.ingredient.slug, link.amount) for link in mojito.ingredients] == seeded_lines

    rum = ingredient(db, "white-rum")  # «Light rum» → синоним из сида
    assert rum.external_id == "305"
    assert rum.translations["en"].description  # пустое поле заполнено
    assert db.scalar(select(func.count()).where(Ingredient.slug.like("light-rum%"))) == 0
    # Второй «Mojito» из источника получает другой slug, а не перезаписывает первый.
    assert cocktail(db, "mojito-99902").external_id == "99902"


def test_seed_after_import_only_adds_translations(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    imported_lines = [link.ingredient.slug for link in cocktail(db, "mojito").ingredients]
    seed(db)
    db.flush()
    mojito = cocktail(db, "mojito")
    assert mojito.translations["en"].name == "Mojito"
    assert mojito.translations["ru"].name == "Мохито"  # добавлен перевод
    assert [link.ingredient.slug for link in mojito.ingredients] == imported_lines
    assert mojito.glass == "highball" and mojito.method == "muddle"


def test_private_ingredient_is_not_reused(db: Session) -> None:
    owner = make_user(db)
    private_gin = make_ingredient(db, "gin", owner=owner)
    import_cocktaildb(db, FixtureSource())
    public_gin = ingredient(db, "gin")
    assert public_gin.id != private_gin.id
    assert private_gin.external_id is None


# --- Нормализация -----------------------------------------------------------------


def test_alcohol_flags(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    everclear = ingredient(db, "everclear")
    assert everclear.is_alcoholic is True  # источник говорит «No»
    assert everclear.abv == 95
    assert ingredient(db, "cola").is_alcoholic is False
    assert cocktail(db, "melya").is_alcoholic is False
    assert cocktail(db, "cuba-libre").is_alcoholic is True
    # «Alcoholic» по источнику, а алкогольных ингредиентов нет → переопределение.
    phantom = cocktail(db, "phantom-punch")
    assert phantom.is_alcoholic_override is True
    assert phantom.is_alcoholic is True


def test_basic_ingredients_and_categories(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    sugar = ingredient(db, "sugar")
    assert sugar.is_basic is True and sugar.category.slug == "basics"
    assert ingredient(db, "vodka").category.slug == "spirits"
    assert ingredient(db, "coconut-milk").category.slug == "dairy"
    assert ingredient(db, "mystery-leaf").category.slug == "other"
    assert ingredient(db, "mystery-leaf").external_id is None  # источник о нём не знает


def test_recipe_lines(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    lines = {link.ingredient.slug: link for link in cocktail(db, "cuba-libre").ingredients}
    assert (lines["white-rum"].amount, lines["white-rum"].unit) == (60, "ml")
    assert (lines["lime"].amount, lines["lime"].unit) == (0.5, "piece")
    assert lines["cola"].amount is None

    # Лимон дважды в Whiskey Sour — одна строка с обеими записями.
    sour = [link for link in cocktail(db, "whiskey-sour").ingredients]
    lemons = [link for link in sour if link.ingredient.slug == "lemon"]
    assert len(lemons) == 1
    assert lemons[0].amount_text == "Juice of 1/2 + 1/2 slice"

    phantom = {link.ingredient.slug: link for link in cocktail(db, "phantom-punch").ingredients}
    assert phantom["mystery-leaf"].is_optional is True

    all_units = set(db.scalars(select(CocktailIngredient.unit).distinct()))
    assert all_units - {None} <= set(UNITS)


def test_cocktail_attributes(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    pina = cocktail(db, "pina-colada")
    assert (pina.glass, pina.method, pina.difficulty) == ("collins", "blend", 3)
    sour = cocktail(db, "whiskey-sour")
    assert (sour.glass, sour.method) == ("rocks", "shake")
    assert {tag.slug for tag in sour.tags} == {"iba", "classic"}
    assert sour.popularity == 30

    phantom = cocktail(db, "phantom-punch")
    assert phantom.glass == "other"  # «Bucket» неизвестен
    assert {tag.slug for tag in phantom.tags} == {"shot", "sour", "summer"}
    assert phantom.translations["en"].instructions == [
        "Pour everything over ice.",
        "Stir gently and serve!",
    ]
    assert phantom.image_url is None


def test_abv_estimate(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    assert cocktail(db, "cuba-libre").abv_estimate == pytest.approx(14.5)
    assert cocktail(db, "melya").abv_estimate == 0
    assert cocktail(db, "mojito-99902").abv_estimate is None  # «1 bottle» — объём неизвестен


def test_unknown_glass_is_reported(db: Session) -> None:
    report = import_cocktaildb(db, FixtureSource())
    assert report.warnings["unknown glass: Bucket"] == 1
    assert report.warnings["merged duplicate lines"] == 1


# --- Хелперы ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Cocktail glass", "martini"), ("Collins Glass", "collins"), ("Old-Fashioned glass", "rocks")],
)
def test_map_glass_case_insensitive(raw: str, expected: str) -> None:
    glass, known = map_glass(raw)
    assert (glass, known) == (expected, True)
    assert glass in GLASSES


def test_slugify() -> None:
    assert slugify("Piña Colada") == "pina-colada"
    assert slugify("A. J.") == "a-j"
    assert slugify("Jägermeister") == "jagermeister"
    assert slugify("!!!") == "item"


def test_split_steps() -> None:
    assert split_steps("Shake with ice.  Strain into glass. Serve!") == [
        "Shake with ice.",
        "Strain into glass.",
        "Serve!",
    ]
    assert split_steps(None) == []


# --- Клиент и кеш -------------------------------------------------------------------


def test_client_caches_and_works_offline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    class FakeResponse:
        def __enter__(self) -> "FakeResponse":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps(
                {"ingredients": [{"idIngredient": "1", "strIngredient": "Gin"}]}
            ).encode()

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> FakeResponse:
        calls.append(request.full_url)
        return FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    online = CocktailDBClient(tmp_path, delay=0)
    assert online.ingredient("Gin")["strIngredient"] == "Gin"
    assert len(calls) == 1 and calls[0].endswith("search.php?i=Gin")

    offline = CocktailDBClient(tmp_path, offline=True)
    assert offline.ingredient("Gin")["idIngredient"] == "1"  # из кеша
    with pytest.raises(OfflineMiss):
        offline.ingredient("Vodka")
    assert len(calls) == 1
