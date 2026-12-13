"""Свои рецепты и свои ингредиенты (этап 9): видны только владельцу, участвуют в
его подборе, баре и списке покупок."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Cocktail, Favorite, Ingredient, User, UserBarItem
from app.services import recipes as recipes_service
from tests.factories import make_cocktail, make_ingredient, make_user
from tests.test_auth import API, csrf, login, make_verified, post
from tests.test_me import signed_in
from tests.test_personal import ALC, delete, put

LIME = {"ingredient": "lime", "amount": 20, "unit": "ml"}


@pytest.fixture
def basics(db: Session) -> dict[str, Ingredient]:
    return {
        "lime": make_ingredient(db, "lime"),
        "rum": make_ingredient(db, "rum", is_alcoholic=True),
        "mint": make_ingredient(db, "mint"),
    }


def recipe(name: str = "Garden Fizz", **changes: object) -> dict:
    body: dict = {
        "locale": "en",
        "name": name,
        "description": "Fresh.",
        "instructions": ["Muddle.", "Top up."],
        "glass": "highball",
        "method": "build",
        "difficulty": 1,
        "ingredients": [LIME, {"ingredient": "mint", "is_optional": True}],
    }
    return body | changes


def create(client: TestClient, body: dict | None = None):  # type: ignore[no-untyped-def]
    return post(client, "/me/recipes", body or recipe())


def own_ingredient(client: TestClient, name: str = "Elderflower cordial", **changes: object):  # type: ignore[no-untyped-def]
    return post(client, "/me/ingredients", {"locale": "en", "name": name} | changes)


def other_client(db_client: TestClient, db: Session) -> TestClient:
    other = TestClient(db_client.app)
    make_verified(db, "bob@example.com")
    assert login(other, "bob@example.com").status_code == 200
    return other


def test_recipes_require_login(db_client: TestClient) -> None:
    assert db_client.get(API + "/me/recipes").status_code == 401
    assert db_client.get(API + "/me/ingredients").status_code == 401
    assert post(db_client, "/me/recipes", recipe()).status_code == 401


def test_create_and_read_recipe(db_client: TestClient, db: Session, basics: dict) -> None:
    user = signed_in(db_client, db)
    response = create(db_client)
    assert response.status_code == 201
    body = response.json()
    assert body["slug"] == f"garden-fizz--u{user.id}"
    assert body["name"] == "Garden Fizz" and body["locale"] == "en"
    assert body["instructions"] == ["Muddle.", "Top up."]
    lines = [
        (line["ingredient"]["slug"], line["amount"], line["unit"], line["is_optional"])
        for line in body["ingredients"]
    ]
    assert lines == [("lime", 20, "ml", False), ("mint", None, None, True)]
    assert body["is_alcoholic"] is False

    # Карточка — обычная, но только владельцу; на другом языке — тот же текст.
    card = db_client.get(API + f"/cocktails/{body['slug']}", params={"lang": "ru"}).json()
    assert card["name"] == "Garden Fizz" and card["is_fallback"] is True
    assert card["recipe_id"] == body["id"] and card["is_private"] is True
    assert db_client.get(API + f"/me/recipes/{body['id']}").json() == body

    listing = db_client.get(API + "/me/recipes").json()
    assert [item["id"] for item in listing["items"]] == [body["id"]]


def test_recipe_is_private(db_client: TestClient, db: Session, basics: dict) -> None:
    signed_in(db_client, db)
    created = create(db_client).json()
    other = other_client(db_client, db)
    guest = TestClient(db_client.app)
    for client in (other, guest):
        assert client.get(API + f"/cocktails/{created['slug']}").status_code == 404
    assert other.get(API + f"/me/recipes/{created['id']}").status_code == 404
    assert put(other, f"/me/recipes/{created['id']}", recipe("Stolen")).status_code == 404
    assert delete(other, f"/me/recipes/{created['id']}").status_code == 404
    assert other.get(API + "/me/recipes").json()["items"] == []
    # В публичном каталоге и поиске своего рецепта нет — даже у владельца.
    for client in (db_client, other):
        catalog = client.get(API + "/cocktails", params={"q": "garden"}).json()
        assert catalog["total"] == 0
        assert client.get(API + "/search", params={"q": "garden"}).json()["cocktails"] == []


def test_recipe_slug_from_cyrillic_and_unique(
    db_client: TestClient, db: Session, basics: dict
) -> None:
    user = signed_in(db_client, db)
    first = create(db_client, recipe("Летний пунш", locale="ru")).json()
    second = create(db_client, recipe("Летний  пунш!", locale="ru")).json()
    assert first["slug"] == f"letniy-punsh--u{user.id}"
    assert second["slug"] == f"letniy-punsh-2--u{user.id}"


def test_recipe_validation(db_client: TestClient, db: Session, basics: dict) -> None:
    signed_in(db_client, db)
    for bad in (
        recipe(name="  "),
        recipe(ingredients=[]),
        recipe(ingredients=[LIME, LIME]),
        recipe(ingredients=[{"ingredient": "lime", "amount": 20}]),  # количество без единицы
        recipe(ingredients=[{"ingredient": "lime", "amount": 20, "unit": "bucket"}]),
        recipe(glass="bucket"),
        recipe(instructions=["ok", "bad\x00"]),
        recipe(locale="de"),
        recipe(owner_id=1),
    ):
        assert create(db_client, bad).status_code == 422, bad
    unknown = create(db_client, recipe(ingredients=[{"ingredient": "dragon-fruit"}]))
    assert unknown.status_code == 422
    assert unknown.json()["detail"] == {"code": "unknown_ingredient", "values": ["dragon-fruit"]}


def test_update_recipe_keeps_slug(db_client: TestClient, db: Session, basics: dict) -> None:
    signed_in(db_client, db)
    created = create(db_client).json()
    changed = recipe(
        "Rum Fizz",
        locale="ru",
        description=None,
        instructions=["Взболтать."],
        ingredients=[{"ingredient": "rum", "amount": 40, "unit": "ml"}, LIME],
    )
    # Без 18+ ром не выбрать: он не виден, как в каталоге.
    hidden = put(db_client, f"/me/recipes/{created['id']}", changed)
    assert hidden.status_code == 422
    assert hidden.json()["detail"] == {"code": "unknown_ingredient", "values": ["rum"]}
    response = put(db_client, f"/me/recipes/{created['id']}", changed, params=ALC)
    assert response.status_code == 200
    body = response.json()
    assert body["slug"] == created["slug"]
    assert body["name"] == "Rum Fizz" and body["locale"] == "ru" and body["description"] is None
    assert [line["ingredient"]["slug"] for line in body["ingredients"]] == ["rum", "lime"]
    assert body["is_alcoholic"] is True  # пересчитал триггер БД
    # Алкогольный рецепт без 18+ скрыт, как всё алкогольное.
    assert db_client.get(API + "/me/recipes").json() == {"items": [], "hidden_alcoholic": 1}
    assert db_client.get(API + f"/cocktails/{created['slug']}").status_code == 451
    assert db_client.get(API + f"/cocktails/{created['slug']}", params=ALC).status_code == 200
    # И форма правки — тоже под гейтом.
    assert db_client.get(API + f"/me/recipes/{created['id']}").status_code == 451
    assert db_client.get(API + f"/me/recipes/{created['id']}", params=ALC).status_code == 200
    assert put(db_client, f"/me/recipes/{created['id']}", changed).status_code == 451


def test_delete_recipe_removes_personal_data(
    db_client: TestClient, db: Session, basics: dict
) -> None:
    signed_in(db_client, db)
    created = create(db_client).json()
    assert put(db_client, f"/me/favorites/{created['slug']}").status_code == 204
    assert delete(db_client, f"/me/recipes/{created['id']}").status_code == 204
    assert db_client.get(API + f"/cocktails/{created['slug']}").status_code == 404
    assert db.scalars(select(Favorite)).all() == []
    assert delete(db_client, f"/me/recipes/{created['id']}").status_code == 404


def test_recipe_limit(
    db_client: TestClient, db: Session, basics: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    signed_in(db_client, db)
    monkeypatch.setattr(recipes_service, "MAX_RECIPES", 1)
    assert create(db_client).status_code == 201
    response = create(db_client)
    assert response.status_code == 409 and response.json()["detail"] == "recipes_full"


# --- Свои ингредиенты ------------------------------------------------------------


def test_own_ingredient_crud(db_client: TestClient, db: Session, basics: dict) -> None:
    user = signed_in(db_client, db)
    response = own_ingredient(db_client, "Бузиновый сироп", locale="ru")
    assert response.status_code == 201
    created = response.json()
    assert created["slug"] == f"buzinovyy-sirop--u{user.id}"
    assert created["is_private"] is True and created["recipe_count"] == 0

    body = recipe(ingredients=[LIME, {"ingredient": created["slug"], "amount": 10, "unit": "ml"}])
    recipe_id = create(db_client, body).json()["id"]
    listing = db_client.get(API + "/me/ingredients").json()
    assert [(i["slug"], i["recipe_count"]) for i in listing] == [(created["slug"], 1)]

    liqueur = {"locale": "ru", "name": "Ликёр бузины", "is_alcoholic": True, "abv": 20}
    path = f"/me/ingredients/{created['id']}"
    assert put(db_client, path, liqueur).status_code == 451  # алкогольное — только с 18+
    update = put(db_client, path, liqueur, params=ALC)
    assert update.status_code == 200
    assert update.json()["name"] == "Ликёр бузины" and update.json()["abv"] == 20
    assert update.json()["slug"] == created["slug"]
    # Рецепт с ним стал алкогольным (триггер БД).
    recipe_view = db_client.get(API + f"/me/recipes/{recipe_id}", params=ALC).json()
    assert recipe_view["is_alcoholic"] is True
    # Без 18+ свой алкогольный ингредиент скрыт из списка, как и в каталоге.
    assert db_client.get(API + "/me/ingredients").json() == []
    assert len(db_client.get(API + "/me/ingredients", params=ALC).json()) == 1

    in_use = delete(db_client, f"/me/ingredients/{created['id']}")
    assert in_use.status_code == 409 and in_use.json()["detail"] == "ingredient_in_use"
    assert delete(db_client, f"/me/recipes/{recipe_id}").status_code == 204
    assert delete(db_client, f"/me/ingredients/{created['id']}").status_code == 204
    assert db_client.get(API + "/me/ingredients", params=ALC).json() == []


def test_alcoholic_own_ingredient_needs_age_confirmation(
    db_client: TestClient, db: Session
) -> None:
    signed_in(db_client, db)
    assert own_ingredient(db_client, is_alcoholic=True, abv=20).status_code == 451
    created = post(
        db_client,
        "/me/ingredients",
        {"locale": "en", "name": "Cordial", "is_alcoholic": True, "abv": 20},
        params=ALC,
    )
    assert created.status_code == 201


def test_step_may_span_lines_and_unit_needs_amount(
    db_client: TestClient, db: Session, basics: dict
) -> None:
    signed_in(db_client, db)
    created = create(db_client, recipe(instructions=["Shake with ice.\nStrain."]))
    assert created.status_code == 201
    assert created.json()["instructions"] == ["Shake with ice.\nStrain."]
    # Без количества — только «долить» или без единицы.
    soda = {"ingredient": "mint", "unit": "top"}
    assert create(db_client, recipe("Top", ingredients=[soda])).status_code == 201
    loose = {"ingredient": "mint", "unit": "ml"}
    assert create(db_client, recipe("Loose", ingredients=[loose])).status_code == 422


def test_viewer_header_detects_expired_session(
    db_client: TestClient, db: Session, basics: dict
) -> None:
    user = signed_in(db_client, db)
    slug = create(db_client).json()["slug"]
    mine = {"X-Viewer": str(user.id)}
    card = db_client.get(API + f"/cocktails/{slug}", headers=mine)
    assert card.status_code == 200
    # Ответ зависит от вошедшего — общим кешам его не хранить.
    assert card.headers["Cache-Control"] == "private, no-store"
    # Access-cookie истекла (браузер её выбросил): клиент считает себя вошедшим —
    # сервер не выдаёт «не найдено», а просит обновить сессию.
    db_client.cookies.delete("access_token", path="/api")
    for request in (
        lambda: db_client.get(API + f"/cocktails/{slug}", headers=mine),
        lambda: db_client.get(API + "/ingredients", headers=mine),
        lambda: db_client.get(API + "/ingredients/lime", headers=mine),
        lambda: db_client.post(API + "/match", json={"ingredients": ["lime"]}, headers=mine),
    ):
        response = request()
        assert response.status_code == 401 and response.json()["detail"] == "session_expired"
    # Без заголовка — обычный гость.
    db_client.headers.pop("X-Viewer")
    guest = db_client.get(API + f"/cocktails/{slug}")
    assert guest.status_code == 404 and "Cache-Control" not in guest.headers


def test_private_records_need_viewer_header(
    db_client: TestClient, db: Session, basics: dict
) -> None:
    signed_in(db_client, db)
    slug = create(db_client).json()["slug"]
    own = own_ingredient(db_client).json()["slug"]
    # Cookie жива, но клиент не сказал, кто он: ответ гостя, который клиент
    # и закеширует как гостевой — своих записей в нём нет.
    db_client.headers.pop("X-Viewer")
    assert db_client.get(API + f"/cocktails/{slug}").status_code == 404
    assert db_client.get(API + f"/ingredients/{own}").status_code == 404
    listed = db_client.get(API + "/ingredients").json()["items"]
    assert own not in {item["slug"] for item in listed}
    # Личные данные /me/* — тоже не для общих кешей.
    assert db_client.get(API + "/me/recipes").headers["Cache-Control"] == "private, no-store"


def test_own_recipes_come_first_on_ingredient_card(
    db_client: TestClient, db: Session, basics: dict
) -> None:
    for number in range(13):
        cocktail = make_cocktail(db, f"public-{number}", ingredients=[basics["lime"]])
        cocktail.popularity = 100 + number
    db.commit()
    signed_in(db_client, db)
    slug = create(db_client).json()["slug"]
    card = db_client.get(API + "/ingredients/lime").json()
    assert card["cocktail_count"] == 13
    assert card["cocktails"][0]["slug"] == slug


def test_public_ingredient_counts_public_cocktails(
    db_client: TestClient, db: Session, basics: dict
) -> None:
    make_cocktail(db, "daiquiri", ingredients=[basics["lime"]])
    signed_in(db_client, db)
    slug = create(db_client).json()["slug"]
    card = db_client.get(API + "/ingredients/lime").json()
    # Число — как в каталоге по ссылке «все N»; свой рецепт при этом в карточке есть.
    assert card["cocktail_count"] == 1
    assert {c["slug"] for c in card["cocktails"]} == {"daiquiri", slug}
    listed = db_client.get(API + "/ingredients", params={"slug": "lime"}).json()["items"]
    assert listed[0]["cocktail_count"] == 1


def test_own_ingredient_validation(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    assert own_ingredient(db_client, abv=40).status_code == 422  # крепость без алкоголя
    assert own_ingredient(db_client, is_alcoholic=True, abv=140).status_code == 422
    unknown = own_ingredient(db_client, category="nope")
    assert unknown.status_code == 422
    assert unknown.json()["detail"] == {"code": "unknown_category", "values": ["nope"]}


def test_own_ingredient_is_private(db_client: TestClient, db: Session, basics: dict) -> None:
    signed_in(db_client, db)
    created = own_ingredient(db_client).json()
    other = other_client(db_client, db)
    # Владелец видит свой ингредиент в списке (для бара и формы) и его карточку.
    mine = db_client.get(API + "/ingredients", params={"q": "elderflower"}).json()
    assert [i["slug"] for i in mine["items"]] == [created["slug"]]
    assert db_client.get(API + f"/ingredients/{created['slug']}").status_code == 200
    assert other.get(API + "/ingredients", params={"q": "elderflower"}).json()["total"] == 0
    assert other.get(API + f"/ingredients/{created['slug']}").status_code == 404
    renamed = put(other, f"/me/ingredients/{created['id']}", {"locale": "en", "name": "X"})
    assert renamed.status_code == 404
    # Чужой ингредиент в свой рецепт не взять.
    stolen = create(other, recipe(ingredients=[{"ingredient": created["slug"]}]))
    assert stolen.status_code == 422
    assert put(other, f"/me/bar/{created['slug']}").status_code == 404


# --- Подбор, бар и список покупок -------------------------------------------------


def test_own_recipe_in_match_only_for_owner(
    db_client: TestClient, db: Session, basics: dict
) -> None:
    signed_in(db_client, db)
    cordial = own_ingredient(db_client).json()["slug"]
    body = recipe(ingredients=[LIME, {"ingredient": cordial, "amount": 10, "unit": "ml"}])
    slug = create(db_client, body).json()["slug"]
    bar = {"ingredients": ["lime", cordial]}

    found = post(db_client, "/match", bar).json()
    assert [item["cocktail"]["slug"] for item in found["items"]] == [slug]
    assert found["items"][0]["missing"] == []
    # Свой ингредиент засчитывается: без него в баре — одного не хватает.
    partial = post(db_client, "/match", {"ingredients": ["lime"]}).json()
    assert [m["slug"] for m in partial["items"][0]["missing"]] == [cordial]

    other = other_client(db_client, db)
    assert post(other, "/match", bar).json()["items"] == []
    assert post(TestClient(db_client.app), "/match", bar).json()["items"] == []


def test_own_ingredient_in_bar_closes_shopping_list(
    db_client: TestClient, db: Session, basics: dict
) -> None:
    signed_in(db_client, db)
    cordial = own_ingredient(db_client).json()["slug"]
    body = recipe(ingredients=[LIME, {"ingredient": cordial, "amount": 10, "unit": "ml"}])
    slug = create(db_client, body).json()["slug"]
    assert put(db_client, f"/me/bar/{cordial}").status_code == 200
    added = post(db_client, "/me/shopping-list", {"cocktails": [slug]}).json()["added"]
    assert added == ["lime"]  # свой ингредиент из бара «есть»


def test_deleting_account_with_own_recipes(
    db_client: TestClient, db: Session, basics: dict
) -> None:
    user = signed_in(db_client, db)
    cordial = own_ingredient(db_client).json()["slug"]
    create(db_client, recipe(ingredients=[{"ingredient": cordial}]))
    response = db_client.request(
        "DELETE", API + "/me", json={"password": "correct horse battery"}, headers=csrf(db_client)
    )
    assert response.status_code == 204
    assert db.get(User, user.id) is None
    assert db.scalars(select(Cocktail).where(Cocktail.owner_id.is_not(None))).all() == []


# --- Ограничения БД ---------------------------------------------------------------


def test_database_keeps_private_records_with_owner(db: Session) -> None:
    alice, bob = make_user(db, "alice@example.com"), make_user(db, "bob@example.com")
    secret = make_ingredient(db, "secret--alice", owner=alice)
    drink = make_cocktail(db, "drink--alice", [secret], owner=alice)  # своё в своём — можно
    with pytest.raises(IntegrityError), db.begin_nested():
        make_cocktail(db, "drink--bob", [secret], owner=bob)
    with pytest.raises(IntegrityError), db.begin_nested():
        make_cocktail(db, "public-drink", [secret])
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(Favorite(user_id=bob.id, cocktail_id=drink.id))
        db.flush()
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(UserBarItem(user_id=bob.id, ingredient_id=secret.id))
        db.flush()
    db.add(UserBarItem(user_id=alice.id, ingredient_id=secret.id))
    db.flush()


def test_name_order_uses_display_fallback(db_client: TestClient, db: Session) -> None:
    # Ингредиент только с русским названием в украинском списке стоит по этому
    # названию (как и показан), а не по slug.
    signed_in(db_client, db)
    make_ingredient(db, "apple")  # en «Apple»
    make_ingredient(db, "zucchini")  # en «Zucchini»
    own_ingredient(db_client, "Банан", locale="ru")
    items = db_client.get(API + "/ingredients", params={"lang": "uk"}).json()["items"]
    assert [item["name"] for item in items] == ["Apple", "Zucchini", "Банан"]
