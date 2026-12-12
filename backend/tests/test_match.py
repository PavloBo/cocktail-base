"""Подбор «что приготовить из бара» (POST /match) на заготовленных наборах."""

import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from app.models import (
    Cocktail,
    CocktailIngredient,
    CocktailTranslation,
    Ingredient,
    Substitution,
)
from tests.conftest import PrivateCatalog
from tests.factories import make_cocktail, make_ingredient

API = "/api/v1"


def match(client: TestClient, bar: list[str], body: dict | None = None, **params: Any) -> Any:
    response = client.post(API + "/match", params=params, json={"ingredients": bar, **(body or {})})
    assert response.status_code == 200, response.text
    return response.json()


def slugs(payload: dict) -> list[str]:
    return [item["cocktail"]["slug"] for item in payload["items"]]


def by_slug(payload: dict) -> dict[str, dict]:
    return {item["cocktail"]["slug"]: item for item in payload["items"]}


@pytest.fixture
def bar_data(db: Session, db_client: TestClient) -> TestClient:
    """Небольшой набор: ром, лайм, лимон (замена лайма), мята, содовая, лёд (базовый),
    сахар (базовый), биттер (опциональный в одном рецепте)."""
    ing = {
        slug: make_ingredient(db, slug, is_alcoholic=slug in {"rum", "gin", "bitters"})
        for slug in ["rum", "gin", "lime", "lemon", "mint", "soda", "ice", "sugar", "bitters"]
    }
    ing["ice"].is_basic = True
    ing["sugar"].is_basic = True
    db.add(Substitution(ingredient_id=ing["lime"].id, substitute_id=ing["lemon"].id))
    syrup = make_ingredient(db, "syrup")
    db.add(Substitution(ingredient_id=syrup.id, substitute_id=ing["sugar"].id))
    ing["syrup"] = syrup

    def cocktail(slug: str, parts: list[str], *, alcoholic: bool, popularity: int = 0) -> None:
        made = make_cocktail(db, slug, [ing[p] for p in parts])
        made.is_alcoholic = alcoholic
        made.popularity = popularity

    cocktail("daiquiri", ["rum", "lime", "sugar", "ice"], alcoholic=True, popularity=50)
    cocktail(
        "mojito", ["rum", "lime", "mint", "soda", "sugar", "ice"], alcoholic=True, popularity=90
    )
    cocktail("limeade", ["lime", "soda", "sugar", "ice"], alcoholic=False, popularity=10)
    cocktail("gin-rickey", ["gin", "lime", "soda", "ice"], alcoholic=True, popularity=30)
    cocktail("mint-tea", ["mint", "sugar"], alcoholic=False, popularity=5)
    bitter = make_cocktail(db, "rum-old-fashioned", [ing["rum"], ing["sugar"], ing["bitters"]])
    bitter.is_alcoholic = True
    bitter.ingredients[2].is_optional = True
    db.flush()
    return db_client


def test_full_match_with_basic_and_optional(bar_data: TestClient) -> None:
    body = match(bar_data, ["rum", "lime"], include_alcoholic=True)
    found = by_slug(body)
    # Сахар и лёд базовые, биттер опциональный — их нет в баре, но хватает всего.
    assert found["daiquiri"]["missing"] == []
    assert found["rum-old-fashioned"]["missing"] == []
    assert found["daiquiri"]["matched"] == found["daiquiri"]["required"] == 2
    # Мохито: не хватает мяты и содовой.
    assert {m["slug"] for m in found["mojito"]["missing"]} == {"mint", "soda"}
    # 0: daiquiri, old-fashioned; 1: limeade (содовая); 2: mojito, gin-rickey (джин, содовая)
    assert body["counts"] == [2, 1, 2]


def test_substitute_counts_and_is_reported(bar_data: TestClient) -> None:
    found = by_slug(match(bar_data, ["rum", "lemon"], include_alcoholic=True))
    daiquiri = found["daiquiri"]
    assert daiquiri["missing"] == []
    assert [
        (s["ingredient"]["slug"], s["substitute"]["slug"]) for s in daiquiri["substitutions"]
    ] == [("lime", "lemon")]


def test_order_missing_then_share_then_popularity(bar_data: TestClient) -> None:
    body = match(bar_data, ["rum", "lime", "soda"], include_alcoholic=True)
    order = slugs(body)
    # Без недостающих: limeade 2/2, daiquiri 2/2, old-fashioned 1/1 — равная доля, по популярности.
    assert order[:3] == ["daiquiri", "limeade", "rum-old-fashioned"]
    # Затем mojito (3/4) раньше gin-rickey (2/3): доля больше.
    assert order[3:] == ["mojito", "gin-rickey"]


def test_needs_at_least_one_bar_ingredient(bar_data: TestClient) -> None:
    # Мятный чай: мята + сахар (базовый). Бар без мяты не «подбирает» его как «не хватает 1».
    assert "mint-tea" not in slugs(match(bar_data, ["rum"], include_alcoholic=True))
    assert "mint-tea" in slugs(match(bar_data, ["mint"]))


def test_age_gate_and_filters(bar_data: TestClient) -> None:
    # Без 18+ — только безалкогольные, даже если в баре ром.
    assert set(slugs(match(bar_data, ["rum", "lime", "soda", "mint"]))) == {"limeade", "mint-tea"}
    found = slugs(match(bar_data, ["rum", "lime"], include_alcoholic=True, alcoholic=False))
    assert found == ["limeade"]


def test_max_missing_and_exact_group(bar_data: TestClient) -> None:
    body = match(bar_data, ["rum", "lime"], {"max_missing": 0}, include_alcoholic=True)
    assert set(slugs(body)) == {"daiquiri", "rum-old-fashioned"}
    assert body["counts"] == [2]
    body = match(bar_data, ["rum", "lime"], {"missing": 1}, include_alcoholic=True)
    assert slugs(body) == ["limeade"]
    assert body["counts"] == [2, 1, 2]
    assert body["total"] == 1


def test_empty_and_unknown_bar(bar_data: TestClient) -> None:
    assert match(bar_data, [])["items"] == []
    assert match(bar_data, ["no-such-thing"])["counts"] == [0, 0, 0]


def test_pagination(bar_data: TestClient) -> None:
    first = match(bar_data, ["rum", "lime", "soda"], include_alcoholic=True, page_size=2)
    second = match(bar_data, ["rum", "lime", "soda"], include_alcoholic=True, page_size=2, page=2)
    assert first["total"] == second["total"] == 5
    assert len(first["items"]) == 2
    assert not set(slugs(first)) & set(slugs(second))


def test_private_recipes_and_ingredients_ignored(
    db: Session, db_client: TestClient, private_catalog: PrivateCatalog
) -> None:
    body = match(db_client, ["secret-syrup", "rum", "lime"], include_alcoholic=True)
    assert not any(slug.startswith("secret") for slug in slugs(body))
    for item in body["items"]:
        assert all(not m["slug"].startswith("secret") for m in item["missing"])


@pytest.mark.parametrize(
    "body",
    [
        {"ingredients": ["Bad Slug"]},
        {"ingredients": ["a\x00b"]},
        {"ingredients": [f"i{n}" for n in range(101)]},
        {"ingredients": ["rum"], "max_missing": 3},
        {"ingredients": ["rum"], "missing": -1},
        {"ingredients": "rum"},
    ],
)
def test_validation(bar_data: TestClient, body: dict) -> None:
    assert bar_data.post(API + "/match", json=body).status_code == 422


def test_performance_1000_cocktails(db: Session, db_client: TestClient) -> None:
    """SPEC §7: подбор < 300 мс на базе до 1000 коктейлей."""
    ingredient_ids = []
    for n in range(150):
        ingredient_ids.append(make_ingredient(db, f"perf-ingredient-{n}").id)
    cocktail_ids = list(
        db.scalars(
            insert(Cocktail)
            .returning(Cocktail.id)
            .values([{"slug": f"perf-{n}", "popularity": n} for n in range(1000)])
        )
    )
    db.execute(
        insert(CocktailTranslation),
        [{"cocktail_id": c, "locale": "en", "name": f"Perf {c}"} for c in cocktail_ids],
    )
    db.execute(
        insert(CocktailIngredient),
        [
            {
                "cocktail_id": c,
                "ingredient_id": ingredient_ids[(c * 7 + k * 13) % len(ingredient_ids)],
                "sort_order": k,
            }
            for c in cocktail_ids
            for k in range(5)
        ],
    )
    db.flush()
    bar = [
        slug
        for slug in db.scalars(
            select(Ingredient.slug).where(Ingredient.slug.like("perf-ingredient-%")).limit(40)
        )
    ]
    match(db_client, bar)  # прогрев
    # Лучшее из трёх: разовый всплеск нагрузки на машине не должен ронять тест.
    timings = []
    for _ in range(3):
        started = time.perf_counter()
        body = match(db_client, bar, page_size=24)
        timings.append(time.perf_counter() - started)
    elapsed = min(timings)
    assert body["total"] > 0
    assert elapsed < 0.3, f"{elapsed * 1000:.0f} ms"


def test_basic_substitute_counts(bar_data: TestClient, db: Session) -> None:
    rum, syrup = (
        db.scalar(select(Ingredient).where(Ingredient.slug == s)) for s in ("rum", "syrup")
    )
    make_cocktail(db, "rum-punch", [rum, syrup]).is_alcoholic = True
    db.flush()
    # Сиропа нет, но его замена — сахар — базовый: значит, ром-панч можно приготовить.
    punch = by_slug(match(bar_data, ["rum"], include_alcoholic=True))["rum-punch"]
    assert punch["missing"] == []
    assert [(s["ingredient"]["slug"], s["substitute"]["slug"]) for s in punch["substitutions"]] == [
        ("syrup", "sugar")
    ]
