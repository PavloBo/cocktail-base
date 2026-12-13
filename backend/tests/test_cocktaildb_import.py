"""Импорт TheCocktailDB на сохранённых фикстурах (без сети).

Фикстуры — реальные ответы API (Cuba Libre, Whiskey Sour, Mojito, Pina Colada, Melya,
Long Island Tea) и искусственные случаи с id 9990x: неизвестный бокал, второй «Mojito»,
синонимы содовой, «Anis», ром в чайных ложках, плохие данные источника.
"""

import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.constants import GLASSES, UNITS
from app.importers.cocktaildb import __main__ as cli
from app.importers.cocktaildb import source as source_module
from app.importers.cocktaildb.importer import import_cocktaildb
from app.importers.cocktaildb.mapping import map_glass, slugify, split_steps
from app.importers.cocktaildb.source import CocktailDBClient, OfflineMiss, SourceError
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
    assert report.created["cocktail"] == 10
    # 21 + anis, dark rum, plum liqueur, ice, lime-x; три названия содовой — одна запись.
    assert report.created["ingredient"] == 26
    assert report.created["category"] == 11  # 8 из сида + wine-beer, dairy, other
    assert report.created["tag"] == 12
    assert cocktail(db, "cuba-libre").translations["en"].name == "Cuba Libre"


def test_second_run_changes_nothing(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    before = counts(db)
    report = import_cocktaildb(db, FixtureSource())
    assert counts(db) == before
    assert report.unchanged["cocktail"] == 10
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
    private_gin = make_ingredient(db, "gin--mine", owner=owner)
    import_cocktaildb(db, FixtureSource())
    public_gin = ingredient(db, "gin")
    assert public_gin.id != private_gin.id
    assert private_gin.external_id is None


def test_synonyms_share_one_ingredient(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    soda = db.scalars(select(Ingredient.slug).where(Ingredient.slug.like("soda-water%"))).all()
    assert soda == ["soda-water"]  # Soda water, Carbonated water и Club soda
    anis_fizz = {link.ingredient.slug for link in cocktail(db, "anis-fizz").ingredients}
    rum_nog = {link.ingredient.slug for link in cocktail(db, "rum-nog").ingredients}
    assert "soda-water" in anis_fizz and "soda-water" in rum_nog


def test_synonyms_link_to_seed_row_once(db: Session) -> None:
    seed(db)
    db.flush()
    import_cocktaildb(db, FixtureSource())
    soda = db.scalars(select(Ingredient).where(Ingredient.slug.like("soda-water%"))).all()
    assert [row.slug for row in soda] == ["soda-water"]
    assert soda[0].external_id == "455"  # первое встреченное название (Soda water)


def test_unknown_ingredient_with_taken_slug_is_idempotent(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    lime_x = ingredient(db, "lime-x")  # «Lime!» источнику неизвестен, а «lime» занят
    assert lime_x.external_id is None
    import_cocktaildb(db, FixtureSource())  # раньше здесь падало на уникальности slug
    assert db.scalar(select(func.count()).where(Ingredient.slug.like("lime-x%"))) == 1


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


def test_anis_and_liqueurs_are_alcoholic(db: Session) -> None:
    import_cocktaildb(db, FixtureSource())
    anis = ingredient(db, "anis")  # источник: тип пуст, «No»
    assert anis.is_alcoholic is True and anis.abv == 40
    # Категория «ликёры» по названию → алкогольный, даже если источник говорит «No».
    plum = ingredient(db, "plum-liqueur")
    assert plum.category.slug == "liqueurs" and plum.is_alcoholic is True
    anis_fizz = cocktail(db, "anis-fizz")
    assert anis_fizz.is_alcoholic is True and not anis_fizz.is_alcoholic_override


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
    # Anis 30 мл × 40 % + долить содовой 90 мл; «Fill with ice» объёмом не считается.
    assert cocktail(db, "anis-fizz").abv_estimate == Decimal("9.1")
    # Ром в чайной ложке учитывается: алкогольный коктейль не бывает «0 %».
    assert cocktail(db, "rum-nog").abv_estimate > 0
    # Алкогольный только по источнику — крепость неизвестна, а не 0.
    assert cocktail(db, "phantom-punch").abv_estimate is None


def test_untrusted_source_values(db: Session) -> None:
    report = import_cocktaildb(db, FixtureSource())
    rum_nog = cocktail(db, "rum-nog")
    assert rum_nog.image_url is None  # не https://www.thecocktaildb.com/
    assert report.warnings["image url rejected"] == 1
    assert cocktail(db, "anis-fizz").image_url.startswith("https://www.thecocktaildb.com/")
    lines = {link.ingredient.slug: link for link in rum_nog.ingredients}
    assert (lines["lime-x"].amount, lines["lime-x"].amount_text) == (None, "Juice of 1/0")
    assert len(lines["sugar"].amount_text) == 100  # обрезано по колонке
    assert (lines["soda-water"].amount, lines["soda-water"].unit) == (60, "ml")  # «Add 2 oz»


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


class FakeOpener:
    """Подмена сети: тесты никогда не ходят в настоящий TheCocktailDB."""

    def __init__(self, body: bytes) -> None:
        self.body = body
        self.urls: list[str] = []

    def open(self, request: Any, timeout: int) -> "FakeResponse":
        self.urls.append(request.full_url)
        return FakeResponse(self.body)


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self, limit: int = -1) -> bytes:
        return self.body if limit < 0 else self.body[:limit]


def fake_network(monkeypatch: pytest.MonkeyPatch, body: bytes) -> FakeOpener:
    opener = FakeOpener(body)
    monkeypatch.setattr(source_module, "_opener", opener)
    return opener


GIN = json.dumps({"ingredients": [{"idIngredient": "1", "strIngredient": "Gin"}]}).encode()


def test_client_caches_and_works_offline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    opener = fake_network(monkeypatch, GIN)
    online = CocktailDBClient(tmp_path, delay=0)
    assert online.ingredient("Gin")["strIngredient"] == "Gin"
    assert online.ingredient("  GIN ")["idIngredient"] == "1"  # тот же ключ кеша
    assert opener.urls == ["https://www.thecocktaildb.com/api/json/v1/1/search.php?i=gin"]

    offline = CocktailDBClient(tmp_path, offline=True)
    assert offline.ingredient("Gin")["idIngredient"] == "1"
    with pytest.raises(OfflineMiss):
        offline.ingredient("Vodka")
    assert not list(tmp_path.glob("*.tmp"))  # запись атомарная, временных файлов нет


def test_client_does_not_cache_empty_response(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opener = fake_network(monkeypatch, b"  ")
    client = CocktailDBClient(tmp_path, delay=0)
    assert client.ingredient("Gin") is None
    assert client.ingredient("Gin") is None
    assert len(opener.urls) == 2  # пустой ответ не закеширован
    assert not list(tmp_path.iterdir())


def test_client_rejects_bad_responses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_network(monkeypatch, b"<html>Service Unavailable</html>")
    with pytest.raises(SourceError, match="Not JSON"):
        CocktailDBClient(tmp_path, delay=0).ingredient("Gin")
    fake_network(monkeypatch, b"[1, 2]")
    with pytest.raises(SourceError, match="Unexpected JSON"):
        CocktailDBClient(tmp_path, delay=0).ingredient("Gin")
    monkeypatch.setattr(source_module, "MAX_RESPONSE_BYTES", 10)
    fake_network(monkeypatch, GIN)
    with pytest.raises(SourceError, match="too large"):
        CocktailDBClient(tmp_path, delay=0).ingredient("Gin")
    assert not list(tmp_path.iterdir())


def test_corrupt_cache_is_refetched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    opener = fake_network(monkeypatch, GIN)
    client = CocktailDBClient(tmp_path, delay=0)
    client.ingredient("Gin")
    cache_file = next(tmp_path.glob("*.json"))
    cache_file.write_text('{"ingredients": [', encoding="utf-8")  # оборванная запись
    assert client.ingredient("Gin")["idIngredient"] == "1"
    assert len(opener.urls) == 2


def test_redirect_to_http_is_refused() -> None:
    handler = source_module._HttpsOnlyRedirects()
    request = source_module.urllib.request.Request("https://www.thecocktaildb.com/x")
    with pytest.raises(SourceError):
        handler.redirect_request(request, None, 302, "Found", {}, "http://example.com/x")


def test_cli_dry_run_rolls_back(
    migrated_engine: Engine,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI с --dry-run показывает отчёт и ничего не оставляет в базе."""
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "CocktailDBClient", lambda *_args, **_kwargs: FixtureClient())
    with Session(migrated_engine) as session:
        before = counts(session)
    cli.main(["--offline", "--dry-run"])
    assert re.search(r"cocktails +created= +10 ", capsys.readouterr().out)
    with Session(migrated_engine) as session:
        assert counts(session) == before


class FixtureClient(FixtureSource):
    requests = 0
