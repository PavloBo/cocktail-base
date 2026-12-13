"""Личные данные вошедшего (этап 8): бар, избранное, оценки и заметки, список покупок."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    CocktailIngredient,
    Favorite,
    IngredientCategory,
    RatingNote,
    ShoppingListItem,
    Substitution,
    UserBarItem,
)
from app.services.personal import MAX_SHOPPING_ITEMS
from tests.conftest import PrivateCatalog
from tests.factories import make_cocktail, make_ingredient
from tests.test_auth import API, PASSWORD, csrf, login, post
from tests.test_me import signed_in

ALC = {"include_alcoholic": True}


def put(client: TestClient, path: str, json: dict | None = None, params: dict | None = None):  # type: ignore[no-untyped-def]
    return client.put(API + path, json=json, params=params, headers=csrf(client))


def delete(client: TestClient, path: str):  # type: ignore[no-untyped-def]
    return client.delete(API + path, headers=csrf(client))


def bar(client: TestClient) -> list[str]:
    return client.get(API + "/me/bar").json()["ingredients"]


def test_personal_endpoints_require_login(db_client: TestClient, db: Session) -> None:
    make_cocktail(db, "mojito", [make_ingredient(db, "mint")])
    for method, path in (
        ("get", "/me/bar"),
        ("put", "/me/bar/mint"),
        ("get", "/me/favorites"),
        ("put", "/me/favorites/mojito"),
        ("get", "/me/cocktails/mojito"),
        ("put", "/me/ratings/mojito"),
        ("get", "/me/shopping-list"),
        ("delete", "/me/shopping-list"),
    ):
        headers = csrf(db_client) if method != "get" else {}
        response = db_client.request(method, API + path, headers=headers, json={})
        assert response.status_code == 401, (method, path)


# --- Бар ----------------------------------------------------------------------


def test_bar_add_remove_and_order(
    db_client: TestClient, db: Session, private_catalog: PrivateCatalog
) -> None:
    signed_in(db_client, db)
    for slug in ("lime", "mint", "soda"):
        make_ingredient(db, slug)
    assert put(db_client, "/me/bar/mint").json() == {"ingredients": ["mint"]}
    put(db_client, "/me/bar/lime")
    # Повтор — без ошибки и без дубля.
    assert put(db_client, "/me/bar/mint").json() == {"ingredients": ["mint", "lime"]}
    assert put(db_client, "/me/bar/ghost").status_code == 404
    # Чужой приватный ингредиент не виден.
    assert put(db_client, "/me/bar/secret-syrup--mine").status_code == 404
    assert delete(db_client, "/me/bar/mint").json() == {"ingredients": ["lime"]}
    # Убрать отсутствующее — тоже без ошибки.
    assert delete(db_client, "/me/bar/soda").json() == {"ingredients": ["lime"]}


def test_replace_bar_keeps_order(
    db_client: TestClient, db: Session, private_catalog: PrivateCatalog
) -> None:
    signed_in(db_client, db)
    for slug in ("a-one", "b-two", "c-three"):
        make_ingredient(db, slug)
    put(db_client, "/me/bar/a-one")
    body = {"ingredients": ["c-three", "ghost", "a-one", "secret-syrup--mine", "b-two", "c-three"]}
    assert put(db_client, "/me/bar", body).json() == {"ingredients": ["c-three", "a-one", "b-two"]}
    assert bar(db_client) == ["c-three", "a-one", "b-two"]
    assert put(db_client, "/me/bar", {"ingredients": []}).json() == {"ingredients": []}
    assert put(db_client, "/me/bar", {"ingredients": ["Bad Slug"]}).status_code == 422


def test_bar_full(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    for n in range(101):
        make_ingredient(db, f"item-{n}")
    put(db_client, "/me/bar", {"ingredients": [f"item-{n}" for n in range(100)]})
    response = put(db_client, "/me/bar/item-100")
    assert (response.status_code, response.json()) == (409, {"detail": "bar_full"})
    # Уже имеющийся — не ошибка, даже при полном баре.
    assert put(db_client, "/me/bar/item-5").status_code == 200


def test_bars_are_separate(db_client: TestClient, db: Session) -> None:
    make_ingredient(db, "lime")
    signed_in(db_client, db)
    put(db_client, "/me/bar/lime")
    other = TestClient(db_client.app)
    signed_in(other, db, "boris@example.com")
    assert bar(other) == []
    delete(other, "/me/bar/lime")
    assert bar(db_client) == ["lime"]


# --- Избранное ----------------------------------------------------------------


def test_favorites(db_client: TestClient, db: Session, private_catalog: PrivateCatalog) -> None:
    user = signed_in(db_client, db)
    mint = make_ingredient(db, "mint")
    make_cocktail(db, "virgin-mojito", [mint])
    make_cocktail(db, "lemonade", [mint])
    assert put(db_client, "/me/favorites/virgin-mojito").status_code == 204
    assert put(db_client, "/me/favorites/lemonade").status_code == 204
    assert put(db_client, "/me/favorites/lemonade").status_code == 204
    # Алкогольный — только с 18+, как и его карточка.
    assert put(db_client, "/me/favorites/public-daiquiri").status_code == 451
    assert put(db_client, "/me/favorites/public-daiquiri", params=ALC).status_code == 204
    assert put(db_client, "/me/favorites/secret-daiquiri--mine", params=ALC).status_code == 404
    assert put(db_client, "/me/favorites/ghost").status_code == 404

    page = db_client.get(API + "/me/favorites").json()
    # Новое сверху; алкогольное без 18+ скрыто, но посчитано.
    assert [c["slug"] for c in page["items"]] == ["lemonade", "virgin-mojito"]
    assert (page["total"], page["hidden_alcoholic"]) == (2, 1)
    page = db_client.get(API + "/me/favorites", params={"include_alcoholic": True}).json()
    assert [c["slug"] for c in page["items"]] == ["public-daiquiri", "lemonade", "virgin-mojito"]
    assert page["hidden_alcoholic"] == 0
    page = db_client.get(API + "/me/favorites", params={"page_size": 1, "page": 2}).json()
    assert [c["slug"] for c in page["items"]] == ["virgin-mojito"]

    assert delete(db_client, "/me/favorites/lemonade").status_code == 204
    assert delete(db_client, "/me/favorites/lemonade").status_code == 204
    favorites = db.scalars(select(Favorite).where(Favorite.user_id == user.id)).all()
    assert len(favorites) == 2

    other = TestClient(db_client.app)
    signed_in(other, db, "boris@example.com")
    assert other.get(API + "/me/favorites").json()["total"] == 0


def test_owner_sees_own_private_cocktail(
    db_client: TestClient, db: Session, private_catalog: PrivateCatalog
) -> None:
    owner = private_catalog.owner
    owner.password_hash = hash_password(PASSWORD)
    owner.email_verified_at = owner.created_at
    db.flush()
    login(db_client, owner.email)
    assert put(db_client, "/me/favorites/secret-daiquiri--mine", params=ALC).status_code == 204
    state = db_client.get(API + "/me/cocktails/secret-daiquiri--mine", params=ALC).json()
    assert state["favorite"] is True


# --- Оценки и заметки ---------------------------------------------------------


def test_rating_and_note(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    make_cocktail(db, "lemonade", [make_ingredient(db, "lemon")])
    empty = db_client.get(API + "/me/cocktails/lemonade").json()
    assert empty == {"favorite": False, "rating": None, "note": None, "shopping": []}

    saved = put(db_client, "/me/ratings/lemonade", {"rating": 4, "note": "  Меньше сахара  "})
    assert saved.json() == {"rating": 4, "note": "Меньше сахара"}
    put(db_client, "/me/favorites/lemonade")
    state = db_client.get(API + "/me/cocktails/lemonade").json()
    assert state == {"favorite": True, "rating": 4, "note": "Меньше сахара", "shopping": []}

    # Целиком: без заметки — заметка убрана.
    assert put(db_client, "/me/ratings/lemonade", {"rating": 5}).json() == {
        "rating": 5,
        "note": None,
    }
    assert put(db_client, "/me/ratings/lemonade", {"note": "Только заметка"}).json() == {
        "rating": None,
        "note": "Только заметка",
    }
    # Пусто — запись удаляется.
    assert put(db_client, "/me/ratings/lemonade", {"rating": None, "note": "   "}).json() == {
        "rating": None,
        "note": None,
    }
    assert db.scalars(select(RatingNote)).all() == []
    put(db_client, "/me/ratings/lemonade", {"rating": 2})
    assert delete(db_client, "/me/ratings/lemonade").status_code == 204
    assert db_client.get(API + "/me/cocktails/lemonade").json()["rating"] is None


def test_rating_validation(
    db_client: TestClient, db: Session, private_catalog: PrivateCatalog
) -> None:
    signed_in(db_client, db)
    make_cocktail(db, "lemonade", [make_ingredient(db, "lemon")])
    for body in (
        {"rating": 0},
        {"rating": 6},
        {"rating": "five"},
        {"note": "x" * 2001},
        {"rating": 3, "user_id": 1},
    ):
        assert put(db_client, "/me/ratings/lemonade", body).status_code == 422, body
    assert put(db_client, "/me/ratings/lemonade", {"note": "x" * 2000}).status_code == 200
    assert (
        put(db_client, "/me/ratings/secret-daiquiri--mine", {"rating": 3}, ALC).status_code == 404
    )
    assert db_client.get(API + "/me/cocktails/secret-daiquiri--mine", params=ALC).status_code == 404


def test_ratings_are_private(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    make_cocktail(db, "lemonade", [make_ingredient(db, "lemon")])
    put(db_client, "/me/ratings/lemonade", {"rating": 5, "note": "Моё"})
    other = TestClient(db_client.app)
    signed_in(other, db, "boris@example.com")
    assert other.get(API + "/me/cocktails/lemonade").json()["note"] is None
    assert delete(other, "/me/ratings/lemonade").status_code == 204
    assert db_client.get(API + "/me/cocktails/lemonade").json()["note"] == "Моё"


# --- Список покупок -----------------------------------------------------------


def _shopping_catalog(db: Session) -> dict:
    """Мохито: ром, лайм, мята, сахар (базовый), содовая (опционально).
    Лимонад: лимон, сахар. Лайм заменяется лимоном."""
    fruit = IngredientCategory(slug="fruit", sort_order=2)
    spirits = IngredientCategory(slug="spirits", sort_order=1)
    db.add_all([fruit, spirits])
    db.flush()
    ing = {
        "rum": make_ingredient(db, "rum", is_alcoholic=True),
        "lime": make_ingredient(db, "lime"),
        "lemon": make_ingredient(db, "lemon"),
        "mint": make_ingredient(db, "mint"),
        "sugar": make_ingredient(db, "sugar"),
        "soda": make_ingredient(db, "soda"),
    }
    ing["rum"].category_id = spirits.id
    for slug in ("lime", "lemon", "mint"):
        ing[slug].category_id = fruit.id
    ing["sugar"].is_basic = True
    mojito = make_cocktail(db, "mojito", [ing[s] for s in ("rum", "lime", "mint", "sugar", "soda")])
    db.execute(
        CocktailIngredient.__table__.update()
        .where(
            CocktailIngredient.cocktail_id == mojito.id,
            CocktailIngredient.ingredient_id == ing["soda"].id,
        )
        .values(is_optional=True)
    )
    make_cocktail(db, "lemonade", [ing["lemon"], ing["sugar"]])
    make_cocktail(db, "mint-tea", [ing["mint"]])
    db.add(Substitution(ingredient_id=ing["lime"].id, substitute_id=ing["lemon"].id))
    db.flush()
    db.expire_all()
    return ing


def _items(response) -> list[tuple[str, list[str]]]:  # type: ignore[no-untyped-def]
    return [
        (item["ingredient"]["slug"], [c["slug"] for c in item["cocktails"]])
        for item in response.json()["items"]
    ]


def test_shopping_list_adds_what_is_missing(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    _shopping_catalog(db)
    put(db_client, "/me/bar/lemon")
    alc = {"include_alcoholic": True}

    added = db_client.post(
        API + "/me/shopping-list",
        params=alc,
        json={"cocktails": ["mojito"]},
        headers=csrf(db_client),
    )
    # Лайм закрыт лимоном из бара, сахар базовый, содовая опциональна. По категориям:
    # spirits (1) → fruit (2).
    assert _items(added) == [("rum", ["mojito"]), ("mint", ["mojito"])]
    assert added.json()["added"] == ["rum", "mint"]
    assert added.json()["items"][0]["category"]["slug"] == "spirits"

    again = post(db_client, "/me/shopping-list", {"cocktails": ["mint-tea", "lemonade"]})
    # Мята уже в списке — теперь и для чая; для лимонада всего хватает.
    assert again.json()["added"] == []
    assert _items(db_client.get(API + "/me/shopping-list", params=alc)) == [
        ("rum", ["mojito"]),
        ("mint", ["mojito", "mint-tea"]),
    ]
    state = db_client.get(API + "/me/cocktails/mojito", params=alc).json()
    assert state["shopping"] == ["mint", "rum"]

    # Без 18+ алкогольная позиция скрыта и посчитана, мохито в «для чего» не виден.
    plain = db_client.get(API + "/me/shopping-list")
    assert plain.json()["hidden_alcoholic"] == 1
    assert _items(plain) == [("mint", ["mint-tea"])]


def test_shopping_list_age_gate_and_unknown(
    db_client: TestClient, db: Session, private_catalog: PrivateCatalog
) -> None:
    signed_in(db_client, db)
    _shopping_catalog(db)
    gated = post(db_client, "/me/shopping-list", {"cocktails": ["mojito"]})
    assert (gated.status_code, gated.json()["age_gate"]) == (451, True)
    assert post(db_client, "/me/shopping-list", {"cocktails": ["ghost"]}).status_code == 404
    secret = post(db_client, "/me/shopping-list", {"cocktails": ["secret-daiquiri--mine"]})
    assert secret.status_code == 404
    assert post(db_client, "/me/shopping-list", {"cocktails": []}).status_code == 422
    too_many = {"cocktails": [f"c-{n}" for n in range(21)]}
    assert post(db_client, "/me/shopping-list", too_many).status_code == 422
    # Ничего не добавилось: ошибка в одном коктейле отменяет весь запрос.
    assert db.scalars(select(ShoppingListItem)).all() == []


def test_bought_moves_to_bar(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    _shopping_catalog(db)
    post(db_client, "/me/shopping-list", {"cocktails": ["mint-tea"]})
    assert post(db_client, "/me/shopping-list/mint/bought").status_code == 204
    assert bar(db_client) == ["mint"]
    assert db_client.get(API + "/me/shopping-list").json()["items"] == []
    assert post(db_client, "/me/shopping-list/mint/bought").status_code == 404
    # Ингредиент уже в баре — недостающего нет.
    assert post(db_client, "/me/shopping-list", {"cocktails": ["mint-tea"]}).json()["items"] == []


def test_bought_with_full_bar(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    _shopping_catalog(db)
    for n in range(100):
        make_ingredient(db, f"item-{n}")
    post(db_client, "/me/shopping-list", {"cocktails": ["mint-tea"]})
    put(db_client, "/me/bar", {"ingredients": [f"item-{n}" for n in range(100)]})
    response = post(db_client, "/me/shopping-list/mint/bought")
    assert (response.status_code, response.json()) == (409, {"detail": "bar_full"})
    # Позиция осталась в списке.
    assert len(db_client.get(API + "/me/shopping-list").json()["items"]) == 1


def test_remove_and_clear_shopping_list(db_client: TestClient, db: Session) -> None:
    user = signed_in(db_client, db)
    _shopping_catalog(db)
    post(db_client, "/me/shopping-list", {"cocktails": ["mint-tea", "lemonade"]})
    other = TestClient(db_client.app)
    signed_in(other, db, "boris@example.com")
    # Чужую позицию не убрать и не «купить».
    assert delete(other, "/me/shopping-list/mint").status_code == 404
    assert post(other, "/me/shopping-list/mint/bought").status_code == 404
    assert bar(other) == []

    assert delete(db_client, "/me/shopping-list/mint").status_code == 204
    assert delete(db_client, "/me/shopping-list/mint").status_code == 404
    post(db_client, "/me/shopping-list", {"cocktails": ["mint-tea"]})
    assert delete(db_client, "/me/shopping-list").status_code == 204
    items = db.scalars(select(ShoppingListItem).where(ShoppingListItem.user_id == user.id))
    assert items.all() == []


def test_shopping_list_limit(db_client: TestClient, db: Session) -> None:
    user = signed_in(db_client, db)
    _shopping_catalog(db)
    fillers = [make_ingredient(db, f"filler-{n}") for n in range(MAX_SHOPPING_ITEMS)]
    db.add_all(ShoppingListItem(user_id=user.id, ingredient_id=i.id) for i in fillers)
    db.flush()
    response = post(db_client, "/me/shopping-list", {"cocktails": ["mint-tea"]})
    assert (response.status_code, response.json()) == (409, {"detail": "shopping_list_full"})


def test_deleted_cocktail_disappears_from_item(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    _shopping_catalog(db)
    post(db_client, "/me/shopping-list", {"cocktails": ["mint-tea"]})
    item = db.scalar(select(ShoppingListItem))
    assert item is not None
    item.for_cocktail_ids = [*item.for_cocktail_ids, 999_999]
    db.flush()
    assert _items(db_client.get(API + "/me/shopping-list")) == [("mint", ["mint-tea"])]


def test_account_delete_removes_personal_data(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    _shopping_catalog(db)
    put(db_client, "/me/bar/lime")
    put(db_client, "/me/favorites/lemonade")
    put(db_client, "/me/ratings/lemonade", {"rating": 3})
    post(db_client, "/me/shopping-list", {"cocktails": ["mint-tea"]})
    response = db_client.request(
        "DELETE", API + "/me", json={"password": PASSWORD}, headers=csrf(db_client)
    )
    assert response.status_code == 204
    for model in (UserBarItem, Favorite, RatingNote, ShoppingListItem):
        assert db.scalars(select(model)).all() == [], model


# --- Ревью этапа 8 ------------------------------------------------------------


def test_control_characters_are_rejected(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    make_cocktail(db, "lemonade", [make_ingredient(db, "lemon")])
    # NUL PostgreSQL в text не принимает — раньше это был 500.
    for note in ("a\x00b", "bell\x07"):
        assert put(db_client, "/me/ratings/lemonade", {"note": note}).status_code == 422
    ok = put(db_client, "/me/ratings/lemonade", {"note": "строка 1\nстрока 2\tтаб"})
    assert ok.json()["note"] == "строка 1\nстрока 2\tтаб"
    for name in ("An\x00na", "Anna\nAdmin"):
        response = db_client.patch(
            API + "/me", json={"display_name": name}, headers=csrf(db_client)
        )
        assert response.status_code == 422, name


def test_personal_age_gate(
    db_client: TestClient, db: Session, private_catalog: PrivateCatalog
) -> None:
    signed_in(db_client, db)
    for request in (
        lambda: db_client.get(API + "/me/cocktails/public-daiquiri"),
        lambda: put(db_client, "/me/favorites/public-daiquiri"),
        lambda: put(db_client, "/me/ratings/public-daiquiri", {"rating": 5}),
    ):
        response = request()
        assert (response.status_code, response.json().get("age_gate")) == (451, True)
    put(db_client, "/me/favorites/public-daiquiri", params=ALC)
    put(db_client, "/me/ratings/public-daiquiri", {"rating": 5}, ALC)
    # Убрать можно и без 18+.
    assert delete(db_client, "/me/favorites/public-daiquiri").status_code == 204
    assert delete(db_client, "/me/ratings/public-daiquiri").status_code == 204
    assert put(db_client, "/me/ratings/public-daiquiri", {"rating": None}).status_code == 200
    assert db.scalars(select(Favorite)).all() == []
    assert db.scalars(select(RatingNote)).all() == []
    # Бар — свой набор пользователя: алкогольный ингредиент добавляется и без 18+.
    assert put(db_client, "/me/bar/public-rum").status_code == 200


def test_shopping_skips_alcoholic_without_age_gate(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    bitters = make_ingredient(db, "bitters", is_alcoholic=True)
    tonic = make_ingredient(db, "tonic")
    cocktail = make_cocktail(db, "bitter-tonic", [bitters, tonic])
    cocktail.is_alcoholic_override = False
    db.flush()
    db.expire_all()
    added = post(db_client, "/me/shopping-list", {"cocktails": ["bitter-tonic"]}).json()
    # Без 18+ биттер в список не попадает: там он всё равно был бы скрыт.
    assert (added["added"], added["hidden_alcoholic"]) == (["tonic"], 0)
    with_gate = db_client.post(
        API + "/me/shopping-list",
        params=ALC,
        json={"cocktails": ["bitter-tonic"]},
        headers=csrf(db_client),
    )
    assert with_gate.json()["added"] == ["bitters"]


def test_bought_when_already_in_bar(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    _shopping_catalog(db)
    for n in range(99):
        make_ingredient(db, f"item-{n}")
    post(db_client, "/me/shopping-list", {"cocktails": ["mint-tea"]})
    put(db_client, "/me/bar", {"ingredients": ["mint", *(f"item-{n}" for n in range(99))]})
    # Бар полон, но мята уже в нём — «куплено» проходит, позиция уходит из списка.
    assert post(db_client, "/me/shopping-list/mint/bought").status_code == 204
    assert db_client.get(API + "/me/shopping-list").json()["items"] == []
    assert put(db_client, "/me/bar/mint").status_code == 200
