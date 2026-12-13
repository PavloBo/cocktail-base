"""Запросы публичного каталога и сборка ответов API.

Правила, которые здесь держатся для всех эндпоинтов:
- публичные записи плюс приватные того, кто смотрит (``viewer_id``, ``visible_to``).
  Каталог коктейлей, поиск и справочники зовут без viewer_id — там только публичное;
  карточки, список ингредиентов и подбор показывают владельцу и его записи (этап 9).
  Чужие приватные не попадают никуда, включая строки рецептов, замены и переводы;
- без ``include_alcoholic`` алкогольные коктейли и ингредиенты исключаются,
  а их карточки поднимают ``AgeGateRequired`` (ответ 451);
- названия — на языке запроса с фолбэком (``pick_translation``).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Literal

from sqlalchemy import (
    ColumnElement,
    Select,
    Subquery,
    and_,
    case,
    distinct,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.orm import Session, aliased, selectinload

from app.core.constants import DEFAULT_LOCALE, GLASSES, LOCALES, METHODS
from app.core.i18n import pick_field, pick_text, pick_translation
from app.core.reference_names import GLASS_NAMES, METHOD_NAMES
from app.models import (
    Cocktail,
    CocktailIngredient,
    CocktailTranslation,
    Ingredient,
    IngredientCategory,
    IngredientTranslation,
    Substitution,
    Tag,
    cocktail_tags,
)
from app.models.catalog import search_normalize
from app.models.visibility import visible_to
from app.schemas.catalog import (
    CategoryOut,
    CocktailBrief,
    CocktailDetail,
    CocktailSummary,
    IngredientDetail,
    IngredientRef,
    IngredientSummary,
    Named,
    RecipeLine,
    ReferenceItem,
    SearchResult,
    SubstituteOut,
    TagOut,
)
from app.schemas.recipes import MAX_RECIPES as MAX_OWN_RECIPES

# relevance — по совпадению с q (без q — как popular).
CocktailSort = Literal["popular", "name", "newest", "relevance"]
INGREDIENT_COCKTAILS_LIMIT = 12
# «Популярные»: сначала просмотры за 30 дней (статистика, этап 12), затем
# редакционная популярность из админки — пока просмотров нет, порядок прежний.
POPULAR_ORDER = (Cocktail.views_30d.desc(), Cocktail.popularity.desc(), Cocktail.id)


class NotFound(Exception):
    """Запись не найдена или недоступна публично."""


class AgeGateRequired(Exception):
    """Алкогольный контент запрошен без include_alcoholic=true (API отвечает 451)."""


# --- Общие условия ------------------------------------------------------------


def visible_cocktail(include_alcoholic: bool, viewer_id: int | None = None) -> ColumnElement[bool]:
    condition = visible_to(Cocktail, viewer_id)
    if not include_alcoholic:
        condition = condition & ~Cocktail.is_alcoholic
    return condition


def visible_ingredient(
    include_alcoholic: bool, viewer_id: int | None = None
) -> ColumnElement[bool]:
    condition = visible_to(Ingredient, viewer_id)
    if not include_alcoholic:
        condition = condition & ~Ingredient.is_alcoholic
    return condition


def to_float(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def named(slug: str, translations: dict, locale: str) -> tuple[str, bool]:
    translation, is_fallback = pick_translation(translations, locale)
    return (translation.name if translation else slug), is_fallback


def reference(slug: str | None, names: dict[str, dict[str, str]], locale: str) -> Named | None:
    if slug is None:
        return None
    texts = names.get(slug, {})
    name = pick_text(texts, locale)
    return Named(slug=slug, name=name or slug, is_fallback=locale not in texts)


# --- Сериализация -------------------------------------------------------------


def tag_out(tag: Tag, locale: str) -> TagOut:
    name, is_fallback = named(tag.slug, tag.translations, locale)
    return TagOut(slug=tag.slug, kind=tag.kind, name=name, is_fallback=is_fallback)  # type: ignore[arg-type]


def cocktail_brief(cocktail: Cocktail, locale: str) -> CocktailBrief:
    name, is_fallback = named(cocktail.slug, cocktail.translations, locale)
    return CocktailBrief(
        slug=cocktail.slug,
        name=name,
        is_fallback=is_fallback,
        is_alcoholic=cocktail.is_alcoholic,
        image_url=cocktail.image_url,
        is_private=cocktail.owner_id is not None,
    )


def cocktail_summary(cocktail: Cocktail, locale: str) -> CocktailSummary:
    return CocktailSummary(
        **cocktail_brief(cocktail, locale).model_dump(),
        abv_estimate=to_float(cocktail.abv_estimate),
        glass=reference(cocktail.glass, GLASS_NAMES, locale),
        method=reference(cocktail.method, METHOD_NAMES, locale),
        difficulty=cocktail.difficulty,
        popularity=cocktail.popularity,
        tags=sorted(
            (tag_out(tag, locale) for tag in cocktail.tags), key=lambda t: (t.kind, t.slug)
        ),
    )


def ingredient_ref(ingredient: Ingredient, locale: str) -> IngredientRef:
    name, is_fallback = named(ingredient.slug, ingredient.translations, locale)
    return IngredientRef(
        slug=ingredient.slug,
        name=name,
        is_fallback=is_fallback,
        is_alcoholic=ingredient.is_alcoholic,
        is_basic=ingredient.is_basic,
        image_url=ingredient.image_url,
        is_private=ingredient.owner_id is not None,
    )


def substitutes_out(
    ingredient: Ingredient, locale: str, include_alcoholic: bool
) -> list[SubstituteOut]:
    result = []
    for substitution in ingredient.substitutions:
        substitute = substitution.substitute
        if substitute.owner_id is not None:
            continue
        if substitute.is_alcoholic and not include_alcoholic:
            continue
        result.append(
            SubstituteOut(
                **ingredient_ref(substitute, locale).model_dump(),
                note=pick_text(substitution.notes, locale),
            )
        )
    return sorted(result, key=lambda s: s.name)


# --- Коктейли -----------------------------------------------------------------


@dataclass(frozen=True)
class CocktailFilters:
    include_alcoholic: bool = False
    alcoholic: bool | None = None
    abv_min: float | None = None
    abv_max: float | None = None
    tags: Sequence[str] = field(default_factory=tuple)
    glasses: Sequence[str] = field(default_factory=tuple)
    methods: Sequence[str] = field(default_factory=tuple)
    difficulties: Sequence[int] = field(default_factory=tuple)
    ingredients: Sequence[str] = field(default_factory=tuple)
    query: str | None = None
    # Кто смотрит: его приватные коктейли и ингредиенты тоже участвуют (подбор).
    viewer_id: int | None = None
    # Нечёткое совпадение (триграммы) вдобавок к подстроке. Каталог сначала ищет без него:
    # иначе «sour» находит «Funk and Soul»; триграммы — только если точных нет (опечатка).
    fuzzy: bool = True


def query_scores(query: str, *, fuzzy: bool = True) -> Select:
    """(cocktail_id, score) коктейлей, у которых название на любом языке совпало с q."""
    condition, score = name_match_score(CocktailTranslation.name, query, fuzzy=fuzzy)
    return (
        select(CocktailTranslation.cocktail_id, func.max(score).label("score"))
        .where(condition)
        .group_by(CocktailTranslation.cocktail_id)
    )


def filtered_cocktails(filters: CocktailFilters) -> tuple[Select[tuple[Cocktail]], Subquery | None]:
    """Запрос коктейлей по фильтрам и подзапрос оценок совпадения с q (если q задан):
    он и фильтрует (JOIN), и годится для сортировки по релевантности — считается один раз."""
    stmt = select(Cocktail).where(visible_cocktail(filters.include_alcoholic, filters.viewer_id))
    if filters.alcoholic is not None:
        stmt = stmt.where(Cocktail.is_alcoholic.is_(filters.alcoholic))
    if filters.abv_min is not None:
        stmt = stmt.where(Cocktail.abv_estimate >= filters.abv_min)
    if filters.abv_max is not None:
        stmt = stmt.where(Cocktail.abv_estimate <= filters.abv_max)
    if filters.glasses:
        stmt = stmt.where(Cocktail.glass.in_(filters.glasses))
    if filters.methods:
        stmt = stmt.where(Cocktail.method.in_(filters.methods))
    if filters.difficulties:
        stmt = stmt.where(Cocktail.difficulty.in_(filters.difficulties))
    # Теги и ингредиенты — все сразу (AND): «коктейли с ромом И лаймом».
    # Одним подзапросом с GROUP BY/HAVING, а не EXISTS на каждый slug: время не растёт
    # с числом значений (длину списка вдобавок ограничивает API).
    tags = list(dict.fromkeys(filters.tags))
    if tags:
        stmt = stmt.where(
            Cocktail.id.in_(
                select(cocktail_tags.c.cocktail_id)
                .join(Tag, Tag.id == cocktail_tags.c.tag_id)
                .where(Tag.slug.in_(tags))
                .group_by(cocktail_tags.c.cocktail_id)
                .having(func.count(distinct(Tag.slug)) == len(tags))
            )
        )
    ingredients = list(dict.fromkeys(filters.ingredients))
    if ingredients:
        stmt = stmt.where(
            Cocktail.id.in_(
                select(CocktailIngredient.cocktail_id)
                .join(Ingredient, Ingredient.id == CocktailIngredient.ingredient_id)
                .where(Ingredient.slug.in_(ingredients), visible_to(Ingredient, filters.viewer_id))
                .group_by(CocktailIngredient.cocktail_id)
                .having(func.count(distinct(Ingredient.slug)) == len(ingredients))
            )
        )
    scores = None
    if filters.query:
        # GROUP BY cocktail_id в подзапросе — не больше одной строки на коктейль.
        scores = query_scores(filters.query, fuzzy=filters.fuzzy).subquery("scores")
        stmt = stmt.join(scores, scores.c.cocktail_id == Cocktail.id)
    return stmt, scores


def cocktail_list_options() -> tuple:
    return (
        selectinload(Cocktail.translations),
        selectinload(Cocktail.tags).selectinload(Tag.translations),
    )


def translated_name_order(
    stmt: Select,
    translation: type[CocktailTranslation] | type[IngredientTranslation],
    fk: str,
    key: ColumnElement[int],
    fallback: ColumnElement[str],
    locale: str,
) -> tuple[Select, ColumnElement[str]]:
    """Присоединяет переводы и возвращает выражение имени с тем же фолбэком, что при
    показе (``pick_translation``: язык запроса → английский → любой по порядку LOCALES).
    Иначе рецепт, написанный только по-русски, в английском списке стоял бы по slug,
    а показывался по-русски. fk — имя колонки-ссылки в таблице переводов."""
    names = []
    for code in dict.fromkeys((locale, DEFAULT_LOCALE, *LOCALES)):
        joined = aliased(translation)
        stmt = stmt.outerjoin(joined, and_(getattr(joined, fk) == key, joined.locale == code))
        names.append(joined.name)
    return stmt, func.coalesce(*names, fallback)


def resolve_query_mode(db: Session, filters: CocktailFilters) -> CocktailFilters:
    """Поиск по q сначала точный (подстрока); триграммы — только если точных нет
    (опечатка). Иначе «sour» находил бы «Funk and Soul». Общее для каталога и подбора."""
    if not filters.query:
        return filters
    strict = replace(filters, fuzzy=False)
    stmt, _ = filtered_cocktails(strict)
    if db.scalar(select(stmt.exists())):
        return strict
    return replace(filters, fuzzy=True)


def list_cocktails(
    db: Session,
    filters: CocktailFilters,
    *,
    locale: str,
    sort: CocktailSort,
    offset: int,
    limit: int,
) -> tuple[list[CocktailSummary], int]:
    stmt, scores = filtered_cocktails(resolve_query_mode(db, filters))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    if sort == "name":
        stmt, name = translated_name_order(
            stmt, CocktailTranslation, "cocktail_id", Cocktail.id, Cocktail.slug, locale
        )
        stmt = stmt.order_by(name, Cocktail.id)
    elif sort == "newest":
        stmt = stmt.order_by(Cocktail.created_at.desc(), Cocktail.id.desc())
    elif sort == "relevance" and scores is not None:
        stmt = stmt.order_by(scores.c.score.desc(), *POPULAR_ORDER)
    else:
        stmt = stmt.order_by(*POPULAR_ORDER)

    cocktails = db.scalars(stmt.options(*cocktail_list_options()).offset(offset).limit(limit))
    return [cocktail_summary(c, locale) for c in cocktails], total


def cocktail_detail(cocktail: Cocktail, locale: str, include_alcoholic: bool) -> CocktailDetail:
    description, description_fallback = pick_field(cocktail.translations, locale, "description")
    instructions, instructions_fallback = pick_field(cocktail.translations, locale, "instructions")
    lines = []
    for link in cocktail.ingredients:
        # Чужой приватный ингредиент в рецепте — ошибка данных (триггер БД её не
        # пускает); не раскрываем его. Свой — в своём рецепте.
        if link.ingredient.owner_id not in (None, cocktail.owner_id):
            continue
        lines.append(
            RecipeLine(
                ingredient=ingredient_ref(link.ingredient, locale),
                amount=to_float(link.amount),
                unit=link.unit,
                amount_text=link.amount_text,
                is_optional=link.is_optional,
                substitutes=substitutes_out(link.ingredient, locale, include_alcoholic),
            )
        )
    return CocktailDetail(
        **cocktail_summary(cocktail, locale).model_dump(),
        description=description,
        instructions=list(instructions or []),
        content_is_fallback=description_fallback or instructions_fallback,
        ingredients=lines,
        # Приватный коктейль виден только владельцу — значит, это его рецепт.
        recipe_id=cocktail.id if cocktail.owner_id is not None else None,
    )


def cocktail_detail_options() -> tuple:
    ingredient = selectinload(Cocktail.ingredients).selectinload(CocktailIngredient.ingredient)
    return (
        *cocktail_list_options(),
        ingredient.selectinload(Ingredient.translations),
        ingredient.selectinload(Ingredient.substitutions)
        .selectinload(Substitution.substitute)
        .selectinload(Ingredient.translations),
    )


def get_cocktail(
    db: Session, slug: str, *, locale: str, include_alcoholic: bool, viewer_id: int | None = None
) -> CocktailDetail:
    cocktail = db.scalar(
        select(Cocktail)
        .where(Cocktail.slug == slug, visible_to(Cocktail, viewer_id))
        .options(*cocktail_detail_options())
    )
    if cocktail is None:
        raise NotFound
    if cocktail.is_alcoholic and not include_alcoholic:
        raise AgeGateRequired
    return cocktail_detail(cocktail, locale, include_alcoholic)


def random_cocktail(db: Session, filters: CocktailFilters, *, locale: str) -> CocktailDetail:
    cocktail = db.scalar(
        filtered_cocktails(resolve_query_mode(db, filters))[0]
        .order_by(func.random())
        .limit(1)
        .options(*cocktail_detail_options())
    )
    if cocktail is None:
        raise NotFound
    return cocktail_detail(cocktail, locale, filters.include_alcoholic)


# --- Ингредиенты --------------------------------------------------------------


def counted_cocktail(include_alcoholic: bool, viewer_id: int | None) -> ColumnElement[bool]:
    """Какие коктейли входят в число коктейлей ингредиента.

    У публичного ингредиента — только публичные: число совпадает с каталогом, куда
    ведёт ссылка «все N коктейлей». У своего — рецепты владельца (других у него нет).
    """
    return visible_cocktail(include_alcoholic, viewer_id) & (
        Cocktail.owner_id.is_(None) | Ingredient.owner_id.is_not(None)
    )


def cocktail_count_by_ingredient(
    include_alcoholic: bool, viewer_id: int | None = None
) -> ColumnElement[int]:
    """Коррелированный подзапрос: число коктейлей с этим ингредиентом (`counted_cocktail`)."""
    return (
        select(func.count(CocktailIngredient.cocktail_id))
        .join(Cocktail, Cocktail.id == CocktailIngredient.cocktail_id)
        .where(
            CocktailIngredient.ingredient_id == Ingredient.id,
            counted_cocktail(include_alcoholic, viewer_id),
        )
        .correlate(Ingredient)
        .scalar_subquery()
    )


def ingredient_summary(
    ingredient: Ingredient, cocktail_count: int, locale: str
) -> IngredientSummary:
    category = None
    if ingredient.category is not None:
        name, is_fallback = named(
            ingredient.category.slug, ingredient.category.translations, locale
        )
        category = Named(slug=ingredient.category.slug, name=name, is_fallback=is_fallback)
    return IngredientSummary(
        **ingredient_ref(ingredient, locale).model_dump(),
        abv=to_float(ingredient.abv),
        category=category,
        cocktail_count=cocktail_count,
    )


def ingredient_options() -> tuple:
    return (
        selectinload(Ingredient.translations),
        selectinload(Ingredient.category).selectinload(IngredientCategory.translations),
    )


def ingredient_matches(query: str, *, fuzzy: bool) -> Select:
    """id ингредиентов, у которых название на любом языке совпало с q."""
    condition, _ = name_match_score(IngredientTranslation.name, query, fuzzy=fuzzy)
    return select(IngredientTranslation.ingredient_id).where(condition)


def list_ingredients(
    db: Session,
    *,
    include_alcoholic: bool,
    alcoholic: bool | None,
    categories: Sequence[str],
    locale: str,
    offset: int,
    limit: int,
    slugs: Sequence[str] = (),
    basic: bool | None = None,
    query: str | None = None,
    viewer_id: int | None = None,
) -> tuple[list[IngredientSummary], int]:
    stmt = select(Ingredient).where(visible_ingredient(include_alcoholic, viewer_id))
    if slugs:
        stmt = stmt.where(Ingredient.slug.in_(slugs))
    if basic is not None:
        stmt = stmt.where(Ingredient.is_basic.is_(basic))
    if alcoholic is not None:
        stmt = stmt.where(Ingredient.is_alcoholic.is_(alcoholic))
    if categories:
        stmt = stmt.where(
            Ingredient.category_id.in_(
                select(IngredientCategory.id).where(IngredientCategory.slug.in_(categories))
            )
        )
    if query:
        # Как в каталоге коктейлей: сначала точное (подстрока), триграммы — если точных
        # нет. Последним — чтобы «есть ли точные» считалось с учётом остальных фильтров.
        exact = stmt.where(Ingredient.id.in_(ingredient_matches(query, fuzzy=False)))
        if db.scalar(select(exact.exists())):
            stmt = exact
        else:
            stmt = stmt.where(Ingredient.id.in_(ingredient_matches(query, fuzzy=True)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    stmt, name = translated_name_order(
        stmt, IngredientTranslation, "ingredient_id", Ingredient.id, Ingredient.slug, locale
    )
    count = cocktail_count_by_ingredient(include_alcoholic, viewer_id).label("cocktail_count")
    rows = db.execute(
        stmt.add_columns(count)
        .order_by(name, Ingredient.id)
        .options(*ingredient_options())
        .offset(offset)
        .limit(limit)
    ).all()
    return [ingredient_summary(row[0], row.cocktail_count, locale) for row in rows], total


def get_ingredient(
    db: Session, slug: str, *, locale: str, include_alcoholic: bool, viewer_id: int | None = None
) -> IngredientDetail:
    ingredient = db.scalar(
        select(Ingredient)
        .where(Ingredient.slug == slug, visible_to(Ingredient, viewer_id))
        .options(
            *ingredient_options(),
            selectinload(Ingredient.substitutions)
            .selectinload(Substitution.substitute)
            .selectinload(Ingredient.translations),
        )
    )
    if ingredient is None:
        raise NotFound
    if ingredient.is_alcoholic and not include_alcoholic:
        raise AgeGateRequired

    with_ingredient = (
        select(Cocktail)
        .join(CocktailIngredient, CocktailIngredient.cocktail_id == Cocktail.id)
        .where(
            CocktailIngredient.ingredient_id == ingredient.id,
            visible_cocktail(include_alcoholic, viewer_id),
        )
    )
    # Как `counted_cocktail`: у публичного ингредиента считаются публичные коктейли.
    counted = (
        with_ingredient.where(Cocktail.owner_id.is_(None))
        if ingredient.owner_id is None
        else with_ingredient
    )
    total = db.scalar(select(func.count()).select_from(counted.subquery())) or 0
    # Карточка показывает свои рецепты (первыми — иначе среди популярных их не
    # найти), затем самые популярные; полный список публичных — каталог с
    # фильтром. У своего ингредиента — все свои рецепты (их не больше 100).
    limit = INGREDIENT_COCKTAILS_LIMIT if ingredient.owner_id is None else MAX_OWN_RECIPES
    cocktails = db.scalars(
        with_ingredient.order_by(Cocktail.owner_id.is_(None), *POPULAR_ORDER)
        .limit(limit)
        .options(selectinload(Cocktail.translations))
    )
    description, description_fallback = pick_field(ingredient.translations, locale, "description")
    return IngredientDetail(
        **ingredient_summary(ingredient, total, locale).model_dump(),
        description=description,
        content_is_fallback=description_fallback,
        substitutes=substitutes_out(ingredient, locale, include_alcoholic),
        cocktails=[cocktail_brief(c, locale) for c in cocktails],
    )


# --- Справочники --------------------------------------------------------------


def list_categories(db: Session, *, locale: str) -> list[CategoryOut]:
    categories = db.scalars(
        select(IngredientCategory)
        .order_by(IngredientCategory.sort_order, IngredientCategory.slug)
        .options(selectinload(IngredientCategory.translations))
    )
    result = []
    for category in categories:
        name, is_fallback = named(category.slug, category.translations, locale)
        result.append(
            CategoryOut(
                slug=category.slug,
                name=name,
                is_fallback=is_fallback,
                sort_order=category.sort_order,
            )
        )
    return result


def list_tags(db: Session, *, locale: str, kind: str | None) -> list[TagOut]:
    stmt = select(Tag).options(selectinload(Tag.translations)).order_by(Tag.kind, Tag.slug)
    if kind is not None:
        stmt = stmt.where(Tag.kind == kind)
    return [tag_out(tag, locale) for tag in db.scalars(stmt)]


def reference_counts(
    db: Session,
    column: ColumnElement[str | None],
    values: Iterable[str],
    names: dict[str, dict[str, str]],
    *,
    locale: str,
    include_alcoholic: bool,
) -> list[ReferenceItem]:
    counts = dict(
        db.execute(
            select(column, func.count())
            .where(visible_cocktail(include_alcoholic), column.is_not(None))
            .group_by(column)
        ).all()
    )
    result = []
    for value in values:
        item = reference(value, names, locale)
        assert item is not None
        result.append(ReferenceItem(**item.model_dump(), cocktail_count=counts.get(value, 0)))
    return result


def list_glasses(db: Session, *, locale: str, include_alcoholic: bool) -> list[ReferenceItem]:
    return reference_counts(
        db, Cocktail.glass, GLASSES, GLASS_NAMES, locale=locale, include_alcoholic=include_alcoholic
    )


def list_methods(db: Session, *, locale: str, include_alcoholic: bool) -> list[ReferenceItem]:
    return reference_counts(
        db,
        Cocktail.method,
        METHODS,
        METHOD_NAMES,
        locale=locale,
        include_alcoholic=include_alcoholic,
    )


# --- Поиск --------------------------------------------------------------------


def normalize_query(query: str) -> str:
    """То же, что SQL-функция search_normalize: нижний регистр и ё→е."""
    return query.strip().lower().replace("ё", "е")


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def name_match_score(name_column: ColumnElement[str], query: str, *, fuzzy: bool = True) -> tuple:
    """(условие совпадения, оценка) для нечёткого поиска по названию на любом языке.

    Совпадение — подстрока или похожесть по триграммам (опечатки: «margarta» → Margarita).
    Оценка уровнями: начало названия (3) > начало слова (2) > подстрока (1.5) >
    похожесть (0–1). «tonic» в «Gin and Tonic» ниже, чем в «Tonic Water».
    """
    normalized = search_normalize(name_column)
    needle = normalize_query(query)
    pattern = escape_like(needle)
    q = literal(needle)
    substring = normalized.like(f"%{pattern}%", escape="\\")
    condition = (
        or_(substring, normalized.op("%")(q), q.op("<%")(normalized)) if fuzzy else substring
    )
    score = case(
        (normalized.like(f"{pattern}%", escape="\\"), 3.0),
        (
            or_(
                normalized.like(f"% {pattern}%", escape="\\"),
                normalized.like(f"%-{pattern}%", escape="\\"),
            ),
            2.0,
        ),
        (normalized.like(f"%{pattern}%", escape="\\"), 1.5),
        else_=func.greatest(func.similarity(normalized, q), func.word_similarity(q, normalized)),
    )
    return condition, score


def search(
    db: Session, query: str, *, locale: str, include_alcoholic: bool, limit: int
) -> SearchResult:
    condition, score = name_match_score(CocktailTranslation.name, query)
    best = func.max(score).label("score")
    cocktail_rows = db.execute(
        select(Cocktail.id, best)
        .join(CocktailTranslation, CocktailTranslation.cocktail_id == Cocktail.id)
        .where(condition, visible_cocktail(include_alcoholic))
        .group_by(Cocktail.id, Cocktail.popularity)
        .order_by(best.desc(), Cocktail.popularity.desc(), Cocktail.id)
        .limit(limit)
    ).all()

    condition, score = name_match_score(IngredientTranslation.name, query)
    best = func.max(score).label("score")
    ingredient_rows = db.execute(
        select(Ingredient.id, best)
        .join(IngredientTranslation, IngredientTranslation.ingredient_id == Ingredient.id)
        .where(condition, visible_ingredient(include_alcoholic))
        .group_by(Ingredient.id)
        .order_by(best.desc(), Ingredient.id)
        .limit(limit)
    ).all()

    cocktail_ids = [row.id for row in cocktail_rows]
    ingredient_ids = [row.id for row in ingredient_rows]
    cocktails = {
        c.id: c
        for c in db.scalars(
            select(Cocktail)
            .where(Cocktail.id.in_(cocktail_ids))
            .options(selectinload(Cocktail.translations))
        )
    }
    ingredients = {
        i.id: i
        for i in db.scalars(
            select(Ingredient)
            .where(Ingredient.id.in_(ingredient_ids))
            .options(selectinload(Ingredient.translations))
        )
    }
    return SearchResult(
        cocktails=[cocktail_brief(cocktails[i], locale) for i in cocktail_ids],
        ingredients=[ingredient_ref(ingredients[i], locale) for i in ingredient_ids],
    )
