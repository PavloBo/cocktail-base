"""Публичное API каталога (этап 2) на данных сида и приватных записях из private_catalog."""

from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.constants import GLASSES, METHODS
from app.core.reference_names import GLASS_NAMES, METHOD_NAMES
from app.models import (
    Cocktail,
    CocktailIngredient,
    CocktailTranslation,
    Ingredient,
    IngredientTranslation,
    Substitution,
)
from app.seed import seed
from app.seed_data import COCKTAILS
from tests.conftest import PrivateCatalog
from tests.factories import make_cocktail, make_ingredient

API = "/api/v1"
PRIVATE_SLUGS = {"secret-daiquiri--mine", "secret-syrup--mine"}
SEED_ALCOHOLIC = {
    c.slug for c in COCKTAILS if c.slug not in {"virgin-mojito", "shirley-temple", "arnold-palmer"}
}
SEED_NON_ALCOHOLIC = {"virgin-mojito", "shirley-temple", "arnold-palmer"}


@pytest.fixture
def api(db: Session, db_client: TestClient, private_catalog: PrivateCatalog) -> TestClient:
    """Сид (10 коктейлей) + публичный public-daiquiri и приватные secret-* записи."""
    seed(db)
    db.flush()
    return db_client


def get(client: TestClient, path: str, **params: Any) -> Any:
    response = client.get(API + path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def slugs(payload: dict) -> list[str]:
    return [item["slug"] for item in payload["items"]]


def all_cocktail_slugs(client: TestClient, **params: Any) -> set[str]:
    return set(slugs(get(client, "/cocktails", page_size=100, **params)))


# --- Гейт 18+ и приватные записи -----------------------------------------------


def test_list_hides_alcoholic_without_flag(api: TestClient) -> None:
    assert all_cocktail_slugs(api) == SEED_NON_ALCOHOLIC


def test_list_with_flag_shows_all_public(api: TestClient) -> None:
    assert all_cocktail_slugs(api, include_alcoholic=True) == (
        SEED_ALCOHOLIC | SEED_NON_ALCOHOLIC | {"public-daiquiri"}
    )


@pytest.mark.parametrize(
    "path",
    [
        "/cocktails",
        "/cocktails/random",
        "/ingredients",
        "/ingredients/public-rum",
        "/cocktails/public-daiquiri",
        "/search?q=secret",
        "/search?q=daiquiri",
    ],
)
def test_private_rows_never_leak(api: TestClient, path: str) -> None:
    path, _, query = path.partition("?")
    params: dict[str, Any] = {"include_alcoholic": True}
    if query:
        params["q"] = query.removeprefix("q=")
    else:
        params["page_size"] = 100
    for _ in range(3):  # /random — несколько попыток
        response = api.get(API + path, params=params)
        assert response.status_code == 200, response.text
        for slug in PRIVATE_SLUGS:
            assert slug not in response.text


@pytest.mark.parametrize(
    "path", ["/cocktails/secret-daiquiri--mine", "/ingredients/secret-syrup--mine"]
)
def test_private_detail_is_404(api: TestClient, path: str) -> None:
    assert api.get(API + path, params={"include_alcoholic": True}).status_code == 404


def test_private_ingredient_cannot_join_public_recipe(
    db: Session, private_catalog: PrivateCatalog
) -> None:
    # Публичный рецепт с приватным ингредиентом раскрыл бы его — триггер БД не пускает.
    with pytest.raises(IntegrityError), db.begin_nested():
        private_catalog.public_cocktail.ingredients.append(
            CocktailIngredient(ingredient=private_catalog.private_ingredient, sort_order=5)
        )
        db.flush()


@pytest.mark.parametrize("path", ["/cocktails/mojito", "/ingredients/white-rum"])
def test_alcoholic_detail_requires_flag(api: TestClient, path: str) -> None:
    response = api.get(API + path)
    assert response.status_code == 451
    assert response.json() == {"detail": "Age confirmation required", "age_gate": True}
    assert api.get(API + path, params={"include_alcoholic": True}).status_code == 200


def test_non_alcoholic_detail_without_flag(api: TestClient) -> None:
    body = get(api, "/cocktails/virgin-mojito")
    assert body["is_alcoholic"] is False


def test_unknown_slugs_are_404(api: TestClient) -> None:
    assert api.get(API + "/cocktails/nope").status_code == 404
    assert api.get(API + "/ingredients/nope").status_code == 404


# --- Каталог: фильтры, сортировка, пагинация ----------------------------------


def test_pagination(api: TestClient) -> None:
    first = get(api, "/cocktails", include_alcoholic=True, page_size=4)
    second = get(api, "/cocktails", include_alcoholic=True, page_size=4, page=2)
    assert first["total"] == second["total"] == 11
    assert (first["page"], first["page_size"], len(first["items"])) == (1, 4, 4)
    assert not set(slugs(first)) & set(slugs(second))
    beyond = get(api, "/cocktails", include_alcoholic=True, page_size=4, page=10)
    assert beyond["items"] == [] and beyond["total"] == 11


@pytest.mark.parametrize("params", [{"page_size": 101}, {"page_size": 0}, {"page": 0}])
def test_pagination_limits(api: TestClient, params: dict) -> None:
    assert api.get(API + "/cocktails", params=params).status_code == 422


def test_default_sort_is_popularity(api: TestClient) -> None:
    expected = [c.slug for c in sorted(COCKTAILS, key=lambda c: -c.popularity)]
    assert slugs(get(api, "/cocktails", include_alcoholic=True, page_size=10)) == expected


def test_sort_by_name_uses_requested_language(api: TestClient) -> None:
    ru = get(api, "/cocktails", sort="name", lang="ru", page_size=3)
    assert [i["name"] for i in ru["items"]] == [
        "Арнольд Палмер",
        "Безалкогольный мохито",
        "Ширли Темпл",
    ]
    en = get(api, "/cocktails", sort="name", lang="en", page_size=3)
    assert [i["name"] for i in en["items"]] == ["Arnold Palmer", "Shirley Temple", "Virgin Mojito"]


def test_sort_newest(api: TestClient, db: Session) -> None:
    make_cocktail(db, "brand-new", [])
    assert slugs(get(api, "/cocktails", sort="newest", page_size=1)) == ["brand-new"]


def test_filter_alcoholic_flag(api: TestClient) -> None:
    assert all_cocktail_slugs(api, include_alcoholic=True, alcoholic=False) == SEED_NON_ALCOHOLIC
    assert all_cocktail_slugs(api, include_alcoholic=True, alcoholic=True) == (
        SEED_ALCOHOLIC | {"public-daiquiri"}
    )
    # Без подтверждения 18+ «только алкогольные» — пусто, а не утечка.
    assert all_cocktail_slugs(api, alcoholic=True) == set()


def test_filter_abv_range(api: TestClient) -> None:
    expected = {c.slug for c in COCKTAILS if Decimal(15) <= c.abv_estimate <= Decimal(25)}
    assert expected
    assert all_cocktail_slugs(api, include_alcoholic=True, abv_min=15, abv_max=25) == expected


def test_filter_tags_require_all(api: TestClient) -> None:
    expected = {c.slug for c in COCKTAILS if {"refreshing", "classic"} <= set(c.tags)}
    assert expected == {"mojito", "gin-tonic"}
    assert (
        all_cocktail_slugs(api, include_alcoholic=True, tag=["refreshing", "classic"]) == expected
    )


def test_filter_glass_method_difficulty_match_any(api: TestClient) -> None:
    expected = {c.slug for c in COCKTAILS if c.glass in {"rocks", "coupe"}}
    assert all_cocktail_slugs(api, include_alcoholic=True, glass=["rocks", "coupe"]) == expected
    expected = {c.slug for c in COCKTAILS if c.method == "build"}
    assert all_cocktail_slugs(api, include_alcoholic=True, method="build") == expected
    expected = {c.slug for c in COCKTAILS if c.difficulty in {2, 3}}
    assert all_cocktail_slugs(api, include_alcoholic=True, difficulty=[2, 3]) == expected


def test_filter_ingredients_require_all(api: TestClient) -> None:
    assert all_cocktail_slugs(api, include_alcoholic=True, ingredient=["white-rum", "mint"]) == {
        "mojito"
    }
    assert all_cocktail_slugs(api, include_alcoholic=True, ingredient="lime-juice") == {
        c.slug for c in COCKTAILS if any(line.ingredient == "lime-juice" for line in c.lines)
    }
    # Приватный ингредиент как фильтр ничего не находит (и не раскрывает рецепты).
    assert all_cocktail_slugs(api, include_alcoholic=True, ingredient="secret-syrup--mine") == set()


@pytest.mark.parametrize(
    "params",
    [{"glass": "bucket"}, {"method": "fry"}, {"difficulty": 4}, {"abv_min": -1}, {"sort": "x"}],
)
def test_invalid_filters_are_422(api: TestClient, params: dict) -> None:
    assert api.get(API + "/cocktails", params=params).status_code == 422


# --- Карточка коктейля и случайный коктейль ------------------------------------


def test_cocktail_detail(api: TestClient) -> None:
    body = get(api, "/cocktails/mojito", include_alcoholic=True, lang="ru")
    assert body["name"] == "Мохито"
    assert body["glass"] == {"slug": "highball", "name": "Хайбол", "is_fallback": False}
    assert body["method"]["slug"] == "muddle"
    assert len(body["instructions"]) == 3
    assert body["description"].startswith("Кубинский")
    lines = {line["ingredient"]["slug"]: line for line in body["ingredients"]}
    assert lines["white-rum"]["amount"] == 50.0 and lines["white-rum"]["unit"] == "ml"
    assert lines["soda-water"]["amount"] is None
    assert lines["ice"]["ingredient"]["is_basic"] is True
    assert {t["slug"] for t in body["tags"]} == {"refreshing", "sour", "summer", "classic"}


def test_recipe_substitutes_and_gate(api: TestClient, db: Session) -> None:
    lime = db.scalar(select(Ingredient).where(Ingredient.slug == "lime-juice"))
    gin = db.scalar(select(Ingredient).where(Ingredient.slug == "gin"))
    assert lime is not None and gin is not None
    db.add(Substitution(ingredient_id=lime.id, substitute_id=gin.id, notes={"en": "Odd"}))
    db.flush()

    def substitutes(**params: Any) -> list[str]:
        body = get(api, "/cocktails/virgin-mojito", lang="ru", **params)
        line = next(i for i in body["ingredients"] if i["ingredient"]["slug"] == "lime-juice")
        return [s["slug"] for s in line["substitutes"]]

    assert substitutes() == ["lemon-juice"]
    assert set(substitutes(include_alcoholic=True)) == {"lemon-juice", "gin"}
    body = get(api, "/cocktails/virgin-mojito", lang="ru")
    line = next(i for i in body["ingredients"] if i["ingredient"]["slug"] == "lime-juice")
    assert line["substitutes"][0]["note"]  # примечание на русском из сида


def test_random_respects_gate_and_filters(api: TestClient) -> None:
    for _ in range(10):
        assert get(api, "/cocktails/random")["slug"] in SEED_NON_ALCOHOLIC
    for _ in range(5):
        body = get(api, "/cocktails/random", include_alcoholic=True, ingredient="white-rum")
        assert body["slug"] in {"mojito", "daiquiri"}
    response = api.get(API + "/cocktails/random", params={"ingredient": "white-rum"})
    assert response.status_code == 404


# --- Языки -----------------------------------------------------------------------


def test_language_selection(api: TestClient) -> None:
    def name(**kwargs: Any) -> tuple[str, str]:
        response = api.get(API + "/cocktails/virgin-mojito", **kwargs)
        return response.json()["name"], response.headers["content-language"]

    assert name() == ("Virgin Mojito", "en")
    assert name(params={"lang": "uk"}) == ("Безалкогольний мохіто", "uk")
    assert name(headers={"Accept-Language": "ru-RU,ru;q=0.9,en;q=0.5"})[1] == "ru"
    assert name(params={"lang": "en"}, headers={"Accept-Language": "ru"})[1] == "en"
    assert api.get(API + "/cocktails", params={"lang": "de"}).status_code == 422


def test_missing_translation_falls_back_to_english(api: TestClient, db: Session) -> None:
    make_cocktail(db, "english-only", [])
    body = get(api, "/cocktails/english-only", lang="ru")
    assert (body["name"], body["is_fallback"]) == ("English-Only", True)
    body = get(api, "/cocktails/virgin-mojito", lang="ru")
    assert body["is_fallback"] is False


def test_fallback_to_any_language_when_no_english(api: TestClient, db: Session) -> None:
    cocktail = Cocktail(slug="ru-only")
    cocktail.translations["ru"] = CocktailTranslation(locale="ru", name="Только русский")
    db.add(cocktail)
    db.flush()
    body = get(api, "/cocktails/ru-only", lang="uk")
    assert (body["name"], body["is_fallback"]) == ("Только русский", True)


# --- Ингредиенты и справочники ---------------------------------------------------


def test_ingredient_list(api: TestClient) -> None:
    body = get(api, "/ingredients", lang="ru", page_size=100)
    items = {i["slug"]: i for i in body["items"]}
    assert not any(i["is_alcoholic"] for i in items.values())
    assert PRIVATE_SLUGS.isdisjoint(items)
    names = [i["name"] for i in body["items"]]
    # Сортирует PostgreSQL по правилам языка: «ё» стоит рядом с «е».
    assert names == sorted(names, key=lambda n: n.lower().replace("ё", "е"))
    # Число коктейлей учитывает гейт: лайм-сок без флага — только в virgin-mojito.
    assert items["lime-juice"]["cocktail_count"] == 1
    assert items["lime-juice"]["category"]["name"] == "Соки"

    flagged = get(api, "/ingredients", include_alcoholic=True, page_size=100)
    counts = {i["slug"]: i["cocktail_count"] for i in flagged["items"]}
    assert counts["lime-juice"] == sum(
        any(line.ingredient == "lime-juice" for line in c.lines) for c in COCKTAILS
    )
    assert "white-rum" in counts and "public-rum" in counts


def test_ingredient_list_filters(api: TestClient) -> None:
    juices = get(api, "/ingredients", category="juices")
    assert {i["category"]["slug"] for i in juices["items"]} == {"juices"}
    spirits = get(api, "/ingredients", include_alcoholic=True, alcoholic=True, page_size=100)
    assert all(i["is_alcoholic"] for i in spirits["items"])
    assert get(api, "/ingredients", category="spirits")["total"] == 0


def test_ingredient_detail(api: TestClient) -> None:
    body = get(api, "/ingredients/white-rum", include_alcoholic=True, lang="uk")
    assert body["name"] == "Білий ром"
    assert body["abv"] == 40.0
    assert {c["slug"] for c in body["cocktails"]} == {"mojito", "daiquiri"}
    assert body["cocktail_count"] == 2

    lime = get(api, "/ingredients/lime-juice", lang="ru")
    assert {c["slug"] for c in lime["cocktails"]} == {"virgin-mojito"}
    assert [s["slug"] for s in lime["substitutes"]] == ["lemon-juice"]


def test_categories(api: TestClient) -> None:
    body = get(api, "/ingredient-categories", lang="uk")
    assert [c["sort_order"] for c in body] == sorted(c["sort_order"] for c in body)
    assert body[0] == {
        "slug": "spirits",
        "name": "Міцний алкоголь",
        "is_fallback": False,
        "sort_order": 10,
    }


def test_tags(api: TestClient) -> None:
    flavors = get(api, "/tags", kind="flavor", lang="ru")
    assert flavors and {t["kind"] for t in flavors} == {"flavor"}
    assert len(get(api, "/tags")) == 8
    assert api.get(API + "/tags", params={"kind": "color"}).status_code == 422


def test_glasses_and_methods(api: TestClient) -> None:
    glasses = get(api, "/glasses", include_alcoholic=True, lang="ru")
    assert [g["slug"] for g in glasses] == list(GLASSES)
    counts = {g["slug"]: g["cocktail_count"] for g in glasses}
    assert counts["highball"] == sum(c.glass == "highball" for c in COCKTAILS)
    assert glasses[0]["name"] == GLASS_NAMES["rocks"]["ru"]

    gated = {g["slug"]: g["cocktail_count"] for g in get(api, "/glasses")}
    assert gated["rocks"] == 0  # негрони и олд фэшн — алкогольные

    methods = get(api, "/methods", lang="uk")
    assert [m["slug"] for m in methods] == list(METHODS)
    assert methods[0]["name"] == METHOD_NAMES["build"]["uk"]


def test_reference_names_complete() -> None:
    for names in (*GLASS_NAMES.values(), *METHOD_NAMES.values()):
        assert set(names) == {"ru", "uk", "en"} and all(names.values())


# --- Поиск -----------------------------------------------------------------------


def search(client: TestClient, q: str, **params: Any) -> tuple[list[str], list[str]]:
    body = get(client, "/search", q=q, **params)
    return [c["slug"] for c in body["cocktails"]], [i["slug"] for i in body["ingredients"]]


def test_search_typo(api: TestClient) -> None:
    cocktails, _ = search(api, "margarta", include_alcoholic=True)
    assert cocktails[0] == "margarita"


def test_search_hides_alcoholic_without_flag(api: TestClient) -> None:
    assert search(api, "margarita") == ([], [])
    cocktails, _ = search(api, "mojito")
    assert cocktails == ["virgin-mojito"]


def test_search_any_language_names_in_requested(api: TestClient) -> None:
    body = get(api, "/search", q="мохі", lang="en", include_alcoholic=True)
    assert [c["slug"] for c in body["cocktails"]][:2] == ["mojito", "virgin-mojito"]
    assert body["cocktails"][0]["name"] == "Mojito"


def test_search_prefix_ranks_first(api: TestClient) -> None:
    _, ingredients = search(api, "лайм", lang="ru")
    assert ingredients[0] == "lime"
    assert "lime-juice" in ingredients


def test_search_yo_insensitive(api: TestClient, db: Session) -> None:
    ingredient = make_ingredient(db, "black-currant")
    ingredient.translations["ru"] = IngredientTranslation(locale="ru", name="Чёрная смородина")
    db.flush()
    assert search(api, "черная")[1] == ["black-currant"]
    assert search(api, "ЧЁРНАЯ")[1] == ["black-currant"]


def test_search_like_wildcards_are_literal(api: TestClient) -> None:
    assert search(api, "%%", include_alcoholic=True) == ([], [])
    assert search(api, "__", include_alcoholic=True) == ([], [])


def test_search_limit_and_validation(api: TestClient) -> None:
    cocktails, ingredients = search(api, "ro", include_alcoholic=True, limit=1)
    assert len(cocktails) <= 1 and len(ingredients) <= 1
    for params in ({"q": "a"}, {"q": "x" * 101}, {"q": "ab", "limit": 21}, {}):
        assert api.get(API + "/search", params=params).status_code == 422


# --- Защита от злоупотреблений (ревью этапа 2) ------------------------------------


@pytest.mark.parametrize("name", ["tag", "ingredient"])
def test_filter_list_length_is_limited(api: TestClient, name: str) -> None:
    ten = [f"slug-{i}" for i in range(10)]
    assert api.get(API + "/cocktails", params={name: ten}).status_code == 200
    assert api.get(API + "/cocktails", params={name: [*ten, "one-more"]}).status_code == 422
    assert api.get(API + "/ingredients", params={"category": [*ten, "x"]}).status_code == 422


def test_repeated_filter_values_count_once(api: TestClient) -> None:
    assert all_cocktail_slugs(
        api, include_alcoholic=True, ingredient=["white-rum", "white-rum", "mint"]
    ) == {"mojito"}
    assert all_cocktail_slugs(api, include_alcoholic=True, tag=["classic", "classic"]) == {
        c.slug for c in COCKTAILS if "classic" in c.tags
    }


def test_unknown_filter_value_matches_nothing(api: TestClient) -> None:
    assert all_cocktail_slugs(api, include_alcoholic=True, tag=["classic", "no-such-tag"]) == set()


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/search", {"q": "ab\x00"}),
        ("/cocktails", {"tag": "sour\x00"}),
        ("/cocktails", {"ingredient": "mint\x00"}),
        ("/ingredients", {"category": "juices\x00"}),
        ("/cocktails/mojito%00", {}),
        ("/ingredients/mint%00", {}),
        ("/cocktails", {"tag": "Sour"}),
        ("/cocktails/MOJITO", {}),
        ("/cocktails/" + "a" * 101, {}),
    ],
)
def test_malformed_input_is_422_not_500(api: TestClient, path: str, params: dict) -> None:
    response = api.get(API + path, params=params)
    assert response.status_code == 422, response.text
    assert "detail" in response.json()


@pytest.mark.parametrize("q", ["  ", "a ", " a", "\t\n", "a\x00"])
def test_search_requires_two_non_space_characters(api: TestClient, q: str) -> None:
    assert api.get(API + "/search", params={"q": q}).status_code == 422


def test_search_collapses_spaces(api: TestClient) -> None:
    cocktails, _ = search(api, "  gin   tonic ", include_alcoholic=True)
    assert cocktails[0] == "gin-tonic"


def test_unexpected_errors_are_json(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import catalog

    def boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("secret internals")

    monkeypatch.setattr(catalog, "list_tags", boom)
    with TestClient(api.app, raise_server_exceptions=False) as client:
        response = client.get(API + "/tags")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}
    assert "secret" not in response.text
    # Обработчик 500 стоит снаружи middleware — заголовки он ставит сам.
    assert response.headers["x-content-type-options"] == "nosniff"
    assert len(response.headers["x-request-id"]) >= 8


# --- Этап 5: фолбэк по полям, лимит в карточке ингредиента, q и ранжирование ------


def test_fallback_per_field(api: TestClient, db: Session) -> None:
    """Русский перевод есть, но без шагов и описания — они берутся из английского."""
    cocktail = Cocktail(slug="half-translated")
    cocktail.translations["en"] = CocktailTranslation(
        locale="en", name="Half", description="English story.", instructions=["Stir.", "Serve."]
    )
    cocktail.translations["ru"] = CocktailTranslation(locale="ru", name="Половинка")
    db.add(cocktail)
    db.flush()
    body = get(api, "/cocktails/half-translated", lang="ru")
    assert (body["name"], body["is_fallback"]) == ("Половинка", False)
    assert body["instructions"] == ["Stir.", "Serve."]
    assert body["description"] == "English story."
    assert body["content_is_fallback"] is True

    english = get(api, "/cocktails/half-translated", lang="en")
    assert english["content_is_fallback"] is False
    seeded = get(api, "/cocktails/virgin-mojito", lang="ru")
    assert seeded["content_is_fallback"] is False


def test_ingredient_detail_limits_cocktails(api: TestClient, db: Session) -> None:
    mint = db.scalar(select(Ingredient).where(Ingredient.slug == "mint"))
    for number in range(14):
        make_cocktail(db, f"minty-{number}", [mint])
    body = get(api, "/ingredients/mint")
    assert len(body["cocktails"]) == 12
    assert body["cocktail_count"] == get(api, "/cocktails", ingredient="mint")["total"]
    assert body["cocktail_count"] > 12


def test_catalog_text_filter_and_relevance(api: TestClient) -> None:
    body = get(api, "/cocktails", q="мохито", lang="ru", include_alcoholic=True, sort="relevance")
    assert [c["slug"] for c in body["items"]][:2] == ["mojito", "virgin-mojito"]
    assert body["total"] == 2
    # Без подтверждения 18+ алкогольный мохито не виден и через q.
    assert [c["slug"] for c in get(api, "/cocktails", q="mojito")["items"]] == ["virgin-mojito"]
    assert get(api, "/cocktails", q="margarta", include_alcoholic=True)["total"] >= 1  # опечатка


@pytest.mark.parametrize("q", ["a", "  ", "a\x00b"])
def test_catalog_text_filter_validation(api: TestClient, q: str) -> None:
    assert api.get("/api/v1/cocktails", params={"q": q}).status_code == 422


def test_search_word_start_ranks_above_middle(api: TestClient, db: Session) -> None:
    for slug, name in [
        ("gin-and-tonic", "Gin and Tonic"),
        ("tonicity", "Tonicity"),
        ("atonic", "Atonic"),
    ]:
        cocktail = Cocktail(slug=slug)
        cocktail.translations["en"] = CocktailTranslation(locale="en", name=name)
        db.add(cocktail)
    db.flush()
    cocktails, _ = search(api, "tonic", include_alcoholic=True)
    # начало названия > начало слова > подстрока
    assert (
        cocktails.index("tonicity") < cocktails.index("gin-and-tonic") < cocktails.index("atonic")
    )


def test_catalog_text_filter_exact_before_fuzzy(api: TestClient, db: Session) -> None:
    for slug, name in [("whiskey-sour-x", "Whiskey Sour X"), ("funk-and-soul", "Funk and Soul")]:
        cocktail = Cocktail(slug=slug)
        cocktail.translations["en"] = CocktailTranslation(locale="en", name=name)
        db.add(cocktail)
    db.flush()
    # Есть точные совпадения — похожие по триграммам («Soul») в каталог не попадают.
    found = slugs(get(api, "/cocktails", q="sour", sort="name"))
    assert "whiskey-sour-x" in found
    assert "funk-and-soul" not in found
    # Точных нет — опечатка находит похожее.
    assert "funk-and-soul" in slugs(get(api, "/cocktails", q="funk and sooul"))
    # Подсказки по-прежнему нечёткие.
    cocktails, _ = search(api, "sour")
    assert "whiskey-sour-x" in cocktails
    # «Случайный» с текстом ищет так же, как каталог: точные совпадения важнее.
    random_found = {get(api, "/cocktails/random", q="sour")["slug"] for _ in range(15)}
    assert "funk-and-soul" not in random_found


def test_catalog_relevance_without_query_falls_back(api: TestClient) -> None:
    by_relevance = get(api, "/cocktails", sort="relevance", include_alcoholic=True)
    assert slugs(by_relevance) == slugs(get(api, "/cocktails", include_alcoholic=True))


def test_catalog_text_filter_combines_with_filters(api: TestClient) -> None:
    body = get(api, "/cocktails", q="mojito", ingredient="white-rum", include_alcoholic=True)
    assert slugs(body) == ["mojito"]
    assert (
        get(api, "/cocktails", q="mojito", ingredient="kahlua", include_alcoholic=True)["total"]
        == 0
    )


def test_random_and_ingredient_top_hide_alcoholic(api: TestClient) -> None:
    for _ in range(10):
        assert not get(api, "/cocktails/random")["is_alcoholic"]
    mint = get(api, "/ingredients/mint")
    assert mint["cocktails"]
    assert not any(c["is_alcoholic"] for c in mint["cocktails"])
    assert mint["cocktail_count"] == get(api, "/cocktails", ingredient="mint")["total"]
    assert (
        get(api, "/ingredients/mint", include_alcoholic=True)["cocktail_count"]
        > mint["cocktail_count"]
    )


def test_ingredient_list_by_slug(api: TestClient) -> None:
    assert sorted(slugs(get(api, "/ingredients", slug=["lime", "mint"]))) == ["lime", "mint"]
    # Без 18+ алкогольный ингредиент не отдаётся и так.
    assert slugs(get(api, "/ingredients", slug=["white-rum"])) == []
    assert slugs(get(api, "/ingredients", slug=["white-rum"], include_alcoholic=True)) == [
        "white-rum"
    ]
    assert api.get(API + "/ingredients", params={"slug": "Bad Slug"}).status_code == 422


def test_ingredient_list_text_and_basic_filters(api: TestClient) -> None:
    assert "lime" in slugs(get(api, "/ingredients", q="лайм", lang="ru"))
    assert "lime" in slugs(get(api, "/ingredients", q="lime"))
    assert "lime" in slugs(get(api, "/ingredients", q="limme"))  # опечатка — триграммы
    basic = get(api, "/ingredients", basic=True, page_size=100)
    assert basic["items"] and all(i["is_basic"] for i in basic["items"])
    assert not any(i["is_basic"] for i in get(api, "/ingredients", basic=False)["items"])
    assert api.get(API + "/ingredients", params={"q": "a"}).status_code == 422
    many = [f"slug-{n}" for n in range(100)]
    assert get(api, "/ingredients", slug=many)["total"] == 0
    assert api.get(API + "/ingredients", params={"slug": [*many, "x"]}).status_code == 422


# --- Заголовки и границы (этап 13) -----------------------------------------------


def test_error_responses_carry_language_headers(api: TestClient) -> None:
    for path, status in (("/cocktails/no-such-drink", 404), ("/cocktails/negroni", 451)):
        response = api.get(API + path, headers={"Accept-Language": "uk-UA"})
        assert response.status_code == status
        assert response.headers["content-language"] == "uk"
        assert "Accept-Language" in response.headers["vary"]


def test_every_response_has_nosniff(api: TestClient) -> None:
    for path in ("/health", "/cocktails", "/cocktails/no-such-drink"):
        assert api.get(API + path).headers["x-content-type-options"] == "nosniff"


def test_reference_lists_are_cacheable(api: TestClient) -> None:
    for path in ("/tags", "/glasses", "/methods", "/ingredient-categories"):
        response = api.get(API + path)
        assert response.headers["cache-control"] == "public, max-age=300", path
        assert "Accept-Language" in response.headers["vary"]
    # Списки коктейлей зависят от правок и гейта — не кешируются как справочник.
    assert "cache-control" not in api.get(API + "/cocktails").headers


def test_abv_range_must_be_ordered(api: TestClient) -> None:
    response = api.get(API + "/cocktails", params={"abv_min": 30, "abv_max": 10})
    assert response.status_code == 422
    assert response.json() == {"detail": "invalid_abv_range"}
    assert api.get(API + "/cocktails", params={"abv_min": 10, "abv_max": 10}).status_code == 200


def test_override_false_makes_cocktail_non_alcoholic(db: Session, db_client: TestClient) -> None:
    """Ручной флаг важнее состава: с ромом в рецепте коктейль виден без 18+."""
    rum = make_ingredient(db, "light-rum", is_alcoholic=True)
    cocktail = make_cocktail(db, "rum-flavoured-tea", [rum])
    cocktail.is_alcoholic_override = False
    db.flush()
    db.refresh(cocktail)
    assert cocktail.is_alcoholic is False
    assert "rum-flavoured-tea" in all_cocktail_slugs(db_client)
    assert get(db_client, "/cocktails/rum-flavoured-tea")["is_alcoholic"] is False
