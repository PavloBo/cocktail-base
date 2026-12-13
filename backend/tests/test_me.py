"""Профиль, смена пароля, 18+, удаление аккаунта, перенос гостевого бара (этап 7)."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import AuthSession, Ingredient, OAuthAccount, User, UserBarItem
from tests.conftest import PrivateCatalog
from tests.factories import make_ingredient
from tests.test_auth import API, PASSWORD, csrf, login, make_verified, post


def signed_in(client: TestClient, db: Session, email: str = "anna@example.com") -> User:
    user = make_verified(db, email)
    assert login(client, email).status_code == 200
    # Как фронтенд: ответы со своими записями — только для того, кем клиент себя считает.
    client.headers["X-Viewer"] = str(user.id)
    return user


def test_me_requires_login(db_client: TestClient) -> None:
    assert db_client.get(API + "/me").status_code == 401
    assert db_client.get(API + "/me/bar").status_code == 401
    assert post(db_client, "/me/age-confirmation").status_code == 401


def test_update_profile(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    response = db_client.patch(
        API + "/me",
        json={"display_name": "  Анна ", "locale": "uk", "theme": "dark", "units": "oz"},
        headers=csrf(db_client),
    )
    me = response.json()
    assert (me["display_name"], me["locale"], me["theme"], me["units"]) == (
        "Анна",
        "uk",
        "dark",
        "oz",
    )
    # Не переданные поля не меняются; null у имени — убрать имя.
    me = db_client.patch(API + "/me", json={"display_name": None}, headers=csrf(db_client)).json()
    assert me["display_name"] is None and me["theme"] == "dark"
    for bad in ({"theme": "neon"}, {"role": "admin"}, {"email": "x@example.com"}):
        assert db_client.patch(API + "/me", json=bad, headers=csrf(db_client)).status_code == 422


def test_change_password_signs_out_other_devices(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    other = TestClient(db_client.app)
    login(other)
    wrong = post(db_client, "/me/password", {"current_password": "nope", "new_password": "x" * 9})
    assert wrong.json() == {"detail": "wrong_password"}
    ok = post(
        db_client, "/me/password", {"current_password": PASSWORD, "new_password": "new password"}
    )
    assert ok.status_code == 200
    assert db_client.get(API + "/me").status_code == 200
    assert other.get(API + "/me").status_code == 401
    assert len(db.scalars(select(AuthSession)).all()) == 1


def test_google_only_user_sets_password(db_client: TestClient, db: Session) -> None:
    user = signed_in(db_client, db)
    user.password_hash = None
    db.flush()
    response = post(db_client, "/me/password", {"new_password": "first password"})
    assert response.json()["has_password"] is True


def test_first_password_needs_fresh_sign_in(db_client: TestClient, db: Session) -> None:
    user = signed_in(db_client, db)
    user.password_hash = None
    session = db.scalar(select(AuthSession))
    session.created_at = datetime.now(UTC) - timedelta(hours=1)
    db.flush()
    response = post(db_client, "/me/password", {"new_password": "first password"})
    assert response.status_code == 403
    assert response.json() == {"detail": "reauth_required"}
    db.refresh(user)
    assert user.password_hash is None


def test_age_confirmation(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    assert db_client.get(API + "/me").json()["age_confirmed"] is False
    assert post(db_client, "/me/age-confirmation").json()["age_confirmed"] is True


def test_delete_account_removes_personal_data(db_client: TestClient, db: Session) -> None:
    user = signed_in(db_client, db)
    lime = make_ingredient(db, "lime")
    db.add(UserBarItem(user_id=user.id, ingredient_id=lime.id))
    db.add(OAuthAccount(user_id=user.id, provider="google", provider_user_id="g-1"))
    db.flush()
    for bad in ({}, {"email": "anna@example.com"}):
        response = db_client.request("DELETE", API + "/me", json=bad, headers=csrf(db_client))
        assert response.status_code == 400
    wrong = db_client.request(
        "DELETE", API + "/me", json={"password": "nope"}, headers=csrf(db_client)
    )
    assert wrong.status_code == 400
    response = db_client.request(
        "DELETE", API + "/me", json={"password": PASSWORD}, headers=csrf(db_client)
    )
    assert response.status_code == 204
    db.expire_all()
    assert db.get(User, user.id) is None
    assert db.scalar(select(UserBarItem)) is None
    assert db.scalar(select(AuthSession)) is None
    assert db.scalar(select(OAuthAccount)) is None
    assert db.get(Ingredient, lime.id) is not None  # общий каталог не трогаем
    assert db_client.get(API + "/me").status_code == 401


def test_delete_google_only_account_by_email(db_client: TestClient, db: Session) -> None:
    user = signed_in(db_client, db)
    user.password_hash = None
    db.flush()
    bad = db_client.request(
        "DELETE", API + "/me", json={"email": "other@example.com"}, headers=csrf(db_client)
    )
    assert bad.status_code == 400
    ok = db_client.request(
        "DELETE", API + "/me", json={"email": "Anna@example.com"}, headers=csrf(db_client)
    )
    assert ok.status_code == 204


def test_delete_google_only_account_needs_fresh_sign_in(db_client: TestClient, db: Session) -> None:
    # Email виден в профиле: с давней сессией его одного мало.
    user = signed_in(db_client, db)
    user.password_hash = None
    db.scalar(select(AuthSession)).created_at = datetime.now(UTC) - timedelta(hours=1)
    db.flush()
    response = db_client.request(
        "DELETE", API + "/me", json={"email": "anna@example.com"}, headers=csrf(db_client)
    )
    assert response.status_code == 403
    assert response.json() == {"detail": "reauth_required"}
    assert db.get(User, user.id) is not None


def test_merge_guest_bar(
    db_client: TestClient, db: Session, private_catalog: PrivateCatalog
) -> None:
    user = signed_in(db_client, db)
    lime, mint = make_ingredient(db, "lime"), make_ingredient(db, "mint")
    db.add(UserBarItem(user_id=user.id, ingredient_id=mint.id))
    db.flush()
    body = {"ingredients": ["lime", "mint", "lime", "no-such-thing", "secret-syrup--mine"]}
    merged = post(db_client, "/me/bar/merge", body).json()["ingredients"]
    # Дубли и неизвестные отброшены; чужой приватный ингредиент не виден.
    assert sorted(merged) == ["lime", "mint"]
    assert db_client.get(API + "/me/bar").json()["ingredients"] == merged
    assert lime.id in {i.ingredient_id for i in db.scalars(select(UserBarItem))}


def test_unknown_slugs_do_not_take_bar_room(db_client: TestClient, db: Session) -> None:
    signed_in(db_client, db)
    for n in range(99):
        make_ingredient(db, f"have-{n}")
    make_ingredient(db, "wanted")
    post(db_client, "/me/bar/merge", {"ingredients": [f"have-{n}" for n in range(99)]})
    # Одно место: несуществующий slug впереди не должен его занять.
    merged = post(db_client, "/me/bar/merge", {"ingredients": ["ghost", "wanted"]}).json()
    assert len(merged["ingredients"]) == 100 and "wanted" in merged["ingredients"]


def test_merge_bar_respects_limit_and_owner(
    db_client: TestClient, db: Session, private_catalog: PrivateCatalog
) -> None:
    signed_in(db_client, db, "owner2@example.com")
    for n in range(105):
        make_ingredient(db, f"item-{n}")
    first = post(db_client, "/me/bar/merge", {"ingredients": [f"item-{n}" for n in range(100)]})
    assert len(first.json()["ingredients"]) == 100
    more = post(db_client, "/me/bar/merge", {"ingredients": ["item-100", "item-101"]})
    assert len(more.json()["ingredients"]) == 100
    too_many = post(db_client, "/me/bar/merge", {"ingredients": [f"i{n}" for n in range(101)]})
    assert too_many.status_code == 422


def test_owner_can_merge_own_private_ingredient(
    db_client: TestClient, db: Session, private_catalog: PrivateCatalog
) -> None:
    owner = private_catalog.owner
    owner.password_hash = hash_password(PASSWORD)
    owner.email_verified_at = datetime.now(UTC)
    db.flush()
    login(db_client, owner.email)
    merged = post(db_client, "/me/bar/merge", {"ingredients": ["secret-syrup--mine"]}).json()
    assert merged == {"ingredients": ["secret-syrup--mine"]}
