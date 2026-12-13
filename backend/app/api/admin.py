"""Админка (SPEC §2, §6): все эндпоинты — только для роли admin.

Гостю — 401, вошедшему без роли — 403 (`require_admin`). Правится только
публичный контент; приватные рецепты пользователей сюда не попадают.
"""

from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.exc import IntegrityError

from app.api.deps import AdminUser, DbSession, Locale
from app.importers.cocktaildb.__main__ import DEFAULT_CACHE
from app.importers.cocktaildb.source import CocktailDBClient
from app.schemas.admin import (
    AdminCategoryIn,
    AdminCategoryOut,
    AdminCocktailIn,
    AdminCocktailOut,
    AdminIngredientIn,
    AdminIngredientOut,
    AdminPage,
    AdminSubstitutionIn,
    AdminSubstitutionOut,
    AdminTagIn,
    AdminTagOut,
    AdminUserOut,
    AdminUserPage,
    ImportStatus,
    PublicSlug,
    RoleIn,
    TranslationQueue,
    UploadOut,
)
from app.services import admin
from app.services.admin_jobs import BadImage, ImportRunning, import_locked, save_image
from app.services.catalog import NotFound
from app.services.recipes import UnknownReference

router = APIRouter(prefix="/admin", tags=["admin"])

RecordId = Annotated[int, Path(ge=1, le=2**31 - 1)]
SlugPath = Annotated[str, Path(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=100)]
SearchText = Annotated[str | None, Query(max_length=100)]
PageNumber = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def _no_import(request: Request, db: DbSession, _: AdminUser) -> None:
    """Пока идёт импорт, контент не правится: импорт записывает всё одной транзакцией
    в конце и затёр бы правки (или упал бы на них целиком)."""
    if request.app.state.import_job.running or import_locked(db):
        raise HTTPException(status_code=409, detail="import_running")


# Изменения контента (коктейли, ингредиенты, категории, теги, замены).
ContentWrite = Depends(_no_import)


def _integrity_code(exc: IntegrityError) -> str:
    """Код по имени нарушенного ограничения: slug занят — или прочий конфликт
    (запись изменили или удалили параллельно)."""
    constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None) or ""
    return (
        "slug_taken"
        if constraint.startswith("uq_") and constraint.endswith("_slug")
        else "conflict"
    )


@contextmanager
def _errors(db: DbSession) -> Iterator[None]:
    try:
        yield
        db.flush()
    except NotFound:
        raise HTTPException(status_code=404, detail="not_found") from None
    except admin.Conflict as exc:
        raise HTTPException(status_code=409, detail=exc.code) from None
    except UnknownReference as exc:
        raise HTTPException(
            status_code=422, detail={"code": exc.code, "values": exc.values}
        ) from None
    except IntegrityError as exc:
        # Гонка двух сохранений: проверка в коде прошла у обоих, ограничение БД — нет.
        db.rollback()
        raise HTTPException(status_code=409, detail=_integrity_code(exc)) from None


# --- Коктейли ---------------------------------------------------------------


@router.get("/cocktails", response_model=AdminPage, summary="Публичные коктейли")
def list_cocktails(
    _: AdminUser,
    db: DbSession,
    locale: Locale,
    q: SearchText = None,
    page: PageNumber = 1,
    page_size: PageSize = 50,
) -> AdminPage:
    return admin.list_cocktails(db, query=q, locale=locale, page=page, page_size=page_size)


@router.post(
    "/cocktails", status_code=201, response_model=AdminCocktailOut, dependencies=[ContentWrite]
)
def create_cocktail(body: AdminCocktailIn, _: AdminUser, db: DbSession) -> AdminCocktailOut:
    with _errors(db):
        cocktail = admin.create_cocktail(db, body)
    db.commit()
    return cocktail


@router.get("/cocktails/{cocktail_id}", response_model=AdminCocktailOut)
def get_cocktail(cocktail_id: RecordId, _: AdminUser, db: DbSession) -> AdminCocktailOut:
    with _errors(db):
        return admin.get_cocktail(db, cocktail_id)


@router.put(
    "/cocktails/{cocktail_id}", response_model=AdminCocktailOut, dependencies=[ContentWrite]
)
def update_cocktail(
    cocktail_id: RecordId, body: AdminCocktailIn, _: AdminUser, db: DbSession
) -> AdminCocktailOut:
    with _errors(db):
        cocktail = admin.update_cocktail(db, cocktail_id, body)
    db.commit()
    return cocktail


@router.delete(
    "/cocktails/{cocktail_id}",
    status_code=204,
    summary="Удалить коктейль (импорт его больше не вернёт)",
    dependencies=[ContentWrite],
)
def delete_cocktail(cocktail_id: RecordId, _: AdminUser, db: DbSession) -> Response:
    with _errors(db):
        admin.delete_cocktail(db, cocktail_id)
    db.commit()
    return Response(status_code=204)


# --- Ингредиенты --------------------------------------------------------------


@router.get("/ingredients", response_model=AdminPage, summary="Публичные ингредиенты")
def list_ingredients(
    _: AdminUser,
    db: DbSession,
    locale: Locale,
    q: SearchText = None,
    page: PageNumber = 1,
    page_size: PageSize = 50,
) -> AdminPage:
    return admin.list_ingredients(db, query=q, locale=locale, page=page, page_size=page_size)


@router.post(
    "/ingredients", status_code=201, response_model=AdminIngredientOut, dependencies=[ContentWrite]
)
def create_ingredient(body: AdminIngredientIn, _: AdminUser, db: DbSession) -> AdminIngredientOut:
    with _errors(db):
        ingredient = admin.create_ingredient(db, body)
    db.commit()
    return ingredient


@router.get("/ingredients/{ingredient_id}", response_model=AdminIngredientOut)
def get_ingredient(ingredient_id: RecordId, _: AdminUser, db: DbSession) -> AdminIngredientOut:
    with _errors(db):
        return admin.get_ingredient(db, ingredient_id)


@router.put(
    "/ingredients/{ingredient_id}", response_model=AdminIngredientOut, dependencies=[ContentWrite]
)
def update_ingredient(
    ingredient_id: RecordId, body: AdminIngredientIn, _: AdminUser, db: DbSession
) -> AdminIngredientOut:
    with _errors(db):
        ingredient = admin.update_ingredient(db, ingredient_id, body)
    db.commit()
    return ingredient


@router.delete(
    "/ingredients/{ingredient_id}",
    status_code=204,
    responses={409: {"description": "Есть в рецептах (`ingredient_in_use`)"}},
    dependencies=[ContentWrite],
)
def delete_ingredient(ingredient_id: RecordId, _: AdminUser, db: DbSession) -> Response:
    with _errors(db):
        admin.delete_ingredient(db, ingredient_id)
    db.commit()
    return Response(status_code=204)


# --- Категории и теги ---------------------------------------------------------


@router.get("/categories", response_model=list[AdminCategoryOut])
def list_categories(_: AdminUser, db: DbSession) -> list[AdminCategoryOut]:
    return admin.list_categories(db)


@router.post(
    "/categories", status_code=201, response_model=AdminCategoryOut, dependencies=[ContentWrite]
)
def create_category(body: AdminCategoryIn, _: AdminUser, db: DbSession) -> AdminCategoryOut:
    with _errors(db):
        category = admin.save_category(db, body)
    db.commit()
    return category


@router.put(
    "/categories/{category_id}", response_model=AdminCategoryOut, dependencies=[ContentWrite]
)
def update_category(
    category_id: RecordId, body: AdminCategoryIn, _: AdminUser, db: DbSession
) -> AdminCategoryOut:
    with _errors(db):
        category = admin.save_category(db, body, category_id)
    db.commit()
    return category


@router.delete(
    "/categories/{category_id}",
    status_code=204,
    summary="Удалить категорию (ингредиенты останутся без категории)",
    dependencies=[ContentWrite],
)
def delete_category(category_id: RecordId, _: AdminUser, db: DbSession) -> Response:
    with _errors(db):
        admin.delete_category(db, category_id)
    db.commit()
    return Response(status_code=204)


@router.get("/tags", response_model=list[AdminTagOut])
def list_tags(_: AdminUser, db: DbSession) -> list[AdminTagOut]:
    return admin.list_tags(db)


@router.post("/tags", status_code=201, response_model=AdminTagOut, dependencies=[ContentWrite])
def create_tag(body: AdminTagIn, _: AdminUser, db: DbSession) -> AdminTagOut:
    with _errors(db):
        tag = admin.save_tag(db, body)
    db.commit()
    return tag


@router.put("/tags/{tag_id}", response_model=AdminTagOut, dependencies=[ContentWrite])
def update_tag(tag_id: RecordId, body: AdminTagIn, _: AdminUser, db: DbSession) -> AdminTagOut:
    with _errors(db):
        tag = admin.save_tag(db, body, tag_id)
    db.commit()
    return tag


@router.delete(
    "/tags/{tag_id}",
    status_code=204,
    summary="Удалить тег (и его связи)",
    dependencies=[ContentWrite],
)
def delete_tag(tag_id: RecordId, _: AdminUser, db: DbSession) -> Response:
    with _errors(db):
        admin.delete_tag(db, tag_id)
    db.commit()
    return Response(status_code=204)


# --- Замены -----------------------------------------------------------------


@router.get("/substitutions", response_model=list[AdminSubstitutionOut])
def list_substitutions(
    _: AdminUser,
    db: DbSession,
    ingredient: Annotated[PublicSlug | None, Query(description="Чем заменить его")] = None,
) -> list[AdminSubstitutionOut]:
    with _errors(db):
        return admin.list_substitutions(db, ingredient=ingredient)


@router.put(
    "/substitutions/{ingredient}/{substitute}",
    response_model=AdminSubstitutionOut,
    summary="Добавить или изменить замену",
    dependencies=[ContentWrite],
)
def save_substitution(
    ingredient: SlugPath,
    substitute: SlugPath,
    body: AdminSubstitutionIn,
    _: AdminUser,
    db: DbSession,
) -> AdminSubstitutionOut:
    with _errors(db):
        substitution = admin.save_substitution(db, ingredient, substitute, body)
    db.commit()
    return substitution


@router.delete(
    "/substitutions/{ingredient}/{substitute}", status_code=204, dependencies=[ContentWrite]
)
def delete_substitution(
    ingredient: SlugPath, substitute: SlugPath, _: AdminUser, db: DbSession
) -> Response:
    with _errors(db):
        admin.delete_substitution(db, ingredient, substitute)
    db.commit()
    return Response(status_code=204)


# --- Переводы ---------------------------------------------------------------


@router.get(
    "/translations",
    response_model=TranslationQueue,
    summary="Что перевести или проверить: перевода нет или он не проверен",
)
def translation_queue(
    _: AdminUser,
    db: DbSession,
    entity: Literal["cocktail", "ingredient"] = "cocktail",
    locale: Literal["ru", "uk", "en"] = "ru",
    state: Literal["missing", "draft"] | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 50,
) -> TranslationQueue:
    return admin.translation_queue(
        db, entity=entity, locale=locale, state=state, page=page, page_size=page_size
    )


# --- Фото и импорт ------------------------------------------------------------


@router.post(
    "/uploads",
    status_code=201,
    response_model=UploadOut,
    summary="Загрузить фото: тело — сам файл JPEG, PNG или WebP, до 5 МБ",
)
async def upload_image(request: Request, _: AdminUser) -> UploadOut:
    data = await request.body()
    try:
        # Запись файла до 5 МБ — в пуле потоков, а не в цикле событий.
        url = await run_in_threadpool(save_image, request.app.state.settings.media_dir, data)
    except BadImage:
        raise HTTPException(status_code=422, detail="unsupported_image") from None
    return UploadOut(url=url)


def _open_session(request: Request):  # type: ignore[no-untyped-def]
    override = getattr(request.app.state, "import_session", None)
    if override is not None:
        return lambda: nullcontext(override())
    return request.app.state.session_factory


@router.get("/import", response_model=ImportStatus, summary="Состояние импорта")
def import_status(request: Request, _: AdminUser, db: DbSession) -> ImportStatus:
    return request.app.state.import_job.status(db)


@router.post(
    "/import",
    status_code=202,
    response_model=ImportStatus,
    summary="Запустить импорт TheCocktailDB в фоне",
    responses={409: {"description": "Импорт уже идёт (`import_running`)"}},
)
def start_import(request: Request, _: AdminUser, db: DbSession) -> ImportStatus:
    make_source = getattr(request.app.state, "import_source", None) or (
        lambda: CocktailDBClient(DEFAULT_CACHE)
    )
    try:
        return request.app.state.import_job.start(_open_session(request), make_source, db)
    except ImportRunning:
        raise HTTPException(status_code=409, detail="import_running") from None


# --- Пользователи -------------------------------------------------------------


@router.get("/users", response_model=AdminUserPage)
def list_users(
    _: AdminUser,
    db: DbSession,
    q: SearchText = None,
    page: PageNumber = 1,
    page_size: PageSize = 50,
) -> AdminUserPage:
    return admin.list_users(db, query=q, page=page, page_size=page_size)


@router.put(
    "/users/{user_id}/role",
    response_model=AdminUserOut,
    summary="Сменить роль",
    responses={409: {"description": "Свою роль сменить нельзя (`own_role`)"}},
)
def set_role(user_id: RecordId, body: RoleIn, user: AdminUser, db: DbSession) -> AdminUserOut:
    with _errors(db):
        result = admin.set_role(db, user, user_id, body.role)
    db.commit()
    return result
