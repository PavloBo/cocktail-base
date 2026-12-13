"""Админка: публичный контент целиком, на всех языках (SPEC §2, §6).

Приватные записи пользователей (этап 9) админке не видны и не правятся: все
выборки — `owner_id IS NULL`.
"""

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.constants import DEFAULT_LOCALE, LOCALES
from app.models import (
    Cocktail,
    CocktailIngredient,
    CocktailTranslation,
    Favorite,
    ImportExclusion,
    Ingredient,
    IngredientCategory,
    IngredientCategoryTranslation,
    IngredientTranslation,
    RatingNote,
    Substitution,
    Tag,
    TagTranslation,
    User,
    cocktail_tags,
)
from app.models.visibility import is_public
from app.schemas.admin import (
    AdminCategoryIn,
    AdminCategoryOut,
    AdminCocktailIn,
    AdminCocktailOut,
    AdminIngredientIn,
    AdminIngredientOut,
    AdminLineOut,
    AdminListItem,
    AdminPage,
    AdminSubstitutionIn,
    AdminSubstitutionOut,
    AdminTagIn,
    AdminTagOut,
    AdminUserOut,
    AdminUserPage,
    CocktailTranslationOut,
    IngredientTranslationOut,
    TranslationQueue,
    TranslationQueueItem,
    TranslationState,
)
from app.services.catalog import NotFound, to_float
from app.services.recipes import UnknownReference


class Conflict(Exception):
    """409 с кодом: slug занят, запись используется, нельзя сменить свою роль."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _like(query: str) -> str:
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _page_of[T](
    db: Session, stmt: Select[tuple[T]], page: int, page_size: int
) -> tuple[list[T], int]:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    items = list(db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)))
    return items, total


def translation_states(translations: dict) -> dict[str, TranslationState]:
    states: dict[str, TranslationState] = {}
    for locale in LOCALES:
        translation = translations.get(locale)
        if translation is None:
            states[locale] = "missing"
        else:
            states[locale] = "reviewed" if translation.is_reviewed else "draft"
    return states


def _display_name(translations: dict, locale: str, fallback: str) -> str:
    translation = translations.get(locale) or translations.get(DEFAULT_LOCALE)
    return translation.name if translation else fallback


def _sync_names(target: dict, names: dict[str, str], make: type) -> None:
    """Названия как в запросе: лишние языки — прочь, остальные правятся на месте
    (новая строка с тем же ключом столкнулась бы со старой при flush)."""
    for locale in list(target):
        if locale not in names:
            del target[locale]
    for locale, name in names.items():
        translation = target.get(locale)
        if translation is None:
            translation = make(locale=locale)
            target[locale] = translation
        translation.name = name


def _check_slug(db: Session, model: type, slug: str, own_id: int | None) -> None:
    taken = db.scalar(select(model.id).where(model.slug == slug))
    if taken is not None and taken != own_id:
        raise Conflict("slug_taken")


# --- Коктейли ---------------------------------------------------------------


def _cocktail_options() -> tuple:
    return (
        selectinload(Cocktail.translations),
        selectinload(Cocktail.tags),
        selectinload(Cocktail.ingredients)
        .selectinload(CocktailIngredient.ingredient)
        .selectinload(Ingredient.translations),
    )


def list_cocktails(
    db: Session, *, query: str | None, locale: str, page: int, page_size: int
) -> AdminPage:
    stmt = select(Cocktail).where(is_public(Cocktail)).options(selectinload(Cocktail.translations))
    if query:
        names = select(CocktailTranslation.cocktail_id).where(
            CocktailTranslation.name.ilike(_like(query))
        )
        stmt = stmt.where(or_(Cocktail.slug.ilike(_like(query)), Cocktail.id.in_(names)))
    cocktails, total = _page_of(db, stmt.order_by(Cocktail.slug), page, page_size)
    items = [
        AdminListItem(
            id=c.id,
            slug=c.slug,
            name=_display_name(c.translations, locale, c.slug),
            external_id=c.external_id,
            is_alcoholic=c.is_alcoholic,
            translations=translation_states(c.translations),
        )
        for c in cocktails
    ]
    return AdminPage(items=items, total=total, page=page, page_size=page_size)


def _public_cocktail(db: Session, cocktail_id: int) -> Cocktail:
    cocktail = db.scalar(
        select(Cocktail)
        .where(Cocktail.id == cocktail_id, is_public(Cocktail))
        .options(*_cocktail_options())
    )
    if cocktail is None:
        raise NotFound
    return cocktail


def cocktail_out(cocktail: Cocktail) -> AdminCocktailOut:
    return AdminCocktailOut(
        id=cocktail.id,
        slug=cocktail.slug,
        external_id=cocktail.external_id,
        is_alcoholic=cocktail.is_alcoholic,
        translations={
            locale: CocktailTranslationOut(
                name=t.name,
                description=t.description,
                instructions=list(t.instructions),
                is_reviewed=t.is_reviewed,
            )
            for locale, t in sorted(cocktail.translations.items())
        },
        glass=cocktail.glass,
        method=cocktail.method,
        difficulty=cocktail.difficulty,
        abv_estimate=to_float(cocktail.abv_estimate),
        popularity=cocktail.popularity,
        image_url=cocktail.image_url,
        is_alcoholic_override=cocktail.is_alcoholic_override,
        tags=sorted(tag.slug for tag in cocktail.tags),
        ingredients=[
            AdminLineOut(
                ingredient=line.ingredient.slug,
                ingredient_name=_display_name(
                    line.ingredient.translations, DEFAULT_LOCALE, line.ingredient.slug
                ),
                amount=to_float(line.amount),
                unit=line.unit,
                amount_text=line.amount_text,
                is_optional=line.is_optional,
            )
            for line in sorted(cocktail.ingredients, key=lambda line: line.sort_order)
        ],
        updated_at=cocktail.updated_at,
    )


def get_cocktail(db: Session, cocktail_id: int) -> AdminCocktailOut:
    cocktail = cocktail_out(_public_cocktail(db, cocktail_id))
    # Что потеряют пользователи при удалении (каскад в БД): админ видит это заранее.
    cocktail.favorite_count = (
        db.scalar(select(func.count()).where(Favorite.cocktail_id == cocktail_id)) or 0
    )
    cocktail.rating_count = (
        db.scalar(select(func.count()).where(RatingNote.cocktail_id == cocktail_id)) or 0
    )
    return cocktail


def _apply_cocktail(db: Session, cocktail: Cocktail, body: AdminCocktailIn) -> None:
    _check_slug(db, Cocktail, body.slug, cocktail.id)
    slugs = [line.ingredient for line in body.ingredients]
    ingredients = {
        i.slug: i
        for i in db.scalars(
            select(Ingredient).where(Ingredient.slug.in_(slugs), is_public(Ingredient))
        )
    }
    unknown = [slug for slug in slugs if slug not in ingredients]
    if unknown:
        raise UnknownReference("unknown_ingredient", unknown)
    tags = {t.slug: t for t in db.scalars(select(Tag).where(Tag.slug.in_(body.tags)))}
    unknown_tags = [slug for slug in body.tags if slug not in tags]
    if unknown_tags:
        raise UnknownReference("unknown_tag", unknown_tags)

    cocktail.slug = body.slug
    cocktail.glass = body.glass
    cocktail.method = body.method
    cocktail.difficulty = body.difficulty
    cocktail.abv_estimate = body.abv_estimate
    cocktail.popularity = body.popularity
    cocktail.image_url = body.image_url
    cocktail.is_alcoholic_override = body.is_alcoholic_override
    cocktail.tags = [tags[slug] for slug in body.tags]
    for locale in list(cocktail.translations):
        if locale not in body.translations:
            del cocktail.translations[locale]
    for locale, value in body.translations.items():
        translation = cocktail.translations.get(locale)
        if translation is None:
            translation = CocktailTranslation(locale=locale)
            cocktail.translations[locale] = translation
        translation.name = value.name
        translation.description = value.description or None
        translation.instructions = list(value.instructions)
        translation.is_reviewed = value.is_reviewed

    # Строки — на месте: замена строки с тем же ключом столкнулась бы при flush.
    existing = {link.ingredient_id: link for link in cocktail.ingredients}
    lines = []
    for order, line in enumerate(body.ingredients):
        ingredient = ingredients[line.ingredient]
        link = existing.get(ingredient.id) or CocktailIngredient(ingredient=ingredient)
        link.amount = line.amount
        link.unit = line.unit
        link.amount_text = line.amount_text
        link.is_optional = line.is_optional
        link.sort_order = order
        lines.append(link)
    cocktail.ingredients = lines


def create_cocktail(db: Session, body: AdminCocktailIn) -> AdminCocktailOut:
    cocktail = Cocktail(slug=body.slug)
    _apply_cocktail(db, cocktail, body)  # в сессию — после проверки slug (autoflush)
    db.add(cocktail)
    db.flush()
    return get_cocktail(db, cocktail.id)


def update_cocktail(db: Session, cocktail_id: int, body: AdminCocktailIn) -> AdminCocktailOut:
    cocktail = _public_cocktail(db, cocktail_id)
    _apply_cocktail(db, cocktail, body)
    db.flush()
    db.expire_all()
    return get_cocktail(db, cocktail_id)


def delete_cocktail(db: Session, cocktail_id: int) -> None:
    cocktail = _public_cocktail(db, cocktail_id)
    if cocktail.external_id:
        # Иначе следующий импорт вернул бы удалённый коктейль.
        db.merge(ImportExclusion(external_id=cocktail.external_id))
    db.delete(cocktail)  # избранное, оценки, строки и теги — каскадом в БД


# --- Ингредиенты --------------------------------------------------------------


def list_ingredients(
    db: Session, *, query: str | None, locale: str, page: int, page_size: int
) -> AdminPage:
    stmt = (
        select(Ingredient)
        .where(is_public(Ingredient))
        .options(selectinload(Ingredient.translations))
    )
    if query:
        names = select(IngredientTranslation.ingredient_id).where(
            IngredientTranslation.name.ilike(_like(query))
        )
        stmt = stmt.where(or_(Ingredient.slug.ilike(_like(query)), Ingredient.id.in_(names)))
    ingredients, total = _page_of(db, stmt.order_by(Ingredient.slug), page, page_size)
    items = [
        AdminListItem(
            id=i.id,
            slug=i.slug,
            name=_display_name(i.translations, locale, i.slug),
            external_id=i.external_id,
            is_alcoholic=i.is_alcoholic,
            translations=translation_states(i.translations),
        )
        for i in ingredients
    ]
    return AdminPage(items=items, total=total, page=page, page_size=page_size)


def _public_ingredient(db: Session, ingredient_id: int) -> Ingredient:
    ingredient = db.scalar(
        select(Ingredient)
        .where(Ingredient.id == ingredient_id, is_public(Ingredient))
        .options(selectinload(Ingredient.translations), selectinload(Ingredient.category))
    )
    if ingredient is None:
        raise NotFound
    return ingredient


def get_ingredient(db: Session, ingredient_id: int) -> AdminIngredientOut:
    ingredient = _public_ingredient(db, ingredient_id)
    rows = db.execute(
        select(Cocktail.owner_id.is_(None), func.count())
        .join(CocktailIngredient, CocktailIngredient.cocktail_id == Cocktail.id)
        .where(CocktailIngredient.ingredient_id == ingredient.id)
        .group_by(Cocktail.owner_id.is_(None))
    ).all()
    counts = {public: n for public, n in rows}
    return AdminIngredientOut(
        id=ingredient.id,
        slug=ingredient.slug,
        external_id=ingredient.external_id,
        translations={
            locale: IngredientTranslationOut(
                name=t.name, description=t.description, is_reviewed=t.is_reviewed
            )
            for locale, t in sorted(ingredient.translations.items())
        },
        category=ingredient.category.slug if ingredient.category else None,
        is_alcoholic=ingredient.is_alcoholic,
        abv=to_float(ingredient.abv),
        is_basic=ingredient.is_basic,
        image_url=ingredient.image_url,
        cocktail_count=counts.get(True, 0),
        private_recipe_count=counts.get(False, 0),
        updated_at=ingredient.updated_at,
    )


def _apply_ingredient(db: Session, ingredient: Ingredient, body: AdminIngredientIn) -> None:
    _check_slug(db, Ingredient, body.slug, ingredient.id)
    category_id = None
    if body.category is not None:
        category_id = db.scalar(
            select(IngredientCategory.id).where(IngredientCategory.slug == body.category)
        )
        if category_id is None:
            raise UnknownReference("unknown_category", [body.category])
    ingredient.slug = body.slug
    ingredient.category_id = category_id
    ingredient.is_alcoholic = body.is_alcoholic
    ingredient.abv = body.abv if body.is_alcoholic else None
    ingredient.is_basic = body.is_basic
    ingredient.image_url = body.image_url
    for locale in list(ingredient.translations):
        if locale not in body.translations:
            del ingredient.translations[locale]
    for locale, value in body.translations.items():
        translation = ingredient.translations.get(locale)
        if translation is None:
            translation = IngredientTranslation(locale=locale)
            ingredient.translations[locale] = translation
        translation.name = value.name
        translation.description = value.description or None
        translation.is_reviewed = value.is_reviewed


def create_ingredient(db: Session, body: AdminIngredientIn) -> AdminIngredientOut:
    ingredient = Ingredient(slug=body.slug)
    _apply_ingredient(db, ingredient, body)  # в сессию — после проверки slug (autoflush)
    db.add(ingredient)
    db.flush()
    return get_ingredient(db, ingredient.id)


def update_ingredient(
    db: Session, ingredient_id: int, body: AdminIngredientIn
) -> AdminIngredientOut:
    ingredient = _public_ingredient(db, ingredient_id)
    _apply_ingredient(db, ingredient, body)
    db.flush()  # триггер БД пересчитает is_alcoholic коктейлей с ним
    db.expire_all()
    return get_ingredient(db, ingredient_id)


def delete_ingredient(db: Session, ingredient_id: int) -> None:
    ingredient = _public_ingredient(db, ingredient_id)
    used = db.scalar(select(func.count()).where(CocktailIngredient.ingredient_id == ingredient.id))
    if used:
        # И в чужих приватных рецептах тоже: молча ломать их нельзя.
        raise Conflict("ingredient_in_use")
    db.delete(ingredient)  # бары, списки покупок и замены — каскадом в БД


# --- Категории ----------------------------------------------------------------


def list_categories(db: Session) -> list[AdminCategoryOut]:
    count = (
        select(func.count())
        .where(Ingredient.category_id == IngredientCategory.id)  # и личные: их тоже заденет
        .correlate(IngredientCategory)
        .scalar_subquery()
    )
    rows = db.execute(
        select(IngredientCategory, count.label("count"))
        .options(selectinload(IngredientCategory.translations))
        .order_by(IngredientCategory.sort_order, IngredientCategory.slug)
    ).all()
    return [
        AdminCategoryOut(
            id=category.id,
            slug=category.slug,
            sort_order=category.sort_order,
            translations={locale: t.name for locale, t in sorted(category.translations.items())},
            ingredient_count=n,
        )
        for category, n in rows
    ]


def _category(db: Session, category_id: int) -> IngredientCategory:
    category = db.scalar(
        select(IngredientCategory)
        .where(IngredientCategory.id == category_id)
        .options(selectinload(IngredientCategory.translations))
    )
    if category is None:
        raise NotFound
    return category


def save_category(
    db: Session, body: AdminCategoryIn, category_id: int | None = None
) -> AdminCategoryOut:
    category = _category(db, category_id) if category_id else IngredientCategory()
    _check_slug(db, IngredientCategory, body.slug, category.id)
    category.slug = body.slug
    category.sort_order = body.sort_order
    if category_id is None:
        db.add(category)
    _sync_names(category.translations, dict(body.translations), IngredientCategoryTranslation)
    db.flush()
    return next(c for c in list_categories(db) if c.id == category.id)


def delete_category(db: Session, category_id: int) -> None:
    db.delete(_category(db, category_id))  # у ингредиентов категория станет пустой


# --- Теги ---------------------------------------------------------------------


def list_tags(db: Session) -> list[AdminTagOut]:
    count = (
        select(func.count())
        .select_from(cocktail_tags.join(Cocktail, Cocktail.id == cocktail_tags.c.cocktail_id))
        .where(cocktail_tags.c.tag_id == Tag.id, is_public(Cocktail))
        .correlate(Tag)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Tag, count.label("count"))
        .options(selectinload(Tag.translations))
        .order_by(Tag.kind, Tag.slug)
    ).all()
    return [
        AdminTagOut(
            id=tag.id,
            slug=tag.slug,
            kind=tag.kind,
            translations={locale: t.name for locale, t in sorted(tag.translations.items())},
            cocktail_count=n,
        )
        for tag, n in rows
    ]


def _tag(db: Session, tag_id: int) -> Tag:
    tag = db.scalar(select(Tag).where(Tag.id == tag_id).options(selectinload(Tag.translations)))
    if tag is None:
        raise NotFound
    return tag


def save_tag(db: Session, body: AdminTagIn, tag_id: int | None = None) -> AdminTagOut:
    tag = _tag(db, tag_id) if tag_id else Tag()
    _check_slug(db, Tag, body.slug, tag.id)
    tag.slug = body.slug
    tag.kind = body.kind
    if tag_id is None:
        db.add(tag)
    _sync_names(tag.translations, dict(body.translations), TagTranslation)
    db.flush()
    return next(t for t in list_tags(db) if t.id == tag.id)


def delete_tag(db: Session, tag_id: int) -> None:
    db.delete(_tag(db, tag_id))  # связи с коктейлями — каскадом в БД


# --- Замены -----------------------------------------------------------------


def _ingredient_by_slug(db: Session, slug: str) -> Ingredient:
    ingredient = db.scalar(
        select(Ingredient)
        .where(Ingredient.slug == slug, is_public(Ingredient))
        .options(selectinload(Ingredient.translations))
    )
    if ingredient is None:
        raise UnknownReference("unknown_ingredient", [slug])
    return ingredient


def _substitution_out(substitution: Substitution) -> AdminSubstitutionOut:
    return AdminSubstitutionOut(
        ingredient=substitution.ingredient.slug,
        ingredient_name=_display_name(
            substitution.ingredient.translations, DEFAULT_LOCALE, substitution.ingredient.slug
        ),
        substitute=substitution.substitute.slug,
        substitute_name=_display_name(
            substitution.substitute.translations, DEFAULT_LOCALE, substitution.substitute.slug
        ),
        notes=dict(substitution.notes or {}),
    )


def list_substitutions(db: Session, *, ingredient: str | None) -> list[AdminSubstitutionOut]:
    stmt = select(Substitution).options(
        selectinload(Substitution.ingredient).selectinload(Ingredient.translations),
        selectinload(Substitution.substitute).selectinload(Ingredient.translations),
    )
    if ingredient is not None:
        stmt = stmt.where(Substitution.ingredient_id == _ingredient_by_slug(db, ingredient).id)
    substitutions = db.scalars(stmt).all()
    items = [_substitution_out(s) for s in substitutions]
    return sorted(items, key=lambda s: (s.ingredient, s.substitute))


def save_substitution(
    db: Session, ingredient: str, substitute: str, body: AdminSubstitutionIn
) -> AdminSubstitutionOut:
    source = _ingredient_by_slug(db, ingredient)
    target = _ingredient_by_slug(db, substitute)
    if source.id == target.id:
        raise Conflict("same_ingredient")
    substitution = db.get(Substitution, (source.id, target.id))
    if substitution is None:
        substitution = Substitution(ingredient=source, substitute=target)
        db.add(substitution)
    substitution.notes = {locale: note for locale, note in body.notes.items() if note}
    db.flush()
    return _substitution_out(substitution)


def delete_substitution(db: Session, ingredient: str, substitute: str) -> None:
    source = _ingredient_by_slug(db, ingredient)
    target = _ingredient_by_slug(db, substitute)
    substitution = db.get(Substitution, (source.id, target.id))
    if substitution is None:
        raise NotFound
    db.delete(substitution)


# --- Очередь переводов -------------------------------------------------------


def translation_queue(
    db: Session,
    *,
    entity: str,
    locale: str,
    state: str | None,
    page: int,
    page_size: int,
) -> TranslationQueue:
    """Записи, у которых перевод на `locale` отсутствует или не проверен."""
    model, translation = (
        (Cocktail, CocktailTranslation)
        if entity == "cocktail"
        else (Ingredient, IngredientTranslation)
    )
    key = translation.cocktail_id if entity == "cocktail" else translation.ingredient_id
    target = select(key).where(translation.locale == locale)
    drafts = target.where(translation.is_reviewed.is_(False))
    conditions = {
        "missing": model.id.not_in(target),
        "draft": model.id.in_(drafts),
        None: or_(model.id.not_in(target), model.id.in_(drafts)),
    }
    stmt = (
        select(model)
        .where(is_public(model), conditions[state])
        .options(selectinload(model.translations))
        .order_by(model.slug)
    )
    records, total = _page_of(db, stmt, page, page_size)
    items = []
    for record in records:
        current = record.translations.get(locale)
        items.append(
            TranslationQueueItem(
                entity=entity,  # type: ignore[arg-type]
                id=record.id,
                slug=record.slug,
                source_name=_display_name(record.translations, DEFAULT_LOCALE, record.slug),
                name=current.name if current else None,
                state="missing" if current is None else "draft",
            )
        )
    return TranslationQueue(items=items, total=total, page=page, page_size=page_size)


# --- Пользователи -------------------------------------------------------------


def _user_out(user: User) -> AdminUserOut:
    return AdminUserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        email_verified=user.email_verified_at is not None,
        created_at=user.created_at,
    )


def list_users(db: Session, *, query: str | None, page: int, page_size: int) -> AdminUserPage:
    stmt = select(User).order_by(User.created_at.desc(), User.id.desc())
    if query:
        stmt = stmt.where(
            or_(User.email.ilike(_like(query)), User.display_name.ilike(_like(query)))
        )
    users, total = _page_of(db, stmt, page, page_size)
    return AdminUserPage(
        items=[_user_out(u) for u in users], total=total, page=page, page_size=page_size
    )


def set_role(db: Session, admin: User, user_id: int, role: str) -> AdminUserOut:
    if user_id == admin.id:
        # Иначе последний администратор мог бы случайно запереть админку.
        raise Conflict("own_role")
    # Администраторы — под блокировкой: два встречных понижения не оставят сайт
    # без администраторов (иначе вернуть роль можно только через CLI на сервере).
    admins = set(db.scalars(select(User.id).where(User.role == "admin").with_for_update()))
    user = db.get(User, user_id)
    if user is None:
        raise NotFound
    if role != "admin" and admins <= {user_id}:
        raise Conflict("last_admin")
    user.role = role
    db.flush()
    return _user_out(user)
