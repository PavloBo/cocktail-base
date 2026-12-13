"""Админка (этап 10): доступ только для роли admin, CRUD контента, импорт, фото, роли."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cli import make_admin
from app.models import Cocktail, ImportExclusion, Ingredient, Substitution, User
from tests.conftest import PrivateCatalog
from tests.factories import make_cocktail, make_ingredient
from tests.test_auth import API, csrf, make_verified
from tests.test_cocktaildb_import import FixtureSource
from tests.test_me import signed_in

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def as_admin(client: TestClient, db: Session, email: str = "admin@example.com") -> User:
    user = signed_in(client, db, email)
    user.role = "admin"
    db.flush()
    return user


def call(client: TestClient, method: str, path: str, json: Any = None, **kwargs: Any):  # type: ignore[no-untyped-def]
    headers = csrf(client) if method != "GET" else {}
    return client.request(method, API + "/admin" + path, json=json, headers=headers, **kwargs)


def cocktail_body(slug: str = "sunrise", **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "slug": slug,
        "translations": {
            "en": {"name": "Sunrise", "instructions": ["Build over ice.", "Stir."]},
            "ru": {"name": "Рассвет", "instructions": ["Собрать на льду.", "Размешать."]},
            "uk": {
                "name": "Світанок",
                "instructions": ["Зібрати на льоду.", "Розмішати."],
                "is_reviewed": False,
            },
        },
        "glass": "highball",
        "method": "build",
        "difficulty": 1,
        "ingredients": [
            {"ingredient": "orange-juice", "amount": 120, "unit": "ml"},
            {"ingredient": "grenadine", "amount": 15, "unit": "ml", "is_optional": True},
        ],
    }
    return body | overrides


@pytest.fixture
def juices(db: Session) -> tuple[Ingredient, Ingredient]:
    return make_ingredient(db, "orange-juice"), make_ingredient(db, "grenadine")


# --- Доступ ------------------------------------------------------------------

ENDPOINTS: list[tuple[str, str, Any]] = [
    ("GET", "/cocktails", None),
    ("POST", "/cocktails", {}),
    ("GET", "/cocktails/1", None),
    ("PUT", "/cocktails/1", {}),
    ("DELETE", "/cocktails/1", None),
    ("GET", "/ingredients", None),
    ("POST", "/ingredients", {}),
    ("GET", "/ingredients/1", None),
    ("PUT", "/ingredients/1", {}),
    ("DELETE", "/ingredients/1", None),
    ("GET", "/categories", None),
    ("POST", "/categories", {}),
    ("PUT", "/categories/1", {}),
    ("DELETE", "/categories/1", None),
    ("GET", "/tags", None),
    ("POST", "/tags", {}),
    ("PUT", "/tags/1", {}),
    ("DELETE", "/tags/1", None),
    ("GET", "/substitutions", None),
    ("PUT", "/substitutions/a/b", {}),
    ("DELETE", "/substitutions/a/b", None),
    ("GET", "/translations", None),
    ("POST", "/uploads", None),
    ("GET", "/import", None),
    ("POST", "/import", None),
    ("GET", "/users", None),
    ("PUT", "/users/1/role", {"role": "admin"}),
]


def test_every_admin_endpoint_is_covered(db_client: TestClient) -> None:
    paths = {
        (method, path)
        for path, item in db_client.app.openapi()["paths"].items()  # type: ignore[attr-defined]
        if path.startswith("/api/v1/admin")
        for method in item
    }
    assert len(paths) == len(ENDPOINTS)


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
def test_guest_gets_401(db_client: TestClient, method: str, path: str, body: Any) -> None:
    assert call(db_client, method, path, body).status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
def test_user_gets_403(
    db_client: TestClient, db: Session, method: str, path: str, body: Any
) -> None:
    signed_in(db_client, db)
    response = call(db_client, method, path, body)
    assert response.status_code == 403
    assert response.json()["detail"] == "admin_required"


@pytest.mark.parametrize(
    ("method", "path"), [(m, p) for m, p, _ in ENDPOINTS if m == "GET" and "/1" not in p]
)
def test_admin_reads_every_list(db_client: TestClient, db: Session, method: str, path: str) -> None:
    as_admin(db_client, db)
    response = call(db_client, method, path)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store"


def test_admin_writes_need_csrf(db_client: TestClient, db: Session, juices: Any) -> None:
    as_admin(db_client, db)
    response = db_client.post(API + "/admin/cocktails", json=cocktail_body())
    assert response.status_code == 403
    assert response.json()["detail"] == "csrf_failed"


def test_make_admin_cli(db: Session) -> None:
    user = make_verified(db, "boss@example.com")
    assert make_admin(db, " Boss@Example.com ")
    db.refresh(user)
    assert user.role == "admin"
    assert not make_admin(db, "nobody@example.com")


# --- Коктейли ---------------------------------------------------------------


def test_create_cocktail_in_three_languages_shows_in_catalog(
    db_client: TestClient, db: Session, juices: Any
) -> None:
    as_admin(db_client, db)
    response = call(db_client, "POST", "/cocktails", cocktail_body())
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["translations"]["uk"]["is_reviewed"] is False
    assert [line["ingredient"] for line in created["ingredients"]] == ["orange-juice", "grenadine"]
    assert created["is_alcoholic"] is False

    db_client.headers.pop("X-Viewer")
    for locale, name in (("ru", "Рассвет"), ("uk", "Світанок"), ("en", "Sunrise")):
        card = db_client.get(API + "/cocktails/sunrise", headers={"Accept-Language": locale})
        assert card.status_code == 200
        assert card.json()["name"] == name
    listing = db_client.get(API + "/cocktails", params={"q": "Рассвет"})
    assert [c["slug"] for c in listing.json()["items"]] == ["sunrise"]


def test_update_cocktail_replaces_lines_translations_and_tags(
    db_client: TestClient, db: Session, juices: Any
) -> None:
    as_admin(db_client, db)
    make_ingredient(db, "vodka", is_alcoholic=True)
    cocktail_id = call(db_client, "POST", "/cocktails", cocktail_body()).json()["id"]
    tags = call(
        db_client,
        "POST",
        "/tags",
        {"slug": "sweet", "kind": "flavor", "translations": {"en": "Sweet"}},
    )
    assert tags.status_code == 201

    body = cocktail_body(
        "screwdriver",
        translations={"en": {"name": "Screwdriver", "instructions": ["Build."]}},
        ingredients=[
            {"ingredient": "vodka", "amount": 50, "unit": "ml"},
            {"ingredient": "orange-juice", "amount_text": "to top", "unit": "top"},
        ],
        tags=["sweet"],
    )
    response = call(db_client, "PUT", f"/cocktails/{cocktail_id}", body)
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["slug"] == "screwdriver"
    assert set(updated["translations"]) == {"en"}
    assert [line["ingredient"] for line in updated["ingredients"]] == ["vodka", "orange-juice"]
    assert updated["tags"] == ["sweet"]
    assert updated["is_alcoholic"] is True  # триггер БД пересчитал по водке

    forced = call(
        db_client, "PUT", f"/cocktails/{cocktail_id}", body | {"is_alcoholic_override": False}
    )
    assert forced.json()["is_alcoholic"] is False


def test_cocktail_validation(db_client: TestClient, db: Session, juices: Any) -> None:
    as_admin(db_client, db)
    no_english = cocktail_body(translations={"ru": {"name": "Рассвет"}})
    assert call(db_client, "POST", "/cocktails", no_english).status_code == 422
    private_slug = cocktail_body("sunrise--u1")
    assert call(db_client, "POST", "/cocktails", private_slug).status_code == 422
    unknown = cocktail_body(ingredients=[{"ingredient": "nectar"}])
    response = call(db_client, "POST", "/cocktails", unknown)
    assert response.status_code == 422
    assert response.json()["detail"] == {"code": "unknown_ingredient", "values": ["nectar"]}
    bad_image = cocktail_body(image_url="https://evil.example/x.png")
    assert call(db_client, "POST", "/cocktails", bad_image).status_code == 422
    unknown_tag = cocktail_body(tags=["nope"])
    assert (
        call(db_client, "POST", "/cocktails", unknown_tag).json()["detail"]["code"] == "unknown_tag"
    )


def test_slug_must_be_free(db_client: TestClient, db: Session, juices: Any) -> None:
    as_admin(db_client, db)
    assert call(db_client, "POST", "/cocktails", cocktail_body()).status_code == 201
    response = call(db_client, "POST", "/cocktails", cocktail_body())
    assert response.status_code == 409
    assert response.json()["detail"] == "slug_taken"


def test_private_records_are_invisible(
    db_client: TestClient, db: Session, private_catalog: PrivateCatalog
) -> None:
    as_admin(db_client, db)
    cocktails = call(db_client, "GET", "/cocktails").json()["items"]
    assert [c["slug"] for c in cocktails] == [private_catalog.public_cocktail.slug]
    ingredients = call(db_client, "GET", "/ingredients").json()["items"]
    assert private_catalog.private_ingredient.slug not in [i["slug"] for i in ingredients]
    private_id = private_catalog.private_cocktail.id
    assert call(db_client, "GET", f"/cocktails/{private_id}").status_code == 404
    assert call(db_client, "DELETE", f"/cocktails/{private_id}").status_code == 404
    ingredient_id = private_catalog.private_ingredient.id
    assert call(db_client, "GET", f"/ingredients/{ingredient_id}").status_code == 404
    # Приватный ингредиент нельзя взять в публичный рецепт.
    body = cocktail_body(ingredients=[{"ingredient": private_catalog.private_ingredient.slug}])
    assert call(db_client, "POST", "/cocktails", body).status_code == 422


def test_list_search_and_translation_states(
    db_client: TestClient, db: Session, juices: Any
) -> None:
    as_admin(db_client, db)
    call(db_client, "POST", "/cocktails", cocktail_body())
    page = call(db_client, "GET", "/cocktails", params={"q": "світ"}).json()
    assert page["total"] == 1
    assert page["items"][0]["translations"] == {"ru": "reviewed", "uk": "draft", "en": "reviewed"}
    assert call(db_client, "GET", "/cocktails", params={"q": "%"}).json()["total"] == 0


def test_deleted_cocktail_is_not_imported_again(db_client: TestClient, db: Session) -> None:
    as_admin(db_client, db)
    db_client.app.state.import_session = lambda: db  # type: ignore[attr-defined]
    db_client.app.state.import_source = FixtureSource  # type: ignore[attr-defined]
    started = call(db_client, "POST", "/import")
    assert started.status_code == 202
    status = call(db_client, "GET", "/import").json()
    assert status["state"] == "done", status
    mojito = db.scalar(select(Cocktail).where(Cocktail.slug == "mojito"))
    assert mojito is not None

    assert call(db_client, "DELETE", f"/cocktails/{mojito.id}").status_code == 204
    assert db.get(ImportExclusion, mojito.external_id) is not None
    db.expunge_all()
    call(db_client, "POST", "/import")
    status = call(db_client, "GET", "/import").json()
    assert "excluded: cocktail=1" in status["summary"]
    assert db.scalar(select(Cocktail).where(Cocktail.slug == "mojito")) is None


def test_import_runs_once_at_a_time(db_client: TestClient, db: Session) -> None:
    as_admin(db_client, db)
    job = db_client.app.state.import_job  # type: ignore[attr-defined]
    job.state = "running"
    assert call(db_client, "POST", "/import").status_code == 409


def test_failed_import_is_reported(db_client: TestClient, db: Session) -> None:
    as_admin(db_client, db)

    class Broken:
        def drinks(self) -> list[Any]:
            raise RuntimeError("source is down")

    db_client.app.state.import_session = lambda: db  # type: ignore[attr-defined]
    db_client.app.state.import_source = Broken  # type: ignore[attr-defined]
    call(db_client, "POST", "/import")
    status = call(db_client, "GET", "/import").json()
    assert status["state"] == "failed"
    assert "source is down" in status["summary"]


# --- Ингредиенты, категории, теги, замены ---------------------------------------


def test_ingredient_crud(db_client: TestClient, db: Session) -> None:
    as_admin(db_client, db)
    category = call(
        db_client,
        "POST",
        "/categories",
        {"slug": "spirits", "translations": {"en": "Spirits", "ru": "Крепкое"}},
    )
    assert category.status_code == 201
    body = {
        "slug": "aquavit",
        "translations": {
            "en": {"name": "Aquavit"},
            "ru": {"name": "Аквавит", "is_reviewed": False},
        },
        "category": "spirits",
        "is_alcoholic": True,
        "abv": 40,
    }
    created = call(db_client, "POST", "/ingredients", body)
    assert created.status_code == 201, created.text
    ingredient_id = created.json()["id"]
    assert created.json()["category"] == "spirits"
    assert call(db_client, "GET", "/categories").json()[0]["ingredient_count"] == 1

    updated = call(
        db_client,
        "PUT",
        f"/ingredients/{ingredient_id}",
        body | {"is_alcoholic": False, "abv": None},
    )
    assert updated.json()["is_alcoholic"] is False
    bad = body | {"is_alcoholic": False}
    assert call(db_client, "PUT", f"/ingredients/{ingredient_id}", bad).status_code == 422
    unknown = body | {"category": "nope"}
    assert call(db_client, "PUT", f"/ingredients/{ingredient_id}", unknown).status_code == 422

    assert call(db_client, "DELETE", f"/ingredients/{ingredient_id}").status_code == 204
    assert db.get(Ingredient, ingredient_id) is None


def test_ingredient_in_use_is_not_deleted(
    db_client: TestClient, db: Session, private_catalog: PrivateCatalog
) -> None:
    as_admin(db_client, db)
    # Публичный ром есть в чужом приватном рецепте — его удаление сломало бы рецепт.
    ingredient_id = private_catalog.public_ingredient.id
    response = call(db_client, "DELETE", f"/ingredients/{ingredient_id}")
    assert response.status_code == 409
    assert response.json()["detail"] == "ingredient_in_use"


def test_category_and_tag_delete(db_client: TestClient, db: Session, juices: Any) -> None:
    as_admin(db_client, db)
    category_id = call(
        db_client, "POST", "/categories", {"slug": "juices", "translations": {"en": "Juices"}}
    ).json()["id"]
    tag_id = call(
        db_client,
        "POST",
        "/tags",
        {"slug": "fresh", "kind": "style", "translations": {"en": "Fresh"}},
    ).json()["id"]
    renamed = call(
        db_client,
        "PUT",
        f"/tags/{tag_id}",
        {"slug": "fresh", "kind": "style", "translations": {"en": "Fresh!", "uk": "Свіже"}},
    )
    assert renamed.json()["translations"] == {"en": "Fresh!", "uk": "Свіже"}
    call(db_client, "POST", "/cocktails", cocktail_body(tags=["fresh"]))
    assert call(db_client, "GET", "/tags").json()[0]["cocktail_count"] == 1
    assert call(db_client, "DELETE", f"/tags/{tag_id}").status_code == 204
    assert call(db_client, "DELETE", f"/categories/{category_id}").status_code == 204
    assert call(db_client, "DELETE", f"/categories/{category_id}").status_code == 404


def test_substitutions(db_client: TestClient, db: Session, juices: Any) -> None:
    as_admin(db_client, db)
    saved = call(
        db_client,
        "PUT",
        "/substitutions/grenadine/orange-juice",
        {"notes": {"en": "Less sweet", "ru": ""}},
    )
    assert saved.status_code == 200
    assert saved.json()["notes"] == {"en": "Less sweet"}
    listed = call(db_client, "GET", "/substitutions", params={"ingredient": "grenadine"}).json()
    assert [s["substitute"] for s in listed] == ["orange-juice"]
    assert db.scalar(select(Substitution)) is not None
    same = call(db_client, "PUT", "/substitutions/grenadine/grenadine", {})
    assert same.status_code == 409
    assert call(db_client, "PUT", "/substitutions/grenadine/nope", {}).status_code == 422
    assert call(db_client, "DELETE", "/substitutions/grenadine/orange-juice").status_code == 204
    assert call(db_client, "DELETE", "/substitutions/grenadine/orange-juice").status_code == 404


def test_translation_queue(db_client: TestClient, db: Session, juices: Any) -> None:
    as_admin(db_client, db)
    call(db_client, "POST", "/cocktails", cocktail_body())
    make_cocktail(db, "plain", list(juices))
    queue = call(db_client, "GET", "/translations", params={"locale": "uk"}).json()
    states = {item["slug"]: item["state"] for item in queue["items"]}
    assert states == {"plain": "missing", "sunrise": "draft"}
    drafts = call(db_client, "GET", "/translations", params={"locale": "uk", "state": "draft"})
    assert [item["slug"] for item in drafts.json()["items"]] == ["sunrise"]
    ingredients = call(
        db_client, "GET", "/translations", params={"entity": "ingredient", "locale": "ru"}
    )
    assert ingredients.json()["total"] == 2


# --- Фото -------------------------------------------------------------------


def test_upload_and_serve_image(db_client: TestClient, db: Session, tmp_path: Path) -> None:
    as_admin(db_client, db)
    db_client.app.state.settings = db_client.app.state.settings.model_copy(  # type: ignore[attr-defined]
        update={"media_dir": tmp_path}
    )
    response = call(db_client, "POST", "/uploads", content=PNG)
    assert response.status_code == 201
    url = response.json()["url"]
    assert url.startswith("/media/") and url.endswith(".png")
    served = db_client.get(url)
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/png"
    assert served.headers["x-content-type-options"] == "nosniff"
    assert served.content == PNG
    assert db_client.get("/media/" + "0" * 32 + ".png").status_code == 404
    assert db_client.get("/media/..%2F.env").status_code in (404, 422)


def test_upload_rejects_non_images(db_client: TestClient, db: Session, tmp_path: Path) -> None:
    as_admin(db_client, db)
    db_client.app.state.settings = db_client.app.state.settings.model_copy(  # type: ignore[attr-defined]
        update={"media_dir": tmp_path}
    )
    for data in (b"", b"<svg onload=alert(1)>", b"<html><script>"):
        response = call(db_client, "POST", "/uploads", content=data)
        assert response.status_code == 422
        assert response.json()["detail"] == "unsupported_image"
    assert list(tmp_path.iterdir()) == []


def test_upload_size_limit(db_client: TestClient, db: Session) -> None:
    as_admin(db_client, db)
    response = call(db_client, "POST", "/uploads", content=PNG + b"\x00" * (5 * 1024 * 1024))
    assert response.status_code == 413
    # Остальной API по-прежнему принимает только маленькие тела.
    big = {"slugs": ["a" * 100] * 200}
    assert db_client.post(API + "/match", json=big).status_code == 413


# --- Пользователи -------------------------------------------------------------


def test_users_and_roles(db_client: TestClient, db: Session) -> None:
    admin = as_admin(db_client, db)
    other = make_verified(db, "user@example.com")
    users = call(db_client, "GET", "/users", params={"q": "user@"}).json()
    assert [u["email"] for u in users["items"]] == ["user@example.com"]

    promoted = call(db_client, "PUT", f"/users/{other.id}/role", {"role": "admin"})
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "admin"
    own = call(db_client, "PUT", f"/users/{admin.id}/role", {"role": "user"})
    assert own.status_code == 409
    assert own.json()["detail"] == "own_role"
    assert call(db_client, "PUT", "/users/999999/role", {"role": "user"}).status_code == 404
    assert call(db_client, "PUT", f"/users/{other.id}/role", {"role": "root"}).status_code == 422
